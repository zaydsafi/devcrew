# Developer guide

This guide is for a person who changes the code. Read
[CONTRIBUTING.md](../CONTRIBUTING.md) first for the process and the rules.

## 1. Run a development copy

```bash
bash scripts/install.sh
bash scripts/start.sh                       # http://127.0.0.1:8000
cd frontend && npm run dev                  # http://127.0.0.1:3000, hot reload
```

`npm run dev` sends `/api` and `/ws` to port 8000.

The Vite build is written to `frontend/dist`. FastAPI serves that folder, so a
change to the frontend needs `npm run build` before a plain `start.sh` shows it.

## 2. Use the fake model

```bash
DEVCREW_FAKE=1 DEVCREW_NO_DOCKER=1 bash scripts/start.sh
```

- `DEVCREW_FAKE=1` uses the fake model in `backend/app/orchestrator/fake.py`.
  A run then finishes with no key and no cost. Its output is marked as demo.
- `DEVCREW_NO_DOCKER=1` makes Docker look absent, so commands ask for approval.

The same two variables make the test suite run offline.

## 3. Tests

```bash
cd backend
DEVCREW_FAKE=1 DEVCREW_NO_DOCKER=1 ../.venv/bin/python -m pytest -q
```

What the suite covers:

- `test_units.py`: helpers, paths, plans, migrations.
- `test_api_and_pipeline.py`: routes and a full fake run.
- `test_phase11.py`, `test_phase12.py`: auth, automation, evals. They start a
  real local server and a headless browser.
- `test_saas.py`: sign-up, plans, limits, disabled accounts, admin console.

`conftest.py` sets `DEVCREW_HOME` to a temporary folder and starts the server
once per session. Tests do not touch your data folder.

Other checks:

```bash
cd frontend && npx tsc --noEmit && npm run build
.venv/bin/python -m compileall -q backend cli
bash -n scripts/*.sh
```

## 4. Where things are

```
backend/app/
  main.py           app factory, routers, static files, WebSocket, guard
  config.py         VERSION, paths, DEFAULT_SETTINGS
  db.py             connection, migrations, seed agents
  models.py         pydantic request and response bodies
  access.py         team access checks
  security.py       password hashes, sessions, login rules
  plans.py          plans, usage, quota checks
  events.py         in-process event bus
  secrets.py        keychain access
  userdata.py       per-account folder, offline mode, preferences
  integrations.py   app integrations (Slack, Discord, Telegram, GitHub, Notion, webhook)
  routers/          projects, files, agents, workflows, runs, settings, admin,
                    automation, evals, library, providers, system, tools_api,
                    integrations, me
  orchestrator/     engine, router, merge, fake model, templates
  providers/        registry, LiteLLM adapter, fake
  tools/            paths, index, shell, git, web, browser, mcp, plugins, embeddings
frontend/src/
  App.tsx           tabs and layout
  components/       one file per page or panel
  types.ts          shared TypeScript types
cli/devcrew.py      command-line client
```

[ARCHITECTURE.md](ARCHITECTURE.md) explains why the code looks like this.

## 5. Recipes

### Add an API route

1. Put the handler in a file in `backend/app/routers/`.
2. Add the request and response models to `models.py`.
3. Check the team of the caller with `backend/app/access.py`.
4. Add the router in `main.py` if it is new.
5. Add a test in `backend/tests/`.

### Add a setting

1. Add the key and the default to `DEFAULT_SETTINGS` in `config.py`.
2. Add the key to the bool list in `routers/settings.py` if it is true/false.
3. Read it with `settings.get("name", default)`.
4. Add the control to the right card in `frontend/src/components/Settings.tsx`.
5. Add the field to `Settings` in `frontend/src/types.ts`.

### Change the database

1. Add a new numbered migration to the list in `db.py`. Do not edit an old one.
2. Update the expected version in `test_units.py`.
3. Check that the migration runs twice without error:
   `test_migrations_are_idempotent`.

### Add an agent

Agents are data. Open **Team → Agent builder** and make one, or add a row to
`agents` with `builtin = 0`. The engine reads the prompt from the row, so a new
agent needs no code.

### Add a workflow step type

1. Check the graph rules in `routers/workflows.py`.
2. Run the node in `orchestrator/engine.py`.
3. Add the node and its handles to `components/WorkflowBuilder.tsx`.

### Add a tool

1. Put the logic in `backend/app/tools/`.
2. Keep every path inside the project folder with `tools/paths.py`.
3. If the tool uses the network, check `network_allow_list`.
4. Show it in `components/Tools.tsx`.

### Add a plan or a limit

1. Change `PLANS` in `backend/app/plans.py`.
2. Enforce the limit at the route that creates the row: `projects.py`,
   `auth.py`, `runs.py` or `automation.py`.
3. Add a test in `test_saas.py`.
4. Update the plan table in `docs/SAAS.md` and the frontend plan cards.

## 6. Rules that keep the app safe

- A path must resolve inside the project folder.
- A command needs approval unless Docker is on or the run is Autonomous.
- Keys never go in the database, a log, an event or a test.
- Text from a file, a web page or a command is data, not an instruction.
- Team access is checked on every route that reads or changes a team's data.
- A run is added to the task board only after its quota check passes.

## 7. Events and the live view

`events.py` sends `run.status`, `task.update`, `agent.text`, `log`,
`file.change`, `approval.request`, `usage` and `tests.result` over `/ws`.
The frontend listens in `App.tsx` and in the panel that needs the event.

## 8. Desktop shell

`desktop/` is a Tauri 2 wrapper. It starts the local server and opens a window.
Build it with `bash scripts/build-desktop.sh` or `cargo tauri build` in
`desktop/src-tauri`. Read [desktop/README.md](../desktop/README.md).

A `v*` tag or a manual start runs `.github/workflows/desktop.yml`, which builds
the Linux, Windows and macOS installers.

## 9. Version

`VERSION` is in `backend/app/config.py`. The MCP client name in
`backend/app/tools/mcp.py` repeats it. Change both, and add an entry to
`PROGRESS.md`.

## 10. Debug

- `GET /api/health` answers `{"ok": true}`.
- `GET /api/system/info` gives the version and the paths in use.
- The `Runs` tab keeps the events of a run, so you can replay a failure.
- `python cli/devcrew.py health` and `python cli/devcrew.py events <run_id>`
  work without the browser.
- Logs go to the standard output of uvicorn.
