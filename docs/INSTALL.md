# Local installation guide

This guide installs DevCrew on your own computer. You need no account and no
paid key to start.

## 1. Requirements

### Hardware and system

| Item | Minimum | Recommended |
| --- | --- | --- |
| Operating system | Windows 10, macOS 12, or a 64-bit Linux with a desktop | Windows 11, macOS 14, Ubuntu 22.04 or newer |
| Memory (RAM) | 4 GB | 8 GB |
| Free disk | 1.5 GB | 3 GB |
| Free disk for the desktop build | — | 10 GB more (Rust build) |
| Network | Needed for the install and for model calls | Same |

The app is a local web server. Your browser is the interface.

### Software

| Tool | Version | Why |
| --- | --- | --- |
| Python | 3.11 or newer (3.12 works) | The server. |
| Node.js and npm | Node 20 or newer | Builds the interface. |
| Git | Any recent version | Checkpoints, worktrees and Undo. |
| A browser | Chrome, Edge, Firefox or Safari | The interface. |

Optional:

- **Docker** lets agents run commands without asking you each time.
- **Chromium for Playwright** turns on the browser tool. The install script
  tries to add it.
- **Rust and the Tauri CLI** are only for the desktop app in `desktop/`.
- **VS Code** is only for the extension in `extensions/vscode/`.

### Ports

- `8000` serves the app and the API.
- `3000` is used only when you develop the interface with `npm run dev`.

If another program uses these ports, set `DEVCREW_PORT` to a free port.

### Where your data goes

The first start makes a data folder:

- Windows: `%APPDATA%\DevCrew`
- macOS: `~/Library/Application Support/DevCrew`
- Linux: `$XDG_DATA_HOME/devcrew`, or `~/.local/share/devcrew`
- Or the folder in `DEVCREW_HOME`, which always wins.
- An older install that already has `~/.devcrew/devcrew.sqlite3` keeps using
  `~/.devcrew`, so no data is lost.

It holds the database, the accounts, the settings and the project worktrees.
Back it up. Delete it to start from zero.

### One folder for the browser app and the desktop app

The browser app and the desktop installer app start the same server, so they
read the same data folder. Start the desktop app and your accounts, keys,
settings and projects are already there; start the browser app again and you
see what the desktop app did.

To share data between two machines (for example an office web server and a
laptop with the installer):

1. Point both apps at the same folder with `DEVCREW_HOME` and keep that folder
   on a drive the user can reach.
2. Or copy data by hand: **Settings -> Export settings and projects** in one
   app, then paste the file in **Settings -> Restore from a backup** in the
   other. Settings, memories, custom agents and workflows are merged; keys
   are never in the export.

The exact folder and its size are shown in **Settings -> Appearance and
backup -> Data folder**, with a Copy button.

## 2. Get the code

```bash
git clone https://github.com/zaydsafi/devcrew.git
cd devcrew
```

You can also open the repository page and choose **Code → Download ZIP**, then
unpack it. Git is still needed for checkpoints inside your own projects.

## 3. Windows

1. Install Python 3.11 or newer from https://www.python.org/downloads/. Tick
   **Add python.exe to PATH** on the first screen.
2. Install Node.js 20 LTS from https://nodejs.org/. Keep the npm option on.
3. Install Git from https://git-scm.com/download/win.
4. Open PowerShell in the project folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

5. Open http://127.0.0.1:8000.

The `-ExecutionPolicy Bypass` part lets this one script run. It does not change
the policy for other scripts.

If `python` is not found, use the full path or reinstall Python with the PATH
box ticked.

## 4. macOS

1. Install the command line tools. This also gives you Git:

```bash
xcode-select --install
```

2. Install Python 3.11 or newer. Use https://www.python.org/downloads/ or
   Homebrew:

```bash
brew install python@3.12 node git
```

3. Install and start:

```bash
bash scripts/install.sh
bash scripts/start.sh
```

4. Open http://127.0.0.1:8000.

Apple Silicon and Intel both work. If `python3` points to an old version, make
a virtual environment with the new one:
`/usr/local/bin/python3.12 -m venv .venv` or
`/opt/homebrew/bin/python3.12 -m venv .venv`.

## 5. Linux

Install the base tools. Ubuntu and Debian:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git curl build-essential
```

Node.js 20 or newer from NodeSource:

```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
node -v      # must be v20 or newer
```

Fedora:

```bash
sudo dnf install -y python3 python3-pip git nodejs npm
```

Then:

```bash
bash scripts/install.sh
bash scripts/start.sh
```

Open http://127.0.0.1:8000.

The app runs with no display. For the desktop app, also install the WebKitGTK
libraries listed in [desktop/README.md](../desktop/README.md).

## 6. What the install script does

1. Checks that `python3`, `node` and `npm` exist.
2. Makes `.venv` and installs `backend/requirements.txt`.
3. Tries `python -m playwright install chromium` for the browser tool. A
   failure only turns off that tool.
4. Runs `npm install` and `npm run build` in `frontend/`, so the server can
   serve the built interface.
5. Starts nothing. `scripts/start.sh` does that.

The same steps by hand:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund && npm run build)
```

## 7. First start

1. Open http://127.0.0.1:8000.
2. A local address needs no login. If you see a first-run screen, make the
   admin account there.
3. Open **Settings**, pick a provider, paste your key, press **Test**, then
   **Load models**.
4. No key? Turn on **Demo mode**. A fake model answers and marks its output as
   demo output.
5. Press **Open** in the left panel and select a Git project folder.
6. Type a task and press **Start run**. Read
   [USER_GUIDE.md](USER_GUIDE.md) for the full path.

## 8. Optional parts

### Docker

