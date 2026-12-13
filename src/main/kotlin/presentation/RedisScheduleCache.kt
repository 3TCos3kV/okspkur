package com.acute.presentation

import com.acute.application.PageRequest
import com.acute.application.Period
import com.acute.presentation.dto.FreeSlotDto
import com.acute.presentation.dto.PageDto
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import redis.clients.jedis.DefaultJedisClientConfig
import redis.clients.jedis.HostAndPort
import redis.clients.jedis.JedisPooled
import redis.clients.jedis.exceptions.JedisException
import java.util.UUID
import java.util.concurrent.atomic.AtomicReference

data class ScheduleRead(val page: PageDto<FreeSlotDto>, val cacheStatus: String)

class RedisScheduleCache(host: String) : AutoCloseable {
    private val redis = JedisPooled(
        HostAndPort(host, 6379),
        DefaultJedisClientConfig.builder().connectionTimeoutMillis(200).socketTimeoutMillis(200).build(),
    )
    private val namespace = AtomicReference(UUID.randomUUID().toString())
    private val serializer = PageDto.serializer(FreeSlotDto.serializer())

    fun read(
        serviceId: Long,
        specialistId: Long?,
        period: Period,
        page: PageRequest,
        load: () -> PageDto<FreeSlotDto>,
    ): ScheduleRead {
        val currentNamespace = namespace.get()
        val scope = scope(currentNamespace, specialistId)
        val revision = withRedis(currentNamespace) { redis.get("$scope:revision") ?: "0" }
            ?: return ScheduleRead(load(), "BYPASS")
        val dataKey = "$scope:data:service:$serviceId:from:${period.from}:to:${period.to}:page:${page.page}:size:${page.size}"
        val cached = withRedis(currentNamespace) { redis.get(dataKey) }?.let {
            try {
                Json.decodeFromString(serializer, it)
            } catch (_: SerializationException) {
                null
            }
        }
        if (cached != null && namespace.get() == currentNamespace) return ScheduleRead(cached, "HIT")

        val result = load()
        val saved = withRedis(currentNamespace) {
            redis.eval(
                SAVE_CURRENT_PAGE,
                listOf("$scope:revision", "$scope:pages", dataKey),
                listOf(revision, Json.encodeToString(serializer, result), TTL_SECONDS.toString()),
            )
        }
        return ScheduleRead(result, if (saved == null) "BYPASS" else "MISS")
    }

    fun invalidate(specialistId: Long) {
        val currentNamespace = namespace.get()
        val specialist = scope(currentNamespace, specialistId)
        val all = scope(currentNamespace, null)
        withRedis(currentNamespace) {
            redis.eval(
                DROP_PAGES,
                listOf("$specialist:revision", "$specialist:pages", "$all:revision", "$all:pages"),
                emptyList(),
            )
        }
    }

    override fun close() = redis.close()

    private fun scope(namespace: String, specialistId: Long?) =
        "schedule:v1:$namespace:specialist:${specialistId ?: "all"}"

    private fun <T> withRedis(currentNamespace: String, command: () -> T): T? {
        if (namespace.get() != currentNamespace) return null
        return try {
            command()
        } catch (_: JedisException) {
            // После сбоя используем новые ключи: старые страницы могут пережить пропущенный сброс.
            namespace.compareAndSet(currentNamespace, UUID.randomUUID().toString())
            null
        }
    }

    private companion object {
        const val TTL_SECONDS = 60

        // Запрос к PostgreSQL, начатый до записи или отмены, не может вернуть старую страницу в кеш.
        val SAVE_CURRENT_PAGE = """
            if (redis.call('GET', KEYS[1]) or '0') ~= ARGV[1] then
                return 0
            end
            local now = tonumber(redis.call('TIME')[1])
            local ttl = tonumber(ARGV[3])
            redis.call('SET', KEYS[3], ARGV[2], 'EX', ttl)
            redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', now)
            redis.call('ZADD', KEYS[2], now + ttl + 1, KEYS[3])
            redis.call('EXPIRE', KEYS[2], ttl + 2)
            return 1
        """.trimIndent()

        val DROP_PAGES = """
            for i = 1, #KEYS, 2 do
                redis.call('INCR', KEYS[i])
                for _, page in ipairs(redis.call('ZRANGE', KEYS[i + 1], 0, -1)) do
                    redis.call('UNLINK', page)
                end
                redis.call('DEL', KEYS[i + 1])
            end
            return 1
        """.trimIndent()
    }
}
