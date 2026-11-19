# ДЗ 2 для сервиса записи на приём

Это продолжение сданного ДЗ 1, вариант 3, префикс `ivan_tikhonov`, учётная запись `admin`. Работаем в `/Users/skykeeper/shared/okspkur`, где уже есть сервер Ktor, PostgreSQL и генератор данных. Стенды `oksp-lr4`, `oksp-lr5` и `oksp-lr6` для этой работы не запускаем.

Сначала открой расширенный шаблон Word рядом с терминалом. Номера рисунков и таблиц ниже соответствуют ему. Все новые результаты предстоит снять на твоей машине. Числа ДЗ 1 в шаблоне уже подписаны как исходные.

Главный исходный результат: самая тяжёлая операция без входа — `GET /api/bookings?page=1&size=20`, p50 59,15 мс, p95 79,48 мс. Сводка росла быстрее относительно малого наполнения, но в абсолютном времени она легче списка. Поэтому одиночный сценарий `heavy` вызывает список. Для свободных слотов оставлен период 12–18.10.2026, для сводки — сентябрь 2026: это те же параметры, что в ДЗ 1. Не заменяй их на текущую неделю по ходу серии.

В отличие от лабораторных, здесь вход возвращает JWT. Команды с `cookies.txt`, пользователем `portal`, путями `/employees` и процессом Python к этому сервису не подходят. Профиль снимается с JVM внутри Linux-контейнера, поэтому нужен Linux-вариант async-profiler даже на Mac.

**Важно про данные:** `seed working`, а также каждый вызов `load/run-step.sh`, заново создают схему `ivan_tikhonov`. Записи, добавленные через интерфейс, будут удалены. Это предусмотренное методичкой восстановление одинакового исходного наполнения перед испытаниями. Скрипты ниже ещё не выполняли эти испытания за тебя.

## 1 Подготовка macOS и запуск

