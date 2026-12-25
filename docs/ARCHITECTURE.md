# Architecture

## Shape

```
Browser (React + TypeScript + Tailwind + Monaco)
   │  REST /api  ·  WebSocket /ws
   ▼
FastAPI (Python)
   ├─ routers      projects, files, providers, agents, runs, approvals, usage, compare
   ├─ orchestrator run engine, scheduler, checkpoints, approvals gate
   ├─ agents       contracts, prompts, structured output parsing
   ├─ providers    LiteLLM adapter, retries, fallback, cost
   ├─ tools        files, index, shell, git worktrees
   ├─ memory       notes and decisions per project
   └─ SQLite       migrations in backend/app/db.py
        │
        ├─ models: OpenRouter, OpenAI, Anthropic, Gemini, Groq, Mistral, DeepSeek, Ollama, custom
        └─ your project folder (Git repo, one worktree per coder task)
```

One process serves the API, the WebSocket and the built frontend. One port by default. The server binds to `127.0.0.1`.

## Why these choices

- **Custom durable scheduler instead of LangGraph for the run engine.** The Manager writes the task graph at run time and every task needs a worktree, a checkpoint and a pause point. A small scheduler in `orchestrator/engine.py` keeps that in one place; LangGraph fits the fixed workflow builder of Phase 8. The engine keeps a node contract (`stage(state) -> next stage`) so a LangGraph backend can replace it.
- **LiteLLM for model access.** One call shape for eleven providers, and it reports token usage and cost.
- **`keyring` for keys.** The OS keychain is the only store. A 0600 file is the fallback when no keychain exists. Keys never go into the database, events, prompts or Git.
- **One database, versioned migrations.** `schema_version` table, plain SQL migrations, no ORM. Easy to inspect and to back up.
- **Git as the undo button.** A checkpoint commit before a run, one branch per run, one worktree per coder task. Reject or stop means `git reset --hard` on the project.
- **Approval gate inside the engine.** The engine raises `PauseRun` at a gate, stores the stage, and the decision resumes it. This makes command approval, merge approval and crash recovery one mechanism.

## Folder structure

```
backend/app/
  main.py            app factory, routers, static frontend, WebSocket
  config.py          data folder, defaults, feature flags
  db.py              connection, migrations, seed agents
  models.py          pydantic request and response models
  events.py          in-process event bus for WebSocket
  secrets.py         keychain access
  providers/         registry, litellm adapter, fake model
  agents/specs.py    the ten agent contracts
  tools/             paths, index, shell, git
  orchestrator/      engine, fake model, parse helpers, team templates
  routers/           projects, providers, agents, workflows, library, runs, settings
cli/devcrew.py       command-line client (stdlib only)
tests/               pytest, fake model, tmp project
frontend/src/        pages and components
scripts/             install and start
docs/                architecture, agent contracts
```

## Run lifecycle

```
start → requirements → design → plan → coders (parallel) → merge → testing
      → debug (≤3) → review → security → docs → approval → finish
```

Each stage saves `runs.state` (JSON) and a task row. A restart reads the state and continues at the stage that did not finish. Stop sets the status, the engine leaves at the next stage boundary. Undo resets the project to the checkpoint commit.

## Task states

`queued → running → testing → review → needs_approval → done`, plus `failed`, `cancelled`.

## Team layer (migration 2)

- **Custom agents:** rows in `agents` with `builtin = 0`, plus `output` format (`text`, `plan`, `files`, `docs`). The engine reads the prompt from the row, so built-in and custom agents use the same call path.
- **Workflows:** `workflows.graph` holds nodes `{id, title, type: agent|approval, agent_id, description, depends_on, repeat, x, y}`. A run with `mode = workflow` and `workflow_id` executes ready nodes in parallel waves, saves `wf_done` after every node, and ends at the same merge approval as a normal run. Cycles and missing agents are rejected when the workflow is saved.
- **Template copies:** built-in templates (`tpl-*`) are read-only and seeded on startup. "Use template" creates an editable copy.
- **Messages and steering:** `agent_messages` is the shared board. A message with `to_agent = '*'` or a specific agent id is added to that agent's next prompt (`_steering_text`), so steering needs no state sync with a running worker.
- **Modes:** `ask` and `act` use the normal gates; `plan` adds a gate after planning; `autonomous` skips command, merge, approval and plan gates but still stops at the budget gate.
- **Knowledge:** `documents` rows are ranked by word overlap with the run request and added to the prompt inside `<document>` data tags.
- **Recovery:** on startup, `recover_interrupted()` resumes runs left in `running`, resets interrupted coder tasks to `queued`, marks other interrupted tasks `failed`, and stops runs left in `stopping`.

## Events

`run.status`, `task.update`, `agent.text` (streamed delta), `log`, `file.change`, `approval.request`, `usage`, `tests.result`.

## Limits

- Steps, wall time, tokens and cost caps per run, from settings.
- Parallel coders: 3 by default.
- One shell command at a time per run.
- No network tool yet, so agents cannot fetch URLs.

