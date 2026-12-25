# DevCrew

[![Release](https://img.shields.io/github/v/release/zaydsafi/devcrew)](https://github.com/zaydsafi/devcrew/releases)
[![License: MIT](https://img.shields.io/github/license/zaydsafi/devcrew)](LICENSE)
[![Build](https://github.com/zaydsafi/devcrew/actions/workflows/desktop.yml/badge.svg)](https://github.com/zaydsafi/devcrew/actions/workflows/desktop.yml)

DevCrew is a team of AI agents that plans, writes, tests, reviews and documents code on a real project folder. It runs on your computer and you use it in the browser.

This build covers Phases 1 to 11 of the master plan. `PROGRESS.md` lists what was checked and what is still not verified (for example a real paid provider key and the macOS installer).

## Documentation

| Guide | Read it when you want to |
| --- | --- |
| [User guide](docs/USER_GUIDE.md) | Use the app: first task, modes, approvals, team, tools. |
| [Install guide](docs/INSTALL.md) | Install locally on Windows, macOS or Linux, with the requirements. |
| [Admin guide](docs/ADMIN_GUIDE.md) | Run a server for other people: users, roles, plans, backup. |
| [SaaS guide](docs/SAAS.md) | See plans, limits, admin routes and the HTTPS deploy steps. |
| [Developer guide](docs/DEVELOPER_GUIDE.md) | Change the code: map, recipes, tests, release. |
| [Architecture](docs/ARCHITECTURE.md) | Understand the design and the database layers. |
| [Contributing](CONTRIBUTING.md) | Send a change to this project. |
| [Security policy](SECURITY.md) | Report a security problem. |
| [Code of conduct](CODE_OF_CONDUCT.md) | See the rules of the project. |

All guides are listed in [docs](docs/README.md).

## What works now

- **Providers:** OpenRouter (default), OpenAI, Anthropic, Gemini, Groq, Mistral, DeepSeek, Ollama and any OpenAI-compatible URL. Keys go to the OS keychain, never to the database or Git. Test, model list, free marking, fallback model.
- **Projects:** open a local folder, create a new project or clone a repository. File tree, editor (Monaco), changes, reports.
- **Agents:** Manager, Product analyst, Architect, Coders (backend, frontend, database), Tester, Debugger, Reviewer, Security, DevOps, Documentation. Build your own in **Team -> Agent builder** (role, instructions, model, fallback, tools, permissions; clone, import, export).
- **Workflows and templates:** build a team flow by drag and drop in **Team -> Workflow builder** (agent steps, approval steps, parallel steps, loops, dependency edges). Start from a template for web, API, mobile, desktop or bug-fix projects.
- **Runs:** requirements -> design -> plan -> parallel coders in Git worktrees -> merge -> tests -> debug (max 3) -> review -> security -> docs -> your approval -> merge. Each coder task runs existing tests in its worktree and is retried once by default.
- **Modes:** Ask, Plan (approve the plan first), Act (approve commands and merge), Autonomous (no approvals; limits still apply).
- **Team work:** shared task board, messages between agents and you, live steering (send a correction to one agent during a run), file locks between parallel coders.
- **Safety:** paths are locked to the project folder; commands and merge wait for approval unless Docker is on or the run is Autonomous; pause, resume, stop, **Stop all**, undo; checkpoint before each run.
- **Memory and tools:** project memory, knowledge documents, prompt library, keyword/symbol search and local hashed-embedding semantic search; web research, API and SQLite tests, secret scan, MCP servers and Python plugins (Tools tab); network allow list.
- **Automation:** scheduled runs, Git branch triggers, GitHub/GitLab push webhook receiver, notifications and outbound webhooks (REST API, see `/docs`).
- **Quality:** self-review by a second agent (`critic`), automatic model routing with privacy mode, evaluation suites that score models and agents (Usage tab); crash recovery after a restart; run history, event replay and cost dashboard.
- **Access and SaaS:** local accounts with admin/member/viewer roles, cookie or Bearer login, audit log. One server can host many users: public sign-up (an admin can close it), one personal team per account, per-team plans (Free, Pro, Team, Unlimited) with limits on projects, members, runs and tokens each month, a 14-day Pro trial for new teams, single-use invite links, per-account API keys, a list of open sessions with sign-out, usage warnings at 80% of a limit and a per-team data export. Admins see the whole platform, set plans, turn accounts off and move projects between teams. See `docs/SAAS.md`.
- **Local AI and offline mode:** **Settings -> Local AI** finds Ollama on `127.0.0.1:11434`, lists its models and sets one model for every agent of your account. **Offline mode** blocks every cloud model call, so runs work with no internet. Every account has its own choice.
- **Standalone copy:** `scripts/package-portable.ps1` (Windows) and `scripts/package-portable.sh` (Linux/macOS) build a folder with its own Python, the backend and the interface, plus a ZIP or `.tar.gz` to send. The app runs offline; only the local model needs Ollama.
- **One shared data folder:** the browser app and the desktop installer app run the same server and read the same per-user folder on Windows, macOS and Linux, so accounts, keys, settings and projects are in both. An older `~/.devcrew` folder keeps being used. The path is shown in **Settings -> Appearance and backup**, and **Export/Restore backup** moves data between two machines.
- **Desktop and editor:** xterm.js live terminal, keyboard shortcuts and Help page, English/Spanish navigation, Tauri desktop shell in `desktop/`, VS Code extension in `extensions/vscode/`.
- **App integrations:** every account can connect its own Slack, Discord, Telegram, GitHub, Notion or plain webhook in **Settings -> App integrations**. Chat apps get one short message when a run finishes, fails or is stopped, and a warning line in the run log when an app does not answer. Settings stay in the account's private folder and are masked in the API.
- **Your own keys:** each account can save its own provider keys and base URLs under **Settings -> My model keys**. They stay in the account's private folder with owner-only permissions.
- **Compare, usage, backup:** compare models side by side; usage by agent and model; export and import settings, memories, custom agents and workflows.
- **CLI:** `python cli/devcrew.py --help` (`login`, `--token` or `DEVCREW_TOKEN` for servers with logins).

## Run as a SaaS

`docs/SAAS.md` has the full guide: plans and limits, the admin console, the API, HTTPS setup and what is not included (payments).

Short version:

1. Start the server on `0.0.0.0` behind HTTPS with `DEVCREW_AUTH=1`.
2. Make the first admin account.
3. Open **Settings -> SaaS plans and platform** to open sign-ups and set team plans.
4. Back up the whole `DEVCREW_HOME` folder.

## Install and start

Linux and macOS:

```bash
bash scripts/install.sh
bash scripts/start.sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Open http://127.0.0.1:8000. API docs: http://127.0.0.1:8000/docs.

### Windows standalone copy (no Python needed)

Download `DevCrew-0.8.0-windows-x64.zip` from the
[v0.8.0 release](https://github.com/zaydsafi/devcrew/releases/tag/v0.8.0), unpack it to a
folder you can write in, and double-click `DevCrew.bat`. Keep the black window open.
The browser opens at http://127.0.0.1:8000. If Windows SmartScreen warns you, press
**More info**, then **Run anyway**. If the firewall asks, allow Python for
`127.0.0.1:8000`. If the page does not open, see `docs/INSTALL.md` section 9.

To develop the interface with hot reload:

```bash
cd frontend && npm run dev   # http://127.0.0.1:3000, proxies /api and /ws to port 8000
```

## First task

1. Open **Settings**, choose OpenRouter, paste a key, press **Test** and **Load models**.
2. Press **Open** in the left panel and select a folder on your computer.
3. Type a task in the chat and press **Start run**. Approve commands and the merge when asked.
4. Or open **Team -> Team templates**, use a template, and run the workflow.

No key? Turn on **Demo mode** in Settings. A fake model answers; the pipeline is real and the results are marked as demo output.

## Command-line tool

```bash
python cli/devcrew.py projects
python cli/devcrew.py open /path/to/project
python cli/devcrew.py run <project_id> "Add a health check endpoint with a test" --mode act --watch
python cli/devcrew.py approve <run_id>
python cli/devcrew.py workflow <project_id> <workflow_id> "Fix the login bug"
python cli/devcrew.py stop-all
```

Set `DEVCREW_URL` if the server is not on http://127.0.0.1:8000. When logins are required, run `python cli/devcrew.py login <user> <password>` and save the token as `DEVCREW_TOKEN` (or pass `--token`).

## Tests

```bash
cd backend && ../.venv/bin/python -m pytest -q
```

The tests use a fake model and a real local server process. They need no network and cost nothing.

## Troubleshooting

**A run stops with a provider error.** DevCrew shows a short reason, not the raw provider text:

- `The provider refused the API key (401)` - the key is wrong, expired or from another provider. Save a new key under **Settings -> Model keys** and press **Test**.
- `The provider does not know this model or function (404)` - for example OpenRouter answers `Function ... not found for account` when the model id is wrong or the key does not belong to that account. Press **Load models**, pick the model from the list, and check that the key is an OpenRouter key.
- `The provider account has no credit or reached its quota` - add credit, or pick a free model.
- `The provider is rate-limiting this key (429)` - wait and start the run again.

Run **Demo mode** in Settings to test the pipeline without a key.

**The page does not load.** Check that the server is up: `curl http://127.0.0.1:8000/api/health`. The start script prints the port it uses.

**Login is asked on a shared server.** That is expected: a network address or `DEVCREW_AUTH=1` turns login on. Make the first admin on the first-run screen.

## Safety rules

- Agents can only touch the project folder you select.
- Commands, installs, pushes and deploys need your approval unless Docker is available or you choose Autonomous mode.
- Text in files, documents and command output is data, not instructions.
- The server listens on 127.0.0.1 by default and login is off there. When you bind it to a network address (for example `DEVCREW_HOST=0.0.0.0` for phone access) or set `DEVCREW_AUTH=1`, login is required. Create the first admin on the first-run screen. Viewer accounts are read-only. The audit log records changes.
- Web tools respect the network allow list. MCP servers and plugins run local commands/code that you choose; install only what you trust.

## Deploy to shared hosting (cPanel / Brixly)

1. Build the frontend: `cd frontend && npm run build`.
2. Upload `backend/`, `frontend/dist/`, `passenger_wsgi.py` and `requirements.txt` to your subdomain folder.
3. In cPanel, create a Python app: root = that folder, URL = your subdomain, startup file = `passenger_wsgi.py`, entry point = `application`.
4. Run **Pip Install** on `requirements.txt`, then restart the app.
5. Open the subdomain and create the first admin account. Set `DEVCREW_AUTH=1` is already set by `passenger_wsgi.py`.

Data is stored in the `data/` folder inside the app root. Back it up.

## License

MIT. All dependencies are free and open source.


## Google (Gmail) login

Set these environment variables before starting the server:

- `GOOGLE_CLIENT_ID` - OAuth client ID from Google Cloud Console.
- `GOOGLE_CLIENT_SECRET` - OAuth client secret.
- `GOOGLE_REDIRECT_URI` - optional, defaults to `http://<host>/api/auth/google/callback`.

Create an OAuth 2.0 client (Web application) in Google Cloud Console and add the redirect URI. When the variables are set, the login screen shows "Sign in with Google".