Открой Терминал или терминал VS Code. В этой инструкции основная работа идёт в терминале 1. Терминал 2 понадобится для просмотра ресурсов и снятия профиля.

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
```

`unset` убирает настройки Compose, которые могли остаться после лабораторных. В прежней истории именно `COMPOSE_FILE` заставлял курсовой проект искать чужой `docker-compose.monitoring.yml`.

Если `.env` уже есть, он сохранится:

```sh
test -f .env || cp .env.example .env
set -a
source .env
set +a
```

Для этого набора команд порт приложения должен быть 8080, база — 26432, обычный пул — 10, как в ДЗ 1. Проверь значения без вывода паролей:

```sh
printf 'APP_PORT=%s\nDB_PORT=%s\nDB_POOL_SIZE=%s\n' "$APP_PORT" "$DB_PORT" "$DB_POOL_SIZE"
```

Если Docker Desktop ещё не открыт:

```sh
open -a Docker
```

После запуска Docker:

```sh
docker info --format 'Docker VM: {{.NCPU}} CPU, {{.MemTotal}} bytes RAM'
docker compose up -d --build --wait
docker compose run --rm seed working
docker compose ps
```

У `app` и `db` ожидаются `healthy`. Проверка наполнения:

```sh
docker compose exec -T db psql -U ivan_tikhonov -d ivan_tikhonov -c "SELECT 'users' AS tbl, count(*) FROM ivan_tikhonov.users UNION ALL SELECT 'specialists', count(*) FROM ivan_tikhonov.specialists UNION ALL SELECT 'services', count(*) FROM ivan_tikhonov.services UNION ALL SELECT 'slots', count(*) FROM ivan_tikhonov.slots UNION ALL SELECT 'bookings', count(*) FROM ivan_tikhonov.bookings"
```

Ожидается 3000 пользователей, 200 специалистов, 30 услуг, 200000 слотов и 80000 записей. Это объём до нагрузки. После бронирования и отмены число записей растёт, поэтому новое наполнение нужно перед каждым следующим прогоном.

Проверка, что случайно не осталось индексов из другого этапа:

```sh
docker compose exec -T db psql -U ivan_tikhonov -d ivan_tikhonov -c "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname='ivan_tikhonov' ORDER BY tablename, indexname"
```

В исходной схеме только пять первичных индексов. Новые индексы, кеши и оптимизацию запросов сейчас не добавляем, даже если в ЛР 5–6 это делали: в ДЗ 2 их нужно обнаружить и доказать, применять — в ДЗ 3.

**В отчёт:** рисунок 1 и рабочий объём в таблицу 2.

## 2 Проверка кода и описание условий

JDK нужен на хосте для тестов, сам сервис продолжает работать в своём прежнем контейнере.

```sh
cd /Users/skykeeper/shared/okspkur
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
./gradlew test
```

**В отчёт:** рисунок 2 с итогом тестов. В ДЗ 1 их было 42, впиши фактический новый итог.

Собери сведения о стенде:

```sh
sw_vers
system_profiler SPHardwareDataType
sysctl -n hw.logicalcpu
sysctl -n hw.memsize
docker info --format 'Docker VM: {{.NCPU}} CPU, {{.MemTotal}} bytes RAM'
docker compose images
docker compose exec -T app java -version
docker compose exec -T app printenv DB_POOL_SIZE
```

Перед основной серией проверь настройки Docker Desktop → Settings → Resources. В ДЗ 1 было 12 CPU и примерно 7,65 ГБ памяти виртуальной машины. Не меняй ресурсы между ступенями. Если сейчас настройки другие, отметь это в условиях, не выдавай их за прежние.

Быстрая проверка интерфейса:

```sh
open http://localhost:8080
```

Вход `admin` / `demo`. После проверки закрой вкладки сервиса, чтобы они не добавляли запросы во время замеров. Останови посторонние лабораторные контейнеры обычной командой `docker compose stop` из их каталогов, если они ещё работают. Контейнеры курсового проекта оставь запущенными.

**В отчёт:** таблица 2. Старые результаты ДЗ 1 в таблице 3 уже внесены. Не запускай `bench/measure.py` во время k6: он создаёт отдельные запросы, а ещё добавляет отменённые записи.

## 3 Установка инструментов и фиксация версии

Если `k6` уже установлен, первая команда только покажет его версию. Иначе поставит через Homebrew:

```sh
command -v k6 >/dev/null || brew install k6
k6 version
python3 --version
```

Для графиков используется отдельное окружение, зависимости сервиса не меняются:

```sh
cd /Users/skykeeper/shared/okspkur
python3 -m venv load/.venv
load/.venv/bin/python -m pip install 'matplotlib>=3.8,<4'
mkdir -p load/results
```

Подготовлены следующие файлы:

| Файл | Для чего нужен |
|---|---|
| `load/test.js` | Два сценария k6, веса, пороги, ожидаемые 409 и сводка результатов |
| `load/prepare.py` | Выбор подходящих существующих ID и одинаковый прогрев чтения вне испытания |
| `load/run-step.sh` | Одна ступень: наполнение, прогрев, простой, k6, ресурсы и журналы |
| `load/resources.py` | CPU, память, соединения и ожидания примерно раз в 2 с, ожидание простоя |
| `load/report.py` | Таблицы CSV и графики по сохранённым файлам |
| `load/db-evidence.py` | SQL-обращения одной операции через заголовки и pg_stat_statements |
| `load/explain.sql` | Планы реальных запросов списка, свободных слотов и сводки |
| `load/install-profiler.sh` | async-profiler 4.1 под архитектуру контейнера |
| `load/profile-jvm.sh` | Снятие CPU или wall-профиля и открытие HTML на Mac |

Проверь изменения и сохрани версию до зачётных измерений. Это команды для твоего коммита, автоматически коммит не создавался:

```sh
git diff --stat
git status --short
git add load README.md
git commit -m "Подготовка нагрузочного испытания ДЗ 2"
git rev-parse HEAD
```

**В отчёт:** идентификатор коммита и версия k6 в таблицу 1. Если меняешь скрипт после первого зачётного прогона, зафиксируй новую версию и повтори соответствующую финальную серию. `load/results`, виртуальное окружение и загруженные бинарники исключены из Git.

## 4 Профиль нагрузки и проверка теста

Веса в `load/test.js` и таблице 4 шаблона одинаковы:

| Операция | Вес |
|---|---:|
| Список без фильтра | 25 % |
| Список с фильтром | 10 % |
| Карточка | 25 % |
| Услуги | 8 % |
| Свободные слоты | 20 % |
| Бронирование | 7 % |
| Отмена | 3 % |
| Сводка | 2 % |

Сумма — 100 %. Одна итерация k6 делает один запрос выбранной операции. Выбор распределён по циклам из 100 запросов; в коротком прогоне на 1 запрос/с доли будут приближёнными, а по полным циклам совпадут с таблицей. Бронирование и отмена используют разные подготовленные ID без дополнительных чтений в итерации. Короткие отказы 409 не являются целью нагрузки: для штатных записей подготовлены свободные слоты и активные записи. Если 409 всё же получены, они отдельно подсчитываются и проверяется их текст. Другие отказы не замаскированы.

Два режима выбираются параметром `MODE`. В обоих применяется `constant-arrival-rate`, частота `RATE` в запросах/с, длительность `DURATION`, пороги `p95 < 500 мс` и неожиданные ошибки `< 1 %`. Есть дополнительная проверка формы JSON. Авторизация находится в `setup` и помечена `phase=setup`; пороги и сводные времена фильтруются по `phase=load`.

Подготовка и проверка разбора теста:

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
docker compose run --rm seed working
python3 load/prepare.py
k6 inspect -e MODE=mixed -e RATE=1 -e DURATION=30s load/test.js
k6 inspect -e MODE=heavy -e RATE=1 -e DURATION=30s load/test.js
```

