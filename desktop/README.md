# DevCrew desktop shell (Tauri 2)

This folder holds a small Tauri 2 wrapper that opens the local DevCrew
interface in a desktop window.

Status: the shell is at **0.8.0**. The bundled interface and the backend already
carry the SaaS features: plans, a 14-day Pro trial, invite links, API keys,
session control, usage warnings and the team export. The desktop app runs the
same server and the same `frontend/dist` build as the browser app, so no
separate code path exists. On a local desktop the server listens on `127.0.0.1`,
so login is off and the local user has no account; start the shell with
`DEVCREW_AUTH=1` (or on a network host) to use teams, invites and keys.

The desktop app and the browser app start the same server, so they read the
same data folder (`%APPDATA%\DevCrew` on Windows, `~/Library/Application
Support/DevCrew` on macOS, `$XDG_DATA_HOME/devcrew` on Linux, or
`DEVCREW_HOME`). Accounts, keys, settings and projects are shared; an older
`~/.devcrew` folder keeps being used. **Settings -> Appearance and backup**
shows the exact path.

The 0.7.0 installers carry the SaaS features. The
GitHub workflow `.github/workflows/desktop.yml` built them on 2026-12-23 and
put them in the release `v0.7.0`
(`https://github.com/zaydsafi/devcrew/releases/tag/v0.7.0`). The files are
copied in `desktop/release/`:

- `desktop/release/devcrew-desktop` - Linux release binary, 0.8.0 (11.7 MB)
- `desktop/release/DevCrew_0.8.0_amd64.deb` - Debian package, 0.8.0 (3.15 MB), built here on 2026-12-25
- `desktop/release/DevCrew-0.8.0-1.x86_64.rpm` - RPM package, 0.8.0 (3.16 MB), built here on 2026-12-25
- `desktop/release/DevCrew_0.7.0_x64-setup.exe` - Windows NSIS installer (2.0 MB). Still **0.7.0**: a Windows `.exe` needs the Windows runner (`.github/workflows/desktop.yml`), which now builds **0.8.0`.

The build ran on GitHub runners: `ubuntu-24.04` for the `.deb` and `.rpm`,
and `windows-latest` for the `.exe`. The files were not opened here: the
build passed and the file types and the package version (`0.7.0`) were
checked. The old 0.5.0 files were removed.

An AppImage is not made: the bundler runs `linuxdeploy` through FUSE, and the
workflow asks only for deb and rpm on Linux. Add `appimage` to the bundles to
make one.

A macOS installer (`.dmg`/`.app`) is **not built**. The workflow asks for it
on a `macos-14` runner, but GitHub cancelled that job twice before it started
(no step ran), so this account cannot get a macOS runner now. Start the
workflow again when a macOS runner is free; it then adds the `.dmg` to the
release. The release step runs even when one platform fails, so a missing
macOS file does not stop the other files from being published.

Run under a virtual X display (Xvfb, software OpenGL through Mesa llvmpipe),
the window titled "DevCrew" opened at 1400x900, the shell started the Python
backend, and the window showed the DevCrew welcome page. See
`docs/screenshots/desktop-window.png`. This was a virtual display with
software rendering, not a physical desktop with a GPU.

### CPU-only machines

On Linux, `main.rs` checks for a GPU device (`/dev/dri` or `/dev/nvidia0`).
If there is none, the shell sets `WEBKIT_DISABLE_DMABUF_RENDERER=1` and
`LIBGL_ALWAYS_SOFTWARE=1` (only when the user has not set them). WebKit then
renders the page on the CPU. Tested here with those variables removed from
the launcher: the window still showed the welcome page. Screenshot:
`docs/screenshots/desktop-window-cpu.png`.

## Build the Windows installer from Linux (cross-compile)

```bash
rustup target add x86_64-pc-windows-msvc
cargo install --locked cargo-xwin
# Linux host also needs: clang, lld, llvm-rc (in PATH), makensis (NSIS 3.x)
npx -y @tauri-apps/cli@2 build --runner cargo-xwin \
  --target x86_64-pc-windows-msvc --bundles nsis
