#!/usr/bin/env bash
# Build a standalone folder and archive for DevCrew on Linux or macOS.
# It carries its own Python, the backend and the built interface, so it runs
# without a system Python and without the source tree.
#
# Usage: bash scripts/package-portable.sh
# Output: desktop/release/DevCrew-<version>-<platform>/ and a .tar.gz next to it.
#
# A local model is not bundled. Install Ollama (ollama.com), run
# "ollama pull llama3.2", then choose it in Settings -> Local AI.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(sed -n 's/^VERSION = "\([0-9.]*\)"/\1/p' "$ROOT/backend/app/config.py" | head -1)"
PY_VERSION="3.12.8"
BUILD="$ROOT/build-portable"

case "$(uname -s)" in
  Darwin) PLATFORM="macos-$(uname -m)"; PY_ASSET="cpython-$PY_VERSION+20241206-$( [ "$(uname -m)" = "arm64" ] && echo aarch64 || echo x86_64 )-apple-darwin-install_only.tar.gz" ;;
  *)      PLATFORM="linux-$(uname -m)";  PY_ASSET="cpython-$PY_VERSION+20241206-$( [ "$(uname -m)" = "aarch64" ] && echo aarch64 || echo x86_64 )-unknown-linux-gnu-install_only.tar.gz" ;;
esac
OUT="$ROOT/desktop/release/DevCrew-$VERSION-$PLATFORM"
ARCHIVE="$OUT.tar.gz"

log() { echo "== $*"; }

log "DevCrew $VERSION standalone folder ($PLATFORM)"

if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  log "Building the interface"
  (cd "$ROOT/frontend" && npm ci && npm run build)
fi

rm -rf "$OUT" "$BUILD"
mkdir -p "$OUT" "$BUILD"

# 1. A standalone Python: python-build-standalone, no system packages needed.
if [ ! -f "$BUILD/python.tar.gz" ]; then
  log "Downloading Python $PY_VERSION"
  curl -sSfL --max-time 300 -o "$BUILD/python.tar.gz" \
    "https://github.com/astral-sh/python-build-standalone/releases/download/20241206/$PY_ASSET" \
    || curl -sSfL --max-time 300 -o "$BUILD/python.tar.gz" \
      "https://github.com/indygreg/python-build-standalone/releases/download/20241206/$PY_ASSET"
fi
tar -xzf "$BUILD/python.tar.gz" -C "$OUT"
[ -d "$OUT/python" ] || mv "$OUT"/python-* "$OUT/python"

log "Installing Python packages (this takes a few minutes)"
"$OUT/python/bin/python3" -m pip install --quiet --disable-pip-version-check -r "$ROOT/requirements.txt"

# 2. The app files.
log "Copying the app"
cp -R "$ROOT/backend" "$OUT/backend"
mkdir -p "$OUT/frontend"
cp -R "$ROOT/frontend/dist" "$OUT/frontend/dist"
find "$OUT/backend" -type d -name __pycache__ -prune -exec rm -rf {} +
cp "$ROOT/README.md" "$OUT/README.md"

cat > "$OUT/DevCrew.sh" <<'LAUNCH'
#!/usr/bin/env bash
# DevCrew, portable copy. Run this file.
set -e
cd "$(dirname "$0")"
export DEVCREW_HOME="$PWD/data"
echo "Starting DevCrew on http://127.0.0.1:8000 (Ctrl+C stops it)"
if command -v xdg-open >/dev/null 2>&1; then (sleep 2; xdg-open http://127.0.0.1:8000 >/dev/null 2>&1 || true) & fi
if command -v open >/dev/null 2>&1; then (sleep 2; open http://127.0.0.1:8000 >/dev/null 2>&1 || true) & fi
cd backend
exec ../python/bin/python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
LAUNCH
chmod +x "$OUT/DevCrew.sh"

cat > "$OUT/START-HERE.txt" <<'TEXT'
DevCrew is a team of AI agents that plans, writes, tests, reviews and documents code.

Start: run ./DevCrew.sh. The browser opens at http://127.0.0.1:8000.
Data: the "data" folder next to DevCrew.sh. Back it up.

Local AI, no internet: install Ollama from https://ollama.com, run
"ollama pull llama3.2" once, then open Settings -> Local AI and press Use.
Turn on Offline mode there to block cloud models.
TEXT

log "Packing the archive"
tar -czf "$ARCHIVE" -C "$(dirname "$OUT")" "$(basename "$OUT")"

log "Done"
echo "Folder:  $OUT"
echo "Archive: $ARCHIVE"
