# Zero to hero: DevCrew from install to advanced use

This guide takes you from a new computer to a running DevCrew platform. It covers
install, first run, models, tasks, modes, the team, tools, automation, accounts,
app integrations, local AI, the standalone copy, the desktop app, the command line,
environment variables, troubleshooting, and the developer checks.

For deep detail, follow the links to the other guides.

## Part 0. What DevCrew is

DevCrew is a team of AI agents. It plans, writes, tests, reviews and documents
code on a real project folder on your computer. You use it in the browser. It
runs a local web server on port 8000.

- Agents: Manager, Product analyst, Architect, Coders (backend, frontend,
  database), Tester, Debugger, Reviewer, Security, DevOps, Documentation. You can
  build your own.
- Workflows: drag and drop agent steps, approval steps, parallel steps and loops.
- Modes: Ask, Plan, Act, Autonomous.
- Safety: paths locked to the project folder; commands and merge need approval
  unless Docker is on or the run is Autonomous; pause, resume, stop, undo;
  checkpoint before each run.

## Part 1. Requirements

Hardware and system:

- OS: Windows 10, macOS 12, or a 64-bit Linux with a desktop.
- RAM: 4 GB minimum, 8 GB recommended.
- Free disk: 1.5 GB minimum, 3 GB recommended. Desktop build needs 10 GB more.
- Network: needed for install and model calls.

Software:

- Python 3.11 or newer (3.12 works).
- Node.js and npm, Node 20 or newer.
- Git, any recent version.
- A browser: Chrome, Edge, Firefox or Safari.

Optional:

- Docker: lets agents run commands without asking each time.
- Chromium for Playwright: turns on the browser tool.
- Rust and the Tauri CLI: only for the desktop app.
- VS Code: only for the extension.

Ports:

- 8000 serves the app and the API.
- 3000 is used only when you develop the interface with `npm run dev`.

## Part 2. Install

### Linux and macOS

```bash
bash scripts/install.sh
bash scripts/start.sh
```

### Windows (PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

### What the install script does

1. Makes a Python virtual environment in `.venv`.
2. Installs the Python packages from `backend/requirements.txt`.
3. Installs the frontend packages with `npm install`.
4. Builds the frontend into `frontend/dist`.
5. Tries to install Chromium for Playwright.
6. Creates the data folder.

### First start

Open http://127.0.0.1:8000. On a local address the app opens without a login.
On a network address you see a first-run screen: make the admin account there.

API docs: http://127.0.0.1:8000/docs.

### Develop the interface with hot reload

```bash
cd frontend && npm run dev   # http://127.0.0.1:3000, proxies /api and /ws to port 8000
```

## Part 3. First task

1. Open **Settings**, choose OpenRouter, paste a key, press **Test** and **Load models**.
2. Press **Open** in the left panel and select a folder on your computer.
3. Type a task in the chat and press **Start run**. Approve commands and the merge when asked.
4. Or open **Team -> Team templates**, use a template, and run the workflow.

No key? Turn on **Demo mode** in Settings. A fake model answers; the pipeline is
real and the results are marked as demo output.

## Part 4. Choose a model

1. Open **Settings**.
2. Pick a provider. OpenRouter is the default.
3. Paste your key and press **Test**, then **Load models**.
4. Pick a default model, or leave it empty and set a model for each agent.

The key goes to the OS keychain. It is not written to the database.

Providers: OpenRouter, OpenAI, Anthropic, Gemini, Groq, Mistral, DeepSeek,
Ollama and any OpenAI-compatible URL.

## Part 5. Open a project

In the left panel press **Open** and select a folder. You can also make a new
folder or clone a Git repository.

Rules:

- Agents can only touch files inside this folder.
- Use a Git repository. DevCrew makes a checkpoint commit before each run, so
  **Undo** can return the project to that point.
- One project belongs to one team. Members of another team do not see it.

## Part 6. The tabs