Короткий пробный прогон, не включаемый в таблицу ступеней:

```sh
RUN_GROUP=check bash load/run-step.sh mixed 2 10s
```

Перед следующими ступенями скрипт сам ещё раз наполнит базу. Если проверка падает на авторизации, соединении или JSON, сначала исправь причину. Ошибка `No data generated` или отсутствующий файл fixtures не является результатом испытания сервера.

**В отчёт:** таблица 4, описание модели и листинг 1. Полный скрипт остаётся в репозитории, вставлять его целиком в Word не нужно.

## 5 Смешанный профиль по ступеням

Терминал 1. Запускай команды **по одной**, после каждой читай итог. Каждая команда уже восстанавливает рабочее наполнение, делает одинаковый прогрев, ждёт простой, снимает ресурсы и пишет отдельные файлы. Не запускай две ступени одновременно.

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 1 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 2 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 4 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 8 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 16 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 32 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 64 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 128 30s
```

Если все эти ступени прошли, продолжай тем же способом с 256, затем 512. Если порог нарушился раньше, остальные команды не выполняй ради заполнения заранее заданных строк.

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 256 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh mixed 512 30s
```

Первое нарушение `p95 < 500` или ошибки `>= 1 %` — точка излома в проверенной последовательности ступеней. Предыдущая прошедшая ступень — допустимая интенсивность. Если провалилась уже 1 запрос/с, положительная допустимая интенсивность в проверенном диапазоне не найдена. Нельзя задним числом объявить 2 запрос/с допустимыми без прогона.

Код завершения k6 99 при пересечении порога ожидаем. Скрипт всё равно сохраняет результаты. Если код другой, прочитай журнал: это может быть ошибка запуска теста. Отсутствие 5xx при больших задержках не означает, что ступень прошла.

Результаты имеют префикс вроде `load/results/mixed-r32-20261114-153000`:

- `.json` — метрики и настройки;
- `.k6.log` — вывод генератора и примеры неожиданных ответов;
- `.resources.csv` — ряд CPU, памяти и соединений;
- `.app.log` — журнал сервиса за тот же прогон;
- `.conditions.txt` — коммит, пул, состояние Git и образы;
- `.monitor.log` — ошибки наблюдателя, в норме пустой.

