#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo 'Использование: bash load/run-step.sh mixed|heavy RATE [30s]'
  exit 2
fi
mode=$1
rate=$2
duration=${3:-30s}
case "$mode" in mixed|heavy) ;; *) echo 'MODE должен быть mixed или heavy'; exit 2 ;; esac
case "$rate" in ''|*[!0-9]*) echo 'RATE должен быть положительным целым'; exit 2 ;; esac
if [ "$rate" -lt 1 ]; then exit 2; fi
command -v k6 >/dev/null
command -v python3 >/dev/null
mkdir -p load/results
prefix="load/results/${RUN_GROUP:-$mode}-r${rate}-$(date +%Y%m%d-%H%M%S)"
if [ -e "$prefix.json" ]; then echo "Уже есть $prefix.json"; exit 2; fi

echo 'Схема ivan_tikhonov будет заново наполнена рабочими данными.'
docker compose run --rm seed working
docker compose exec -T redis redis-cli FLUSHDB >/dev/null
python3 load/prepare.py
python3 load/resources.py idle
pool=$(docker compose exec -T app printenv DB_POOL_SIZE | tr -d '\r')
commit=$(git rev-parse HEAD)
printf 'commit=%s\npool=%s\n' "$commit" "$pool" > "$prefix.conditions.txt"
git status --short >> "$prefix.conditions.txt"
docker compose images >> "$prefix.conditions.txt"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$prefix.started.txt"
printf 'idle' > "$prefix.phase"
python3 load/resources.py record --output "$prefix.resources.csv" --phase-file "$prefix.phase" \
  > "$prefix.monitor.log" 2>&1 &
monitor_pid=$!
cleanup() {
  kill -TERM "$monitor_pid" 2>/dev/null || true
  wait "$monitor_pid" 2>/dev/null || true
}
trap cleanup EXIT
sleep 6
if ! kill -0 "$monitor_pid" 2>/dev/null; then cat "$prefix.monitor.log"; exit 2; fi
printf 'load' > "$prefix.phase"
start=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
set +e
k6 run -e MODE="$mode" -e RATE="$rate" -e DURATION="$duration" \
  -e RUN_GROUP="${RUN_GROUP:-$mode}" -e RESULT_PREFIX="$prefix" -e POOL_SIZE="$pool" -e COMMIT="$commit" \
  -e PRE_VUS="${PRE_VUS:-100}" -e MAX_VUS="${MAX_VUS:-1000}" \
  load/test.js 2>&1 | tee "$prefix.k6.log"
status=${PIPESTATUS[0]}
set -e
printf 'cooldown' > "$prefix.phase"
sleep 10
python3 load/resources.py idle
cleanup
trap - EXIT
if ! [ -s "$prefix.resources.csv" ]; then echo 'Не записан ряд ресурсов'; exit 2; fi
if [ -s "$prefix.monitor.log" ]; then cat "$prefix.monitor.log"; exit 2; fi
docker compose logs --no-color --since "$start" app > "$prefix.app.log"
printf 'Результаты: %s\nКод k6: %s\n' "$prefix" "$status"
if [ "$status" -eq 99 ]; then echo 'Нарушен порог. Этот прогон нужно сохранить в отчёте.'; fi
exit "$status"