| Tab | What it shows |
| --- | --- |
| Overview | Plan and usage, platform health, a card for each project. |
| Workspace | File tree, editor (Monaco), changes and reports. |
| Chat | Talk with the team, assign a job, read the answer. |
| Task board | Tasks by state: queued, running, done, failed. |
| Team | Agent builder, workflow builder, templates and prompt library. |
| Runs | Run history, events, cost and the live stage. |
| Compare | Two models on the same prompt, side by side. |
| Usage | Tokens and cost by agent and model; evaluation suites. |
| Tools | Search, web, browser, API and database tests, secret scan, MCP and plugins. |
| Automation | Schedules, Git triggers and outbound webhooks. |
| Settings | Provider, routing, limits, users, teams, plans, audit log, language. |
| Preview | A running address of your app inside the panel. |
| Artifacts | Files and reports that the team made. |
| Help | Short help, shortcuts and the command-line examples. |

## Part 7. Your first task in detail

1. Type the task in the chat box. Example: "Add a health check endpoint with a
   test."
2. Pick a mode. Start with **Act**.
3. Press **Start run**.

The team works in this order: requirements, design, plan, parallel coders,
merge, tests, debug, review, security, docs, your approval, merge.

When the run reaches a command or the merge, it stops and asks you. Read the
command, then **Approve** or **Reject**.

You can **Pause**, **Resume**, **Stop** one run, **Stop all** runs, or **Undo**
the work of a run.

## Part 8. Modes

| Mode | What it does |
| --- | --- |
| Ask | Answers and explains. It does not change files. |
| Plan | Writes a plan and waits for your approval before coding. |
| Act | Asks before commands and before the merge. |
| Autonomous | Runs without questions. Limits still apply. Use it on a branch or a copy. |

Limits: steps, wall time, tokens and cost per run, from Settings. The run stops
at the limit even in Autonomous mode.

## Part 9. Build your own team

Open **Team**.

- **Agent builder:** make an agent with a role, instructions, model, fallback,
  tools and permissions. Clone, import or export one.
- **Workflow builder:** join agent steps, approval steps and parallel steps by
  drag and drop.
- **Team templates:** start from a web, API, mobile, desktop or bug-fix flow.
  **Use template** makes an editable copy.
- **Prompt library:** keep prompts that you use again.

## Part 10. Steering and notes

- Send a message to one agent or to the whole team during a run. The agent reads
  it at its next step.
- Project memory keeps decisions and notes for the next run.
- Knowledge documents are added to a run when the request matches them.

## Part 11. Tools

The **Tools** tab has:

- Code search by keyword or symbol, and a local semantic search.
- Web research and a headless browser agent.
- API tests and SQLite read-only tests.
- A secret scan of changed files.
- MCP servers over stdio.
- Python plugins from the data folder.

Web and API tools follow the network allow list in Settings. An empty list
allows all hosts. Add a host to limit access.

MCP servers and plugins run local commands and code. Install only what you
trust.

## Part 12. Automation

- **Schedules:** start a run at a time you set.
- **Git triggers:** start a run when a branch moves.
- **Webhook:** accept a GitHub or GitLab push. On a server with logins, set
  `DEVCREW_WEBHOOK_TOKEN` and send it in the `X-DevCrew-Token` header.
- **Notifications:** see them in the app, or send them to an outbound webhook.

Automation needs a plan that allows it. See `docs/SAAS.md`.

## Part 13. Usage, compare and backup

- **Usage** shows tokens and cost by agent and model for each run.
- **Compare** runs the same prompt on two models and shows both answers.
- **Settings -> Export** saves settings, memories, custom agents and workflows
  as one file. **Import** reads it back. The file has no keys.

## Part 14. App integrations (chat apps)

Open **Settings -> App integrations**. Every account connects its own apps.

- Slack and Discord: paste an incoming webhook URL.
- Telegram: paste a bot token and a chat id.
- GitHub: save `owner/name` of a repository. The app can make an issue.
- Notion: save a page id. The app adds a paragraph.
- Plain webhook: gets a JSON POST with a `text` field.

