#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
if [ "$#" -ne 2 ]; then echo 'Использование: bash load/profile-jvm.sh cpu|wall 20'; exit 2; fi
mode=$1
seconds=$2
case "$mode" in cpu) event=ctimer ;; wall) event=wall ;; *) exit 2 ;; esac
case "$seconds" in ''|*[!0-9]*) exit 2 ;; esac
if [ "$seconds" -lt 10 ]; then echo 'Нужно не меньше 10 секунд'; exit 2; fi
pid=$(docker compose exec -T app sh -c 'for p in /proc/[0-9]*; do if [ "$(cat "$p/comm" 2>/dev/null)" = java ]; then echo "${p##*/}"; fi; done' | tr -d '\r')
if ! [[ "$pid" =~ ^[0-9]+$ ]]; then echo "Нужно найти единственную JVM, найдено: $pid"; exit 2; fi
mkdir -p load/results
name="${mode}-$(date +%Y%m%d-%H%M%S).html"
docker compose exec -T app /tmp/async-profiler/bin/asprof -d "$seconds" -e "$event" -i 10ms -t -f "/tmp/$name" "$pid"
docker compose cp "app:/tmp/$name" "load/results/$name"
printf '%s\n' "load/results/$name"
open "load/results/$name"