`error_pct` — доля всех неожиданных результатов, включая неверный статус и форму JSON; `http_error_pct` отдельно показывает HTTP-отказы. Ожидаемые 409 в эту долю не входят.

`actual_rps_window` — число ответов, завершённых в основных 30 с, делённое на 30. `completed_total` включает ответы, дождавшиеся завершения после окна. `drain_s` показывает, сколько длилось такое завершение. Не заменяй фактическую частоту заданным `RATE` и не включай вход в расчёт.

**В отчёт:** таблица 5, рисунок 3 с последней допустимой ступенью, рисунок 4 с первой не прошедшей. Непроверенные строки таблицы удали или явно оставь как незаполненные до следующего прогона.

Графики и CSV:

```sh
cd /Users/skykeeper/shared/okspkur
load/.venv/bin/python load/report.py --group mixed
open load/results/mixed-p95.png
open load/results/mixed-throughput.png
open load/results/mixed-table.csv
```

**В отчёт:** рисунок 5 — `mixed-p95.png`. Дополнительный график фактической частоты пригодится для объяснения пропусков. CSV можно открыть и перенести значения в Word. Если повторял одну частоту, не усредняй повторы молча: выбери финальную согласованную серию или явно подпиши каждый повтор.

## 6 Тяжёлая операция отдельно

Терминал 1. Здесь только список записей, а не сводка. Частоты ищутся заново:

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 1 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 2 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 4 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 8 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 16 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 32 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 64 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 128 30s
```

При необходимости:

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 256 30s
```

```sh
cd /Users/skykeeper/shared/okspkur
bash load/run-step.sh heavy 512 30s
```

Для таблицы качества отметь первую не прошедшую ступень. Для определения **предела пропускной способности** при необходимости продолжи отдельные диагностические ступени: нужно увидеть, что дальнейший рост заданного потока почти не увеличивает фактически выполненные запросы/с, зато растут задержки и пропуски. Излом по 500 мс и предел производительности — разные числа. Если полка не найдена, не называй первую не прошедшую ступень пределом автоматически.

```sh
cd /Users/skykeeper/shared/okspkur
load/.venv/bin/python load/report.py --group heavy
open load/results/heavy-p95.png
open load/results/heavy-throughput.png
open load/results/heavy-table.csv
```

**В отчёт:** таблица 6, рисунки 6–8. Для рисунка 8 используй `heavy-p95.png`; если выводишь предел по полке, добавь рядом `heavy-throughput.png` с отдельной подписью. Если операция уже не проходит при 1 запрос/с, методичка требует описать её собственную медлительность и найденный предел вместо выдуманной допустимой ступени.

## 7 Ресурсы и ошибки

Сбор ресурсов уже шёл вместе с каждой ступенью. Это важнее отдельного случайного снимка `docker stats`: нужен ряд во времени на той же ступени, где нарушился порог.