```

The output is `target/x86_64-pc-windows-msvc/release/DevCrew_0.7.0_x64-setup.exe`
(and the unresolved binary `devcrew-desktop.exe` next to it). On this build
machine clang, lld, llvm-rc and nsis came from `.deb` files unpacked in
`/tmp/sysroot`, with a mount namespace for `/usr/share/nsis`. If `makensis` is
missing, Tauri stops with `cannot find binary path`.

## What it does

1. `src-tauri/src/main.rs` starts the DevCrew backend with Python
   (`python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000`) from the
   repo root, then opens a window at `http://127.0.0.1:8000`.
2. If a DevCrew server already answers on that port, the shell only opens the
   window.
3. The backend process is stopped when the window closes.

## Install the Debian package

The package needs WebKitGTK 4.1 and GTK 3 (pulled in by `apt` on Ubuntu 24.04):

```bash
sudo apt install ./desktop/release/DevCrew_0.7.0_amd64.deb
```

It installs `/usr/bin/devcrew-desktop` and the menu entry "DevCrew".
Start it from the repo root (or set `DEVCREW_ROOT` to the repo path) so the
shell can find `backend/app/main.py`.

## Prerequisites

- Node.js 20+ and the frontend built once: `cd frontend && npm install && npm run build`
- Python 3.11+ with `backend/requirements.txt` installed in `.venv`
- Rust (stable) and the Tauri 2 CLI: `cargo install tauri-cli --version "^2"`
- Linux only: `libwebkit2gtk-4.1-dev`, `librsvg2-dev`, `patchelf` and the
  other packages listed in the Tauri docs. On this build machine (no root)
  they were unpacked into `/tmp/sysroot` and used through `PKG_CONFIG_SYSROOT_DIR`,
  `PKG_CONFIG_PATH` and `LD_LIBRARY_PATH`.
- Windows needs WebView2; macOS needs the Xcode command line tools.

## Build and run

From `desktop/src-tauri/`:

```bash
cargo tauri dev     # run from source
cargo tauri build   # make an installer for your OS
cargo tauri build --bundles deb   # Debian package only
```

On Linux you can also run `bash scripts/build-desktop.sh` from the repo root.
It installs Rust and the WebKitGTK dev packages into a temp folder when they
are missing (`DEVCREW_TOOLS`, default `/tmp/devcrew-build-tools`), builds the
frontend when needed, runs `tauri build`, repacks a malformed `.deb`, and
copies the results to `desktop/release/`. Use
`bash scripts/build-desktop.sh --bundles deb,rpm,appimage` to pick formats.

Set `DEVCREW_PYTHON` to choose the Python binary (default: `.venv/bin/python`
under the repo root, then `python3`). Set `DEVCREW_ROOT` to choose the repo
root when the binary does not run from inside the repo.

## Notes

- The desktop shell uses the same local server as the browser version. The
  server listens on `127.0.0.1` only, so logins are off unless you start it
  on a network address.
- Phone access does not need the desktop shell: start the server with
  `DEVCREW_HOST=0.0.0.0 bash scripts/start.sh` and open the computer address.
- If you build on a machine whose user id has more than 6 digits, the `.deb`
  made by the bundler can be malformed (owner field overflow). In that case
  repack the files in `target/release/bundle/deb/<name>/` with
  `ar rD ../<name>.deb debian-binary control.tar.gz data.tar.gz`.


## Standalone copy and local AI

`scripts/package-portable.ps1` makes a Windows folder and ZIP with its own
Python 3.12, the backend and `frontend/dist`: unpack it and double-click
`DevCrew.bat`. `scripts/package-portable.sh` does the same for Linux and macOS.
The copy needs no system Python and no internet. For model calls it uses Ollama
on the same machine (**Settings -> Local AI**), and **Offline mode** blocks
cloud models for that account. The Windows ZIP is built by the
`windows portable` job in `.github/workflows/desktop.yml`; it cannot be built
on Linux.

