#!/usr/bin/env bash
# One command to install DevCrew: Python venv, backend packages, frontend build.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> Checking tools"
command -v python3 >/dev/null || { echo "Python 3.11+ is required"; exit 1; }
command -v node >/dev/null || { echo "Node.js 20+ is required"; exit 1; }
command -v npm >/dev/null || { echo "npm is required"; exit 1; }
if ! command -v git >/dev/null; then echo "Warning: git is not installed. DevCrew needs git for checkpoints and worktrees."; fi

echo "==> Python environment"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r backend/requirements.txt

echo "==> Headless browser (browser tool)"
python -m playwright install chromium || echo "Warning: Chromium did not install. Run 'python -m playwright install chromium' to use the browser tool."

echo "==> Frontend"
(cd frontend && npm install --no-audit --no-fund && npm run build)

echo
echo "Install done. Start DevCrew with: bash scripts/start.sh"
