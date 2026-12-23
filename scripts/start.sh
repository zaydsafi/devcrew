#!/usr/bin/env bash
# One command to start DevCrew. Serves the API and the built interface on http://127.0.0.1:8000
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[ -d .venv ] || { echo "Run scripts/install.sh first"; exit 1; }
[ -f frontend/dist/index.html ] || (cd frontend && npm run build)
. .venv/bin/activate
HOST="${DEVCREW_HOST:-127.0.0.1}"
PORT="${DEVCREW_PORT:-8000}"
echo "DevCrew: http://${HOST}:${PORT}  (API docs at /docs)"
exec python -m uvicorn app.main:app --app-dir backend --host "$HOST" --port "$PORT"
