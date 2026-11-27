#!/usr/bin/env bash
# Start HexaGuard in the BACKGROUND on one port.   ./start.sh        -> http://localhost:8000
#   PORT=9000 ./start.sh          custom port        ./start.sh --rebuild   rebuild the frontend first
# Logs: .run/HexaGuard.log   PID: .run/HexaGuard.pid   Stop with ./stop.sh
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"; HOST="${HOST:-0.0.0.0}"
mkdir -p .run
PIDFILE=.run/HexaGuard.pid; LOG=.run/HexaGuard.log

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "Already running (pid $(cat "$PIDFILE")) -> http://localhost:$PORT   (use ./stop.sh first to restart)"; exit 0
fi
rm -f "$PIDFILE"
if curl -s -m 2 "http://localhost:$PORT/api/health" >/dev/null 2>&1; then
  echo "Port $PORT is already in use by another program. Use PORT=<other> ./start.sh"; exit 1
fi

[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example - put your LLM_API_KEYS in it."; }
if [ ! -f frontend/dist/index.html ] || [ "${1:-}" = "--rebuild" ]; then
  echo "Building the frontend..."; (cd frontend && npm install --no-audit --no-fund && npm run build)
fi
cd backend
if [ ! -d .venv ]; then
  echo "Creating the Python environment..."
  if command -v uv >/dev/null 2>&1; then uv venv .venv && uv pip install -q --python .venv/bin/python -r requirements.txt
  else python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; fi
fi

if command -v setsid >/dev/null 2>&1; then S="setsid"; else S=""; fi   # own session: stopping/closing a terminal never affects it
$S nohup .venv/bin/uvicorn app.main:app --host "$HOST" --port "$PORT" >> "../$LOG" 2>&1 < /dev/null &
echo $! > "../$PIDFILE"
cd ..
echo -n "Starting HexaGuard (pid $(cat "$PIDFILE"))"
for _ in $(seq 1 90); do
  if curl -s -m 2 "http://localhost:$PORT/api/health" >/dev/null 2>&1; then
    echo; echo "Ready -> http://localhost:$PORT   (API docs: /api/docs, logs: $LOG)"; exit 0
  fi
  kill -0 "$(cat "$PIDFILE")" 2>/dev/null || { echo; echo "Failed to start. Last log lines:"; tail -15 "$LOG"; rm -f "$PIDFILE"; exit 1; }
  echo -n "."; sleep 1
done
echo; echo "Still starting after 90 s - check $LOG"; exit 1
