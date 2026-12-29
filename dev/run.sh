#!/usr/bin/env bash
# Runs a development Home Assistant with this copy of HA Cricket.
set -euo pipefail
cd "$(dirname "$0")"

url=http://localhost:8123

usage() {
  echo "Usage: dev/run.sh [start|stop|logs|reset]"
  echo "  start  start Home Assistant, or restart it to load code changes (default)"
  echo "  stop   stop it and keep its data"
  echo "  logs   follow its log"
  echo "  reset  stop it and delete its account, settings and history"
}

case "${1:-start}" in
  start | stop | logs | reset) ;;
  -h | --help | help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

if ! docker info >/dev/null 2>&1; then
  echo "Docker isn't running. Start Docker Desktop and try again." >&2
  exit 1
fi

case "${1:-start}" in
  start)
    first_run=true
    [ -d config/.storage ] && first_run=false
    touch config/automations.yaml config/scripts.yaml
    echo "Starting Home Assistant. The first start downloads about 700 MB."
    if ! docker compose up --detach --wait --force-recreate; then
      docker compose logs --tail 40
      echo "Home Assistant didn't start. The end of its log is above." >&2
      exit 1
    fi
    echo "Home Assistant is ready at $url"
    if $first_run; then
      if command -v open >/dev/null; then
        open "$url" || true
      elif command -v xdg-open >/dev/null; then
        xdg-open "$url" >/dev/null 2>&1 || true
      fi
    fi
    ;;
  stop)
    docker compose down
    ;;
  logs)
    docker compose logs --follow --tail 100
    ;;
  reset)
    docker compose down
    find config -mindepth 1 ! -name configuration.yaml -delete
    echo "Deleted the development data. The next start is a fresh Home Assistant."
    ;;
esac
