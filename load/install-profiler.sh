#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
architecture=$(docker compose exec -T app uname -m | tr -d '\r')
case "$architecture" in aarch64|arm64) package=linux-arm64 ;; x86_64) package=linux-x64 ;; *) echo "Неизвестная архитектура $architecture"; exit 2 ;; esac
mkdir -p load/.tools
archive="load/.tools/async-profiler-4.1-${package}.tar.gz"
curl -L --fail "https://github.com/async-profiler/async-profiler/releases/download/v4.1/async-profiler-4.1-${package}.tar.gz" -o "$archive"
docker compose cp "$archive" app:/tmp/async-profiler.tar.gz
docker compose exec -T app sh -c 'mkdir -p /tmp/async-profiler && tar -xzf /tmp/async-profiler.tar.gz -C /tmp/async-profiler --strip-components=1'
docker compose exec -T app /tmp/async-profiler/bin/asprof --version