Пока идёт нужная ступень, в **терминале 2** можно посмотреть живую картину. Сначала в новом терминале:

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
set -a
source .env
set +a
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}' $(docker compose ps -q app db)
```

И соединения:

```sh
cd /Users/skykeeper/shared/okspkur
docker compose exec -T db psql -U ivan_tikhonov -d ivan_tikhonov -c "SELECT state, wait_event_type, wait_event, count(*) FROM pg_stat_activity WHERE datname='ivan_tikhonov' AND backend_type='client backend' AND pid<>pg_backend_pid() GROUP BY state, wait_event_type, wait_event ORDER BY count(*) DESC"
```

Снимок полезен как дополнение, но не заменяет ряд. `active` включает и запросы, которые ждут блокировку. Открытые 10 соединений сами по себе не доказывают, что пул — узкое место. CPU 100 % соответствует одному ядру, а не всему M2 Pro.

После окончания ступени выбери её CSV из списка, затем построй графики. Команда `read` попросит вставить **реальный путь из своего списка**, поэтому здесь нет выдуманной частоты излома:

```sh
cd /Users/skykeeper/shared/okspkur
find load/results -maxdepth 1 -name '*.resources.csv' -print | sort
printf 'Путь CSV ступени излома: '
read -r RESOURCE_FILE
load/.venv/bin/python load/report.py --resources "$RESOURCE_FILE"
open "${RESOURCE_FILE%.csv}-cpu.png"
open "${RESOURCE_FILE%.csv}-memory.png"
open "${RESOURCE_FILE%.csv}-connections.png"
```

**В отчёт:** таблица 8 и рисунки 9–11. Если ресурсная картина mixed и heavy различается, добавь второй набор графиков с отдельными подписями. Называй ресурс ограничивающим, только когда его устойчивая полка совпала со ступенью излома. Если к концу записанного cooldown CPU не остыл, сними более длинный ряд дополнительным прогоном, а не дорисовывай спад.

Проверка ошибок по файлам, без остановки сервиса:

```sh
cd /Users/skykeeper/shared/okspkur
rg -n 'ERROR|Exception|unexpected|"status":5|"status":0' load/results --glob '*.log'
```

Если `rg` не установлен, можно открыть `.k6.log` и `.app.log` вручную. Отсутствие совпадений — нормальный результат. Ожидаемые 409 посмотри в `expected_409` итогового JSON.

**В отчёт:** таблица 7 и листинг 2. Для неожиданной ошибки нужны операция, код, пример и связанная строка журнала. Если таких ошибок не было, напиши это с числом 0. Не включай 401/404/422 из-за ошибочных ID теста в ожидаемые ответы.

Если `dropped_iterations` растёт, проверь также генератор на хосте. В терминале 2 во время k6:

```sh
pgrep -x k6
```

Скопируй PID из вывода:

```sh
printf 'PID k6 из предыдущей команды: '
read -r K6_PID
top -l 2 -pid "$K6_PID" -stats pid,command,cpu,mem
```

Это вариант `top` для macOS; Linux-команды `pidstat` здесь не нужны. Пропуски могут означать нехватку исполнителей k6 или занятый генератор. В тесте заранее выделено 100 исполнителей, максимум 1000. Если сам k6 упирается в предел, результат нельзя без оговорок приписать серверу. При изменении этих настроек повтори сравниваемые ступени с одинаковыми `PRE_VUS` и `MAX_VUS` и запиши изменение условий.

## 8 Дополнительный опыт с пулом

Эта часть в методичке дополнительная. Если пропускаешь, так и напиши в разделе 3.2 шаблона. Ниже повторяется **та же частота и тот же режим**, которые уже определены по основным испытаниям.

Терминал 1. Введи фактически найденные значения:

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
printf 'Режим точки излома mixed или heavy: '
read -r BREAK_MODE
printf 'Найденная частота точки излома: '
read -r BREAK_RATE
```

Сначала контрольный повтор при 10:

```sh
DB_POOL_SIZE=10 docker compose up -d --force-recreate --wait app
docker compose exec -T app printenv DB_POOL_SIZE
RUN_GROUP=pool10-before bash load/run-step.sh "$BREAK_MODE" "$BREAK_RATE" 30s
```

Затем только изменение пула на 2:

```sh
DB_POOL_SIZE=2 docker compose up -d --force-recreate --wait app
docker compose exec -T app printenv DB_POOL_SIZE
RUN_GROUP=pool2 bash load/run-step.sh "$BREAK_MODE" "$BREAK_RATE" 30s
```

Вернуть 10 и обязательно повторить:

```sh
DB_POOL_SIZE=10 docker compose up -d --force-recreate --wait app
docker compose exec -T app printenv DB_POOL_SIZE
RUN_GROUP=pool10-return bash load/run-step.sh "$BREAK_MODE" "$BREAK_RATE" 30s
```

Изменение передаётся только в окружение Compose для пересоздания контейнера, файл `.env` остаётся прежним. `run-step.sh` считывает фактическое значение внутри app и сохраняет его. Каждая ступень снова восстанавливает данные.

```sh
cd /Users/skykeeper/shared/okspkur
load/.venv/bin/python load/report.py --group pool10-before
load/.venv/bin/python load/report.py --group pool2
load/.venv/bin/python load/report.py --group pool10-return
```