With Docker installed, agents can run commands inside a sandbox without an
approval for each command. Without Docker, every command waits for your
approval, unless the run is Autonomous.

### Browser tool

The install script adds Chromium. To add it later:

```bash
.venv/bin/python -m playwright install chromium
```

On Linux you may also need the system libraries:

```bash
sudo .venv/bin/python -m playwright install-deps chromium
```

### Desktop app

You need Node 20, Python 3.11+, Rust (stable) and the Tauri 2 CLI, plus the
WebKitGTK packages on Linux.

```bash
cargo install tauri-cli --version "^2"
bash scripts/build-desktop.sh          # Linux helper script
# or
cd desktop/src-tauri && cargo tauri build
```

Read [desktop/README.md](../desktop/README.md) for the Windows,
macOS and installer details.

### VS Code extension

1. Start DevCrew: `bash scripts/start.sh`.
2. Open the folder `extensions/vscode` in VS Code.
3. Press **F5**. A new VS Code window opens with the extension loaded.
4. Open your project folder there and run **DevCrew: Start a run on this
   project**.

There is no packaged `.vsix` file in the repository. The extension has no npm
dependencies. Set `devcrew.url` when the server is not on
`http://127.0.0.1:8000`. Read
[extensions/vscode/README.md](../extensions/vscode/README.md).

## 9. Update

```bash
git pull
.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund && npm run build)
```

Restart the server. Database migrations run at start and keep your data.

On Windows, run `scripts\install.ps1` again instead of the three commands.

## 10. Remove DevCrew

1. Stop the server (Ctrl+C in its window).
2. Delete the project folder.
3. Delete the data folder (`~/.devcrew`, or the folder in `DEVCREW_HOME`) only
   if you do not want your accounts and settings.

Your own project folders are not touched. Remove the checkpoint commits there
with your own Git tools if you do not want them.

## 11. Problems

| Message | Cause | Fix |
| --- | --- | --- |
| `python3: command not found` | Python is not installed or not in PATH | Install Python 3.11+ and tick the PATH option on Windows. |
| `Python 3.11+ is required` | The `python3` on PATH is older | Install a new Python and make `.venv` with it. |
| `node: command not found` or `node -v` shows v18 | Node.js is missing or too old | Install Node 20 or newer. |
| `npm ERR!` during install | A broken npm cache or an old npm | Run `npm cache clean --force`, then `npm install` again. |
| `Run scripts/install.sh first` | There is no `.venv` | Run the install script. |
| `Address already in use` | Port 8000 is busy | Start with `DEVCREW_PORT=8010 bash scripts/start.sh`. |
| The page is blank after a change | The built interface is old | Run `cd frontend && npm run build`, then reload. |
| The browser tool says Chromium is missing | Playwright has no browser | Run `.venv/bin/python -m playwright install chromium`. |
| `Failed to save key` or a keychain error on Linux | No keyring service on a headless machine | Log in to a desktop session, or set `DEVCREW_HOME` to a folder you own. The app then uses a `0600` file. |
| `permission denied` on the data folder | The folder belongs to another user | Set `DEVCREW_HOME` to a folder you own. |
| Undo does nothing | The project is not a Git repository | Use `git init` in the project, or open a repository. |
| Desktop build stops at `cannot find binary path` | `makensis` (NSIS) is missing | Install NSIS, or build only `deb` or `rpm`. |

Still stuck? Add the last 30 lines of the server output to an issue. Do not
include a key.

## 9. Standalone copy with local AI (no internet)

You do not need a system Python for this copy: it carries its own Python, the
backend and the built interface.

- Windows: PowerShell on Windows, then `powershell -ExecutionPolicy Bypass -File scripts\package-portable.ps1`. Send `desktop\release\DevCrew-0.8.0-windows-x64.zip`. Unpack it and double-click `DevCrew.bat`.
- Linux and macOS: `bash scripts/package-portable.sh`. Send the `.tar.gz` from `desktop/release/`. Unpack it and run `./DevCrew.sh`.
- The data folder is `data` inside the unpacked folder. Back it up.
- The interface opens at `http://127.0.0.1:8000`. The server listens on `127.0.0.1` only.

Local model, on the same machine:

1. Install Ollama from https://ollama.com (free, Windows, macOS, Linux).
2. Run `ollama pull llama3.2` once. It downloads about 2 GB.
3. Open **Settings -> Local AI** and press **Use**. The card shows the model list.
4. Turn on **Offline mode** to block every cloud model call for your account. Run steps then use the local model and need no internet.

The local model is not inside the ZIP because of its size. The app finds
Ollama on `127.0.0.1:11434`; LM Studio and llama.cpp work too with their own
address.

**Not built here:** the Windows ZIP and the macOS copy must be built on that
operating system. The GitHub workflow `.github/workflows/desktop.yml` has a
`windows portable` job that makes the ZIP on a Windows runner.

### Windows problems (ZIP copy)

- **Keep the black window open.** `DevCrew.bat` runs the server in that window.
  Close it and the app stops.
- **Allow the firewall prompt.** Windows asks once. Allow Python for
  `127.0.0.1:8000`, the private network. If you block it, the page cannot reach
  the server.
- **SmartScreen says the app is not safe.** This copy has no signature. Press
  **More info**, then **Run anyway**.
- **Unpack the ZIP first.** Do not start `DevCrew.bat` from inside the ZIP
  window. Unpack it to a folder where you can write, for example your Desktop.
- **The page does not open?** Send me:
  - the last 30 lines of the black window;
  - the exact text of any Windows error box;
  - your Windows version (for example Windows 11 24H2) and whether you pressed
    **More info -> Run anyway**.

  Do not send a key.