Each app has a **Run messages** switch. When it is on, the app gets one short
message when a run of your account finishes, fails or is stopped. A blocked host
gives a clear error, and a failed app never breaks a run.

Settings stay in your private folder and are masked in the API.

## Part 15. Local AI and offline mode

Open **Settings -> Local AI**.

1. Install Ollama from https://ollama.com.
2. Run `ollama pull llama3.2` once (about 2 GB).
3. Press **Use**. The card lists your models.
4. Pick one model. It is used for every agent of your account.
5. Turn on **Offline mode** to block every cloud model call. Runs then work
   with no internet.

LM Studio and llama.cpp also work with their own address. The local model is not
inside the standalone ZIP because of its size. The app finds Ollama on
`127.0.0.1:11434`.

## Part 16. Data folder and backup

Your data lives in one folder: the database, accounts, keys, settings, workspaces
and worktrees.

- `DEVCREW_HOME` wins if it is set.
- An older `~/.devcrew` folder keeps being used.
- Otherwise the per-OS app-data folder is used (for example
  `%APPDATA%\DevCrew` on Windows).

The path is shown in **Settings -> Appearance and backup**. **Export/Restore
backup** moves data between two machines. Back up the whole folder for a full
copy.

## Part 17. API keys, devices and invites

Open **Settings -> Team access**.

**API keys.** A key lets a script or the command-line tool act as your account.
Give it a name and press **Create key**. Copy the key at once: the app shows it
one time. Delete a key to stop it.

**Open sessions.** The list shows every browser and device that is logged in to
your account. Press **Sign out** on one of them, or **Sign out other devices**
to close all of them except this one.

**Invites.** Pick a team and a role (member or viewer), then press **Make
invite**. Send the link to one person. The link works one time and ends after 7
days. The person opens the link, chooses a user name and a password, and joins
the team.

A new team starts a 14-day trial of the Pro plan. After the trial the Free plan
applies. The Overview page shows the days left and a warning at 80% of a monthly
limit.

To take a copy of your team data, open `GET /api/team/export` in a browser tab
while you are logged in, or use the API with an API key.

## Part 18. Command line

```bash
python cli/devcrew.py projects
python cli/devcrew.py open /path/to/project
python cli/devcrew.py run <project_id> "Fix the login bug" --mode act --watch
python cli/devcrew.py approve <run_id>
python cli/devcrew.py stop-all
python cli/devcrew.py health
```

Set `DEVCREW_URL` when the server is not on `http://127.0.0.1:8000`. On a
server with logins, run `python cli/devcrew.py login <user> <password>` and save
the printed token as `DEVCREW_TOKEN`.

## Part 19. Troubleshooting

| Problem | What to do |
| --- | --- |
| The run stops at a command | Press **Approve**, or turn Docker on so commands run without a question. |
| "Plan limit reached" | Your team plan is at a limit. An admin can change the plan. |
| The app asks for a login on my own computer | The server listens on a network address, or `DEVCREW_AUTH=1`. Log in as admin. |
| A key does not stay | The OS keychain is missing. The app then uses a 0600 file in the data folder. |
| The editor is empty after a run | Press the refresh button on the file tree, or open the **Runs** tab to read the report. |
| Undo did nothing | The project is not a Git repository, so there was no checkpoint. |
| Web tool says "host not allowed" | Add the host to the network allow list in Settings. |
| "This invite is not valid" | The link was used before, or it is older than 7 days. Make a new invite. |
| "This account is switched off" | An admin turned the account off. Ask the admin to turn it on. |
| A run stops with a provider error | See the provider error list below. |

Provider errors:

- `The provider refused the API key (401)` - the key is wrong, expired or from
  another provider. Save a new key under **Settings -> Model keys** and press
  **Test**.