**В отчёт:** таблица 9, прогноз до опыта, результат и вывод. Чувствительность к пулу 2 ещё не доказывает, что обычный пул 10 был главным ограничителем. Нужны CPU базы, активные соединения и ожидания. На снимке возврата должно читаться значение `10` из контейнера.

## 9 Профиль JVM под тяжёлой операцией

Это перенос подхода ЛР 4 на Kotlin: вместо `py-spy` используется `async-profiler`. Профиль на простое может быть полезен для сравнения, но не заменяет обязательный профиль под нагрузкой. Производительность PostgreSQL профилем JVM не измеряется: если JVM ждёт ответ по JDBC, дополнительно нужны планы и CPU базы.

Сначала установи инструмент в уже работающий контейнер после опыта с пулом:

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
bash load/install-profiler.sh
```

Скрипт загружает официальный async-profiler 4.1, выбирая `linux-arm64` для ARM-контейнера или `linux-x64` для Intel, и кладёт его в `/tmp` контейнера. macOS-архив для этой JVM не нужен. После пересоздания app инструмент придётся скопировать заново.

Профиль CPU использует `ctimer`, чтобы не требовать доступ к `perf_events` виртуальной машины Docker. Wall-профиль показывает и работающие, и ожидающие потоки. Эти режимы нельзя сравнивать как одинаковые проценты.

Терминал 1. Введи частоту **найденного предела heavy**, затем начни отдельную диагностическую нагрузку на 90 секунд:

```sh
cd /Users/skykeeper/shared/okspkur
printf 'Частота прогона на пределе heavy: '
read -r PROFILE_RATE
RUN_GROUP=profile bash load/run-step.sh heavy "$PROFILE_RATE" 90s
```

Если пока найден только излом, а полки фактической частоты нет, сначала закончи поиск предела в разделе 6. Не подставляй сюда произвольное значение. Если 90-секундному тесту не хватает подготовленных ID, это признак запуска `mixed` вместо `heavy`; в heavy записывающих операций нет.

Когда терминал 1 закончит наполнение и прогрев и k6 начнёт показывать `running`, подожди 5–10 секунд. В терминале 2 выполни подряд два профиля, по 20 секунд каждый:

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
bash load/profile-jvm.sh cpu 20
```

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
bash load/profile-jvm.sh wall 20
```

Каждая команда сохранит HTML в `load/results` и откроет его штатной macOS-командой `open`. Нагрузка в терминале 1 должна продолжаться весь профиль. Дождись её окончания. Эти прогоны помечены `group=profile` и не смешиваются с обычной серией 30-секундных ступеней.

Если профилировщик сообщает, что не смог подключиться или не собрал ни одного снимка, результат не готов: сохрани сообщение, проверь, что app не пересоздан, что Java-процесс найден и нагрузка действительно идёт. Не заменяй обязательный профиль статическим стеком или красивой пустой диаграммой.

На диаграмме найди свои ветки `com.acute`, например `ExposedBookingRepository.list`. У библиотечной функции обязательно укажи вызывающий код сервиса. Для wall выбирай ветки рабочих потоков, исключая простои Netty и служебных потоков JVM из объяснения бизнес-операции. Доля родительского кадра — накопленная, собственная доля — часть без дочерних кадров. Для просмотра суммарного времени функции используй поиск на диаграмме, запиши, какая доля приведена.

Строки исходников для таблицы:

```sh
cd /Users/skykeeper/shared/okspkur
nl -ba src/main/kotlin/infrastructure/db/ExposedBookingRepository.kt
nl -ba src/main/kotlin/infrastructure/db/ExposedScheduleRepository.kt
nl -ba src/main/kotlin/infrastructure/db/ExposedSummaryRepository.kt
nl -ba src/main/kotlin/presentation/routes/BookingRoutes.kt
```

**В отчёт:** рисунки 12–13, таблица 10 и объяснение 2–3 важных функций. Укажи тип события, 20 секунд, частоту нагрузки, число снимков и реальные доли из своего файла. Если горячее место — чтение сокета PostgreSQL, это свидетельство ожидания, а не процессорной работы самого сокета.

## 10 SQL-обращения как в ЛР 5

Все испытания k6 к этому моменту должны быть остановлены. Закрой вкладки сервиса. Этот опыт сбрасывает общую статистику `pg_stat_statements`, поэтому его не запускают параллельно со ступенями или чужими замерами на той же базе.

Вернуть ровно рабочее наполнение и дождаться простоя:

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
docker compose run --rm seed working
python3 load/prepare.py
python3 load/resources.py idle
```

