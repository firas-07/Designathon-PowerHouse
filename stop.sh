#!/usr/bin/env bash
# Stop HexaGuard (started by ./start.sh).   ./stop.sh
set -uo pipefail
cd "$(dirname "$0")"
PIDFILE=.run/HexaGuard.pid
pids=""
[ -f "$PIDFILE" ] && pids="$(cat "$PIDFILE")"
# also catch a server started another way (manual uvicorn); the [u] stops pgrep matching itself
extra="$(pgrep -f '[u]vicorn app.main:app' || true)"
pids="$(echo "$pids $extra" | tr ' ' '\n' | grep -E '^[0-9]+$' | sort -u | tr '\n' ' ')"
if [ -z "${pids// }" ]; then echo "HexaGuard is not running."; rm -f "$PIDFILE"; exit 0; fi
for p in $pids; do kill -TERM "$p" 2>/dev/null || true; done
for _ in $(seq 1 15); do
  alive=""; for p in $pids; do kill -0 "$p" 2>/dev/null && alive="$alive $p"; done
  [ -z "$alive" ] && break; sleep 1
done
if [ -n "${alive:-}" ]; then for p in $alive; do kill -KILL "$p" 2>/dev/null || true; done; echo "Force-stopped:$alive"; fi
rm -f "$PIDFILE"; echo "HexaGuard stopped."
