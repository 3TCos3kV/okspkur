package com.acute.presentation.routes

import com.acute.application.ScheduleService
import com.acute.presentation.RedisScheduleCache
import com.acute.presentation.ScheduleRead
import com.acute.presentation.dto.PageDto
import com.acute.presentation.dto.toDto
import com.acute.presentation.entityId
import com.acute.presentation.io
import com.acute.presentation.pageRequest
import com.acute.presentation.period
import com.acute.presentation.specialistId
import io.ktor.server.auth.authenticate
import io.ktor.server.response.respond
import io.ktor.server.routing.Route
import io.ktor.server.routing.get
import java.time.ZoneId

fun Route.scheduleRoutes(schedule: ScheduleService, zone: ZoneId, cache: RedisScheduleCache?) {
    authenticate("jwt") {
        get("/api/services") {
            call.respond(call.io { schedule.services() }.map { it.toDto() })
        }
        get("/api/services/{id}/free-slots") {
            val id = call.entityId("Услуга не найдена")
            val period = call.period()
            val page = call.pageRequest()
            val specialistId = call.specialistId()
            val result = call.io {
                val load = {
                    val slots = schedule.freeSlots(id, period, page, specialistId)
                    PageDto(slots.items.map { it.toDto(zone) }, slots.total)
                }
                cache?.read(id, specialistId, period, page, load) ?: ScheduleRead(load(), "BYPASS")
            }
            call.response.headers.append("X-Schedule-Cache", result.cacheStatus)
            call.respond(result.page)
        }
    }
}