Пять отдельных проверок:

```sh
cd /Users/skykeeper/shared/okspkur
python3 load/db-evidence.py list --size 20
```

```sh
cd /Users/skykeeper/shared/okspkur
python3 load/db-evidence.py list --size 100
```

```sh
cd /Users/skykeeper/shared/okspkur
python3 load/db-evidence.py free --size 20
```

```sh
cd /Users/skykeeper/shared/okspkur
python3 load/db-evidence.py free --size 100
```

```sh
cd /Users/skykeeper/shared/okspkur
python3 load/db-evidence.py summary
```

Каждая команда входит заранее, прогревает ровно нужный URL, сбрасывает статистику, вызывает этот URL один раз и читает запросы к данным. Заголовки операции и SQL сохраняются в `load/results/evidence-*.txt` и JSON. `BEGIN`, `COMMIT` и запросы наблюдателя не складываются с операциями к таблицам.

Ожидание по ДЗ 1: список — 2 SQL, свободные слоты — 3, сводка — 2. Размер страницы от 20 до 100 не должен менять число SQL. Это не готовый результат ДЗ 2: вписывай фактический вывод. Если статистика отличается от заголовков, проверь посторонние запросы и соответствие фильтра статистики прежде, чем объявлять дефект.

**В отчёт:** таблица 11 и существенные SQL. Этот сервис уже использует JOIN, поэтому не нужно придумывать ему N+1 или добавлять искусственные запросы в цикле ради повторения ЛР 5.

## 11 Планы как в ЛР 6

Данные и код не меняем. В `load/explain.sql` находятся оба запроса списка, оба запроса свободных слотов и два запроса сводки с теми же границами дат, что в ДЗ 1. Выполняем весь набор дважды. Первый раз — прогрев, второй — для отчёта:

```sh
cd /Users/skykeeper/shared/okspkur
docker compose exec -T db psql -X -U ivan_tikhonov -d ivan_tikhonov < load/explain.sql > load/results/plans-warmup.txt
```

```sh
cd /Users/skykeeper/shared/okspkur
docker compose exec -T db psql -X -U ivan_tikhonov -d ivan_tikhonov < load/explain.sql > load/results/plans-second.txt
```

Открыть второй вывод текстом:

```sh
open -e /Users/skykeeper/shared/okspkur/load/results/plans-second.txt
```

Для каждого существенного плана выпиши:

- `Execution Time`;
- узлы чтения таблиц и фактические `rows`, `loops`;
- `Rows Removed by Filter`, если есть;
- сортировку и агрегацию;
- тип соединения, в том числе возможный `Hash Anti Join` для `NOT EXISTS`;
- `Buffers`, если по ним объясняешь повторное чтение.

`Seq Scan` не означает автоматически ошибку. Здесь нужно показать объём фактической работы. И выражение `NOT EXISTS` не доказывает, что таблица записей полностью читается заново для каждого слота: при `Hash Anti Join` это не так. Гипотеза может подтвердиться в части отсутствия подходящего индекса, но потребовать уточнения механизма.

**В отчёт:** листинг 3 — читаемые фрагменты второго вывода текстом, затем таблица 12 и по 2–3 предложения на каждую исходную гипотезу. Полный план остаётся в `.txt`. Команды `CREATE INDEX`, `pg_trgm`, изменение WHERE, устранение SQL в циклах из лабораторных здесь не выполняем.

