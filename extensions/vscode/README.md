# DevCrew for VS Code

A small extension that talks to a running DevCrew server. No npm dependencies.

## Commands

- **DevCrew: Start a run on this project** — opens the workspace folder in DevCrew and starts a run with the text you type.
- **DevCrew: Stop all runs** — emergency stop for every active run.
- **DevCrew: Open in browser** — opens the DevCrew web interface.
- The status bar shows the active run status (or "offline").

## Settings

- `devcrew.url` — DevCrew server URL (default `http://127.0.0.1:8000`).
- `devcrew.token` — session token from `python cli/devcrew.py login <user> <password>`, only needed when the server requires a login. The token is kept in your VS Code settings, so use it only on a trusted machine.
- `devcrew.mode` — `act`, `plan` or `autonomous`.

## Try it locally

1. Start DevCrew: `bash scripts/start.sh`.
2. Open this folder (`extensions/vscode`) in VS Code and press **F5** to launch an Extension Development Host.
3. Open a project folder in the new window and run **DevCrew: Start a run on this project**.

Status: `node --check extension.js` passes. The extension was not loaded in a real VS Code window in this environment.
