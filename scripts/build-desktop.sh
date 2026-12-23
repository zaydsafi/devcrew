#!/usr/bin/env bash
# Build the DevCrew Tauri desktop app (Linux x86_64) without root.
# Installs Rust and the WebKitGTK dev packages into a temp folder when they
# are missing, builds the frontend, runs `tauri build`, and copies the
# results to desktop/release/.
#
# Usage: bash scripts/build-desktop.sh [--bundles deb,rpm]
# Env:   DEVCREW_TOOLS  tool folder (default: /tmp/devcrew-build-tools)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS="${DEVCREW_TOOLS:-/tmp/devcrew-build-tools}"
BUNDLES="deb"
while [ $# -gt 0 ]; do
  case "$1" in
    --bundles) BUNDLES="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

CARGO_HOME="$TOOLS/cargo"
RUSTUP_HOME="$TOOLS/rustup"
SYSROOT="$TOOLS/sysroot"
APTROOT="$TOOLS/aptroot"
export CARGO_HOME RUSTUP_HOME
export PATH="$CARGO_HOME/bin:$PATH"

log() { echo "== $*"; }

# 1. Rust toolchain
if ! command -v cargo >/dev/null 2>&1; then
  log "Installing Rust (minimal stable) into $TOOLS"
  mkdir -p "$TOOLS"
  curl -sSf --max-time 180 -o "$TOOLS/rustup-init" \
    https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init
  chmod +x "$TOOLS/rustup-init"
  "$TOOLS/rustup-init" -y --profile minimal --default-toolchain stable --no-modify-path
fi
log "Rust: $(rustc --version)"

# 2. Frontend build
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  log "Building frontend"
  (cd "$ROOT/frontend" && npm ci && npm run build)
fi

# 3. WebKitGTK and friends: use the system packages, or unpack them into
#    $SYSROOT when they are missing (no root needed).
if ! pkg-config --exists webkit2gtk-4.1 librsvg-2.0; then
  log "Unpacking WebKitGTK dev libraries into $SYSROOT (no root)"
  mkdir -p "$APTROOT/lists/partial" "$APTROOT/cache/archives/partial" "$APTROOT/state" "$SYSROOT"
  [ -f "$APTROOT/state/status" ] || cp /var/lib/dpkg/status "$APTROOT/state/status"
  APT=(apt-get
    -o "Dir::State=$APTROOT/state"
    -o "Dir::State::status=$APTROOT/state/status"
    -o "Dir::Cache=$APTROOT/cache"
    -o "Dir::State::lists=$APTROOT/lists")
  "${APT[@]}" update -qq
  "${APT[@]}" --download-only -y -qq install \
    libwebkit2gtk-4.1-dev librsvg2-dev libxdo-dev libssl-dev patchelf
  for f in "$APTROOT"/cache/archives/*.deb; do
    dpkg-deb -x "$f" "$SYSROOT"
  done
  export PKG_CONFIG_SYSROOT_DIR="$SYSROOT"
  export PKG_CONFIG_PATH="$SYSROOT/usr/lib/x86_64-linux-gnu/pkgconfig:$SYSROOT/usr/lib/pkgconfig:$SYSROOT/usr/share/pkgconfig"
  export LD_LIBRARY_PATH="$SYSROOT/usr/lib/x86_64-linux-gnu:$SYSROOT/usr/lib:$SYSROOT/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

# 4. Build the Tauri app
log "Building desktop bundles: $BUNDLES"
cd "$ROOT/desktop/src-tauri"
npx -y @tauri-apps/cli@2 build --bundles "$BUNDLES"

# 5. Copy results out of target/ (it is ignored by git)
RELEASE="$ROOT/desktop/release"
BUNDLE_DIR="$ROOT/desktop/src-tauri/target/release/bundle"
mkdir -p "$RELEASE"
cp "$ROOT/desktop/src-tauri/target/release/devcrew-desktop" "$RELEASE/"

# The Debian bundler writes a bad ar header when the user id has more than
# 6 digits. Detect that and repack the same files with GNU ar.
for deb in "$BUNDLE_DIR"/deb/*.deb; do
  [ -f "$deb" ] || continue
  name="$(basename "$deb" .deb)"
  if ! dpkg-deb -I "$deb" >/dev/null 2>&1; then
    log "Repacking $name.deb with ar rD"
    (cd "$BUNDLE_DIR/deb/$name" && rm -f "../$name.deb" && \
      ar rD "../$name.deb" debian-binary control.tar.gz data.tar.gz)
  fi
  dpkg-deb -I "$deb" >/dev/null
  cp "$deb" "$RELEASE/"
done
for extra in "$BUNDLE_DIR"/rpm/*.rpm "$BUNDLE_DIR"/appimage/*.AppImage; do
  [ -f "$extra" ] && cp "$extra" "$RELEASE/"
done

log "Done. Files in $RELEASE:"
ls -la "$RELEASE"