## 12 Гипотезы и возможные исправления

В сданном ДЗ 1 три гипотезы:

1. Список записей тратит время на соединения, сортировку и повторный проход для `count(*)`: 59,15 мс всего, 57,70 мс в БД, 2 SQL.
2. Свободные слоты тратят время на отбор периода и проверку отсутствия active: 20,73 мс всего, 19,98 мс в БД, 3 SQL.
3. Сводка агрегирует слоты и отдельно подсчитывает записи: 36,59 мс всего, 35,69 мс в БД, 2 SQL.

Для каждой нужен свой вердикт `подтверждена`, `опровергнута` или `не проверена` и новые числа. Нагрузочные данные показывают поведение сервиса в целом, планы и SQL — механизм отдельной операции, профиль JVM — работу и ожидание приложения. Одного наблюдения недостаточно для всех трёх выводов.

Если неожиданных ошибок сервиса не найдено, в разделе 4.2 достаточно прямо написать, что исходный код сервиса не менялся. Таблицу 13 и листинг 4 можно убрать либо оставить одну строку о том, что исправлений нет. Добавление `load/` не объявляй ускорением.

Если найден и исправлен дефект корректности, порядок такой:

```sh
cd /Users/skykeeper/shared/okspkur
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
./gradlew test
```

Затем просмотри изменения, добавь только изменённые файлы и сделай свой коммит. Команду `git add` выбирай по реальному списку `git status`, не добавляй случайные файлы:

```sh
cd /Users/skykeeper/shared/okspkur
git diff
git status --short
```

После фиксации новой версии:

```sh
cd /Users/skykeeper/shared/okspkur
docker compose up -d --build --wait
```

Далее заново выполни обе финальные серии, ряды ресурсов, профиль и проверки гипотез на новом коммите. Старые файлы сохрани в отдельной папке для описания «до», но не смешивай их с финальной серией в графиках. Оптимизации, отложенные до ДЗ 3, не используй как исправления ДЗ 2.

## 13 Что должно остаться к сдаче

В Word: заполненные условия, профиль с весами, таблицы ступеней, излом и допустимая интенсивность, предел heavy либо честная фиксация того, что он не найден, графики, ряд ресурсов, обязательный профиль JVM, вердикты трёх гипотез и направление ДЗ 3. В заключении — те же задачи, что во введении, но в прошедшем времени и только с уже показанными числами.

Остановить сервисы, сохранив том базы:

```sh
cd /Users/skykeeper/shared/okspkur
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
docker compose stop
```

`down -v` не требуется. Не удаляй `load/results` до завершения отчёта. Сырые файлы можно хранить локально или приложить к сдаче отдельно; основной тест и инструкция должны быть в репозитории. Перед публикацией пользовательских файлов проверь, что в них нет токенов или содержимого `.env`.

Обновить содержание в Word на Mac: `Cmd+A`, затем `Fn+F9`, либо команда обновления полей в меню Word. Для содержания выбрать обновление всей таблицы. Проверь номера после добавления снимков, удали курсивные подсказки, которые заменил своим текстом. Срок в выданной методичке — до 20.11.2026 включительно.

## Источники технических команд

Методички ДЗ 2 и ЛР 4–6, шаблоны ДЗ 2 и ЛР 4, сданный отчёт ДЗ 1 и текущий код проекта — основа последовательности и мест в отчёте. Команды инструментов сверены с их официальной документацией:

- [Открытая модель constant-arrival-rate в k6](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/constant-arrival-rate/).
- [Ожидаемые HTTP-статусы k6](https://grafana.com/docs/k6/latest/javascript-api/k6-http/expected-statuses/).
- [Параметры отдельного запроса k6](https://grafana.com/docs/k6/latest/javascript-api/k6-http/params/).
- [Официальные сборки async-profiler 4.1](https://github.com/async-profiler/async-profiler/releases/tag/v4.1).
- [CPU и wall-clock в async-profiler](https://github.com/async-profiler/async-profiler/blob/v4.1/docs/ProfilingModes.md).
