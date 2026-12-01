#!/usr/bin/env bash
set -euo pipefail

DB_PATH="${1:-/tmp/mcp-studio-demo.db}"
PORT="${PORT:-8090}"

rm -f "$DB_PATH"
.venv/bin/mcp-inspector-studio init-demo --db "$DB_PATH"

.venv/bin/mcp-inspector-studio serve --host 127.0.0.1 --port "$PORT" --db "$DB_PATH" &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true' EXIT

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

echo "=== Health Check ==="
curl -fsS "http://127.0.0.1:${PORT}/api/health"
echo ""

echo "=== Recorded Sessions ==="
curl -fsS "http://127.0.0.1:${PORT}/api/sessions"
echo ""

echo "=== Replay Event #4 Against Built-in Mock Server ==="
curl -fsS -X POST "http://127.0.0.1:${PORT}/api/events/4/replay" \
  -H "Content-Type: application/json" \
  -d '{"target": "mock"}'
echo ""
