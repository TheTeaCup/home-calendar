#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
docker compose version
docker info >/dev/null
ip -4 -o addr show | grep -F ' 192.168.0.3/' >/dev/null || { echo "Expected server 192.168.0.3"; exit 1; }
command -v ss >/dev/null
if [[ ! -e .env ]]; then
    if [[ -n $(ss -Hltn 'sport = :18743') ]]; then
        echo "Port 18743 is already in use."
        exit 1
    fi
    token=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
    [[ ${#token} == 64 ]]
    printf 'DISPLAY_TOKEN=%s\n' "$token" > .env
fi
docker compose build
if [[ ! -e .admin-created ]]; then
    docker compose run --rm --no-deps calendar flask --app app setup
    touch .admin-created
fi
docker compose up -d
for attempt in {1..20}; do
    if curl -fsS --max-time 3 -o /dev/null http://192.168.0.3:18743/ 2>/dev/null; then
        echo "Open http://192.168.0.3:18743/ to sign in."
        exit 0
    fi
    sleep 1
done
docker compose logs --tail 25 calendar
exit 1