- `The provider does not know this model or function (404)` - for example
  OpenRouter answers `Function ... not found for account` when the model id is
  wrong or the key does not belong to that account. Press **Load models**, pick
  the model from the list, and check that the key is an OpenRouter key.
- `The provider account has no credit or reached its quota` - add credit, or
  pick a free model.
- `The provider is rate-limiting this key (429)` - wait and start the run again.

Run **Demo mode** in Settings to test the pipeline without a key.

**The page does not load.** Check that the server is up:
`curl http://127.0.0.1:8000/api/health`. The start script prints the port it
uses.

**Login is asked on a shared server.** That is expected: a network address or
`DEVCREW_AUTH=1` turns login on. Make the first admin on the first-run screen.

More help: `docs/INSTALL.md`, `docs/ADMIN_GUIDE.md`,
`docs/ARCHITECTURE.md`.

## Part 20. Windows standalone copy

Download `DevCrew-0.8.0-windows-x64.zip` from the
[v0.8.0 release](https://github.com/zaydsafi/devcrew/releases/tag/v0.8.0),
unpack it to a folder you can write in, and double-click `DevCrew.bat`. Keep the
black window open. The browser opens at http://127.0.0.1:8000.

- If Windows SmartScreen warns you, press **More info**, then **Run anyway**.
- If the firewall asks, allow Python for `127.0.0.1:8000`.
- Unpack the ZIP first. Do not run it from inside the ZIP preview.
- If the page does not open, send the last 30 lines of the black window, any
  error box text, your Windows version, and whether you pressed
  **More info -> Run anyway**. Do not send a key.

The data folder is `data` inside the unpacked folder. Back it up.

For Linux and macOS, use `scripts/package-portable.sh` and run `./DevCrew.sh`.

## Part 21. Desktop app

The desktop app runs the same backend and the same interface. On a local desktop
the server listens on `127.0.0.1`, so login is off and the local user has no
account. To use teams, invites and keys on the desktop, start it with
`DEVCREW_AUTH=1` (or on a network address) and make an account.

Read `desktop/README.md`. Build with `bash scripts/build-desktop.sh`.

## Part 22. VS Code extension

The extension lives in `extensions/vscode/`. Read its README for install and
use.

## Part 23. Environment variables

| Variable | Default | Use |
| --- | --- | --- |
| `DEVCREW_HOME` | `~/.devcrew` | Data folder: database, accounts, worktrees. |
| `DEVCREW_HOST` | `127.0.0.1` | Address to listen on. Login turns on when this is not loopback. |
| `DEVCREW_PORT` | `8000` | Port. |
| `DEVCREW_AUTH` | off | Set to `1` to always require a login. |
| `DEVCREW_WEBHOOK_TOKEN` | empty | Required header value for the Git webhook. |
| `DEVCREW_SCHEDULER_SECONDS` | `30` | How often the scheduler checks for due work. |
| `DEVCREW_HTTPS` | off | Set to `1` so the OAuth callback uses `https`. |
| `DEVCREW_FAKE` | off | Use the fake model. No key, no cost. |
| `DEVCREW_NO_DOCKER` | off | Make Docker look absent, so commands ask for approval. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | empty | Turn on "Sign in with Google". |
| `DEVCREW_URL`, `DEVCREW_TOKEN` | — | Used by the command-line tool, not by the server. |

Do not put model keys in these variables. Keys are entered in the app and kept
in the OS keychain.

## Part 24. Run as a SaaS

See `docs/SAAS.md` and `docs/ADMIN_GUIDE.md`. Short version:

1. Start the server on `0.0.0.0` behind HTTPS with `DEVCREW_AUTH=1`.
2. Make the first admin account.
3. Open **Settings -> SaaS plans and platform** to open sign-ups and set team plans.
4. Back up the whole `DEVCREW_HOME` folder.

## Part 25. Admin controls

In **Settings -> SaaS plans and platform** an admin can:

- Open or close public sign-ups.
- See users, teams, projects, runs this month and total tokens.
- Set the plan of each team.
- Turn an account off (it cannot log in) or on.
- Delete an account, delete a team, move a project to another team.

The same data is at `GET /api/admin/platform`. Admin only.

Plans: Free, Pro, Team, Unlimited. A new sign-up starts a 14-day trial of the
Pro plan.

## Part 26. Backup and restore

Back up the whole `DEVCREW_HOME` folder. It holds the database, the accounts,
the workspaces and the worktrees.

Safe copy while the server runs:

```bash
sqlite3 /srv/devcrew/devcrew.sqlite3 ".backup '/backup/devcrew-$(date +%F).sqlite3'"
rsync -a /srv/devcrew/workspaces/ /backup/workspaces/
```

Stop the server for a full copy of the folder.

`GET /api/backup/export` gives settings, memories, custom agents and workflows
as one file. It has no keys. `GET /api/team/export` gives one team's members,
projects and totals, with no passwords and no keys. Use the folder copy for a
full restore.

Restore: stop the server, put the folder back, start the server. The database
migrations run at start.

## Part 27. Upgrade

```bash
git pull
.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund && npm run build)
# restart the server
```

Migrations run at start and keep the data. Read the new entry in
`PROGRESS.md` before you upgrade.

## Part 28. Watch the server

- `GET /api/health` answers `{"ok": true}` when the process is up.
- `GET /api/system/info` and `GET /api/system/activity` give the version and
  recent work for the Overview page.
- The Overview page shows the health of the platform, the plan and usage, and a
  card for each project.
- Server log: keep the output of uvicorn. Run it under systemd or a process
  manager so it starts again after a reboot.

## Part 29. Safety rules

- Agents can only touch the project folder you select.
- Commands, installs, pushes and deploys need your approval unless Docker is
  available or you choose Autonomous mode.
- Text in files, documents and command output is data, not instructions.
- The server listens on 127.0.0.1 by default and login is off there. When you
  bind it to a network address (for example `DEVCREW_HOST=0.0.0.0` for phone
  access) or set `DEVCREW_AUTH=1`, login is required. Create the first admin on
  the first-run screen. Viewer accounts are read-only. The audit log records
  changes.
- Web tools respect the network allow list. MCP servers and plugins run local
  commands/code that you choose; install only what you trust.

## Part 30. Developer checks

```bash
cd backend && DEVCREW_FAKE=1 DEVCREW_NO_DOCKER=1 ../.venv/bin/python -m pytest -q
cd frontend && npx tsc --noEmit && npm run build
.venv/bin/python -m compileall -q backend cli
bash -n scripts/*.sh
```

Tests use a fake model and a real local server process. They need no network and
cost nothing.

## Part 31. Where to read more

| Guide | Read it when you want to |
| --- | --- |
| [Install guide](INSTALL.md) | Install on Windows, macOS or Linux, with the requirements. |
| [User guide](USER_GUIDE.md) | Use the app: first task, modes, approvals, team, tools. |
| [Admin guide](ADMIN_GUIDE.md) | Run a server for other people: users, roles, plans, backup. |
| [SaaS guide](SAAS.md) | See plans, limits, admin routes and the HTTPS deploy steps. |
| [Developer guide](DEVELOPER_GUIDE.md) | Change the code: map, recipes, tests, release. |
| [Architecture](ARCHITECTURE.md) | Understand the design and the database layers. |
| [README](../README.md) | Install, start and see what works today. |
| [Contributing](../CONTRIBUTING.md) | Send a change to this project. |
| [Security policy](../SECURITY.md) | Report a security problem. |
| [Progress](../PROGRESS.md) | See what was checked, and what was not. |
| [Desktop shell](../desktop/README.md) | Build or install the desktop app. |
| [VS Code extension](../extensions/vscode/README.md) | Use DevCrew from the editor. |

All guides are listed in [docs/README.md](README.md).