## Team, automation and access layer (migration 3)

- **Auth:** `security.py` stores PBKDF2-HMAC-SHA256 password hashes in `users` and SHA-256 hashes of random session tokens in `sessions`. The `guard` middleware in `main.py` requires a session cookie or `Authorization: Bearer` token when `DEVCREW_AUTH=1` or `DEVCREW_HOST` is not a loopback address. On loopback without that flag, requests act as the local admin. `viewer` is read-only. The WebSocket checks the same session and closes with code 4401.
- **Audit:** every non-GET `/api` request (except `/api/auth/*`, which logs in its own handlers) writes one `audit_log` row: actor, method + path, query, status, time. Bodies and secrets are not stored.
- **Model routing:** `orchestrator/router.py` is a pure function on (agent model, settings, step kind, prompt). Strong steps use `route_strong_model`, cheap steps `route_cheap_model`, privacy mode `route_private_model`.
- **Conflict resolution:** `orchestrator/merge.py` runs `git merge --no-commit`, reads conflicted files, asks the Debugger for full file contents without markers, writes them inside the project, then commits. Two attempts, then abort. Used by the coder merge and the final merge.
- **Semantic search:** `tools/embeddings.py` hashes words and character trigrams into a 192-dimension vector (blake2b, signed buckets) and ranks 35-line chunks by cosine similarity. Local only, no model download.
- **MCP and plugins:** `tools/mcp.py` is a line-delimited JSON-RPC 2.0 client (initialize, tools/list, tools/call) over stdio. `tools/plugins.py` loads `*.py` files from `<data>/plugins` with a `call(tool, args)` function. Both are started only by explicit user action.
- **Tools and allow list:** `tools/web.py` fetches pages, strips HTML, returns text and links, and checks `network_allow_list` (exact host or subdomain). API test uses `httpx` with the same check and also checks redirect targets. DB test opens SQLite files inside the project read-only and accepts SELECT/PRAGMA/WITH only. `tools/secret_scan.py` matches key/token/private-key/password patterns on changed files in the security stage and on demand.
- **Automation:** `scheduler.py` runs a background loop (started in the lifespan, every 30s) that starts due `scheduled_tasks` rows and checks `git_triggers` with `git rev-parse refs/heads/<branch>`. `POST /api/schedules/tick` runs a pass on demand. `POST /api/git/webhook?project_id=...` accepts GitHub/GitLab push payloads; set `DEVCREW_WEBHOOK_TOKEN` to require `X-DevCrew-Token`. `notify.py` stores `notifications`, publishes them on the WebSocket and POSTs matching `webhooks` with a 4s timeout in a worker thread.
- **Evals:** `eval_suites` rows hold JSON cases; `run_suite` calls each target model (or `agent:<id>` model) once per case, checks expected text or valid JSON, stores per-case rows in `eval_results`, and returns per-target pass rate, time, tokens and cost.
- **Frontend:** `AuthScreen` handles setup and login; `Tools.tsx` the tools/MCP/plugin panels; `HelpPanel.tsx` the help page; `TerminalLog.tsx` the xterm.js terminal; `Usage.tsx` also hosts eval suites; `Settings.tsx` adds routing, allow list, users, audit and language; `Sidebar.tsx` adds semantic search; `i18n.ts` and `shortcuts.ts` hold translations and the shortcut map.

## App integrations and local AI

- **App integrations:** `integrations.py` stores per-account settings in the
  account's private folder. `routers/integrations.py` exposes masked CRUD and a
  test endpoint. Chat apps get one message per finished, failed or stopped run,
  sent in a background task with a 4 s per-app and 5 s group timeout; a failed
  app adds one warning line to the run log and never breaks the run. Hosts are
  checked against the network allow list.
- **Local AI:** `providers/llm.py` detects local URLs (localhost, 127.0.0.1,
  0.0.0.0, ::1, host.docker.internal, local, .local) and skips the key check.
  Offline mode is stored per account in `userdata.py` and refuses cloud
  providers before the key check. `routers/me.py` exposes `GET/PUT /api/me/local`.
  The engine sets the current user and uses the account's local model when
  offline.
- **Shared data folder:** `config.default_home()` checks `DEVCREW_HOME`, then an
  existing `~/.devcrew`, then the per-OS app-data folder. The browser app and
  the desktop app read the same folder.

## Security

- Every file path resolves inside the selected project folder.
- Commands need approval unless Docker is available and `sandbox` is on.
- File and web page text is passed to the model as data inside delimiters.
- Keys masked in every response; never logged and never stored in the database.
- Sessions use HttpOnly, SameSite=Lax cookies (Secure when the request is HTTPS); the database stores only token hashes.
- MCP servers and plugins run local commands/code chosen by the user. Only install what you trust.
- Web and API tools follow `network_allow_list`; empty list allows all hosts (the default, matching the rest of the local app).
