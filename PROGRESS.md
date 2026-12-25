# DevCrew progress

Updated: 2026-12-17 (fourth pass: verification and last missing features)

## Verified in this pass

- Backend: **49 pytest tests pass**: 37 pipeline/team/phase-11 tests, 10 unit tests, and 2 phase-12 tests. The phase-12 tests start a real local uvicorn server and a real headless Chromium browser.
- Code review fixes: the page route (`GET /{path}`) served any file on disk with an encoded `..` path (checked: `/%2e%2e/%2e%2e/backend/app/config.py` returned the source without login). It now keeps paths inside `frontend/dist`; a new test covers it and a live check returns the page index instead. Also fixed: chat and backup routes now check team access/admin role, `force` scheduler tick is admin-only, finished runs keep failed tasks as failed, test detection skips `node_modules` and other ignored folders, the CLI `workflow` command no longer takes an unused `--mode` flag, and two dead code lines were removed. `tsc --noEmit`, `vite build`, `compileall`, `node --check` on the VS Code extension and shell syntax checks pass.
- Live internet: web research and the browser agent fetched `https://example.com/` and saw the title "Example Domain".
- Real headless browser agent: read, click, fill and type work in real Chromium. The network allow list guards it. The click and type test uses a local test page.
- Real external MCP server: started `npx -y @modelcontextprotocol/server-everything` over stdio. The tool list returned 200. The `echo` tool returned "Echo: hello from devcrew".
- Real LiteLLM HTTP path: saved a custom OpenAI-compatible URL and key. Provider test found 1 model. Chat returned 200. A full autonomous run finished (`done`, 3116 tokens) through all stages. Two coders wrote the same file, the merge conflicted, and a model call resolved it. The final file was "# merged by mock". Tests passed and README was created. The endpoint was a local mock server that speaks the OpenAI protocol. No paid provider key was tested.
- LAN access: with the server on `0.0.0.0`, the page and API worked through the machine network address `10.90.167.33:3000`: health 200, no login 401, login 200, projects 200 with a Bearer token. Not tested from a separate phone.
- Interface in a real headless browser at the LAN URL: logged in as admin. The Automation tab showed Schedules, Git triggers and Webhooks. A schedule was created, listed and deleted from the page. Settings showed Teams (shared project spaces) and Project teams. A team was created from the page and seen in the list, then removed.
- VS Code extension: `vsce package` built a VSIX (5 files, 4.17 KB). A Node test harness with a mocked VS Code API ran against a live server: the status bar showed "DevCrew: idle", "Start a run" started run `692e94a1`, "Stop all" reported 1 stopped run, and "Open in browser" got the server URL. Not loaded in a real VS Code window.
- Tauri desktop: built on 2026-12-17 with Rust 1.100.1 and WebKitGTK 4.1 libraries installed in a local prefix under `/tmp/sysroot` (no root). `tauri build --bundles deb` finished and made the release binary `devcrew-desktop` (11.6 MB) and the Debian package `DevCrew_0.5.0_amd64.deb` (3.1 MB). Both are saved in `desktop/release/`. The package was malformed at first because this VM user id (9 digits) overflows the 6-character owner field of the `ar` format; I repacked the same files with `ar rD` and `dpkg-deb -I/-c` then read it cleanly. Icons were generated with `tauri icon`, and the icon list was added to `tauri.conf.json`. Run under Xvfb with software OpenGL (Mesa llvmpipe): the window "DevCrew" (1400x900) opened, the shell started the Python backend (health 200), and the window showed the DevCrew welcome page with all tabs. Screenshot: `docs/screenshots/desktop-window.png`. This was a virtual display with software rendering, not a physical GPU.
- Repeatable build: `scripts/build-desktop.sh` sets up Rust and the WebKitGTK libraries without root, builds the frontend when needed, runs `tauri build`, repacks a malformed `.deb`, and copies the files to `desktop/release/`. It was run and made `DevCrew_0.5.0_amd64.deb` and `DevCrew-0.5.0-1.x86_64.rpm` in `desktop/release/`. The AppImage step failed because this container has no FUSE for `linuxdeploy`. Windows `.exe` and macOS `.dmg` installers were not built on this Linux machine; `.github/workflows/desktop.yml` builds them on GitHub runners (`ubuntu-24.04`, `windows-latest`, `macos-latest`) on a `v*` tag or manual run.
- Not verified: a real paid provider API key; a real phone or other device on a LAN; the VS Code extension in a real editor; the desktop app on a physical desktop with a GPU; the Windows installer on a real Windows machine; a macOS installer and the AppImage (the GitHub workflow was not run because the repo has no remote).
- CPU-only desktop: `main.rs` now detects a missing GPU (`/dev/dri`, `/dev/nvidia0`) on Linux and sets software rendering (`LIBGL_ALWAYS_SOFTWARE=1`, `WEBKIT_DISABLE_DMABUF_RENDERER=1`). Tested under Xvfb with those variables removed from the launcher: the window showed the welcome page. Screenshot: `docs/screenshots/desktop-window-cpu.png`.
- Windows installer: cross-compiled on Linux with `cargo-xwin 0.25.0` (clang 18, lld-link, llvm-rc, MSVC CRT from `/tmp/xwin-cache`) and `makensis` from NSIS 3.09. `desktop/release/devcrew-desktop.exe` (PE32+ GUI, 8.6 MB) and `desktop/release/DevCrew_0.5.0_x64-setup.exe` (NSIS installer, 2.2 MB) were made. Not run on Windows. A first try failed with `cannot find binary path` because `makensis` was missing; installing `nsis` fixed it. A macOS installer cannot be built on Linux (needs the Apple SDK); the GitHub workflow builds it on a macOS runner.

## Done

### Phase 1: setup, backend, interface, provider chat
- [x] FastAPI app, SQLite with migrations (schema version 4 adds teams), static hosting of the built frontend, OpenAPI docs at `/docs`
- [x] Providers: OpenRouter (default), OpenAI, Anthropic, Gemini, Groq, Mistral, DeepSeek, Ollama, custom URL; keys in OS keychain; test, model list, free marking
- [x] Streaming chat over WebSocket, tokens and cost per agent and per run; retries and fallback model
- [x] Workspace UI: files, chat, Monaco editor, changes, reports, agent cards, task board, logs, usage, compare, settings
- [x] Dark and light mode, responsive layout, offline fake model for tests and demo

### Phase 2: one coding agent with approval
- [x] Project folder scoping, shell tool with Docker check, Git checkpoints, branch per run, undo
- [x] Approval queue, pause, resume, stop, checkpoint after each stage, three-attempt limit

### Phase 3: Manager, Coder, Tester and Debugger
- [x] Manager task graph with owners and dependencies
- [x] Durable task queue in SQLite: every task is a row with status, owner, attempts, logs, files, tokens and cost
- [x] Coder tasks run in parallel Git worktrees (limit configurable, default 3)
- [x] Per-task tests: after a coder commits, the detected test command runs in that worktree and the result is recorded on the task
- [x] Per-task retry (default 1, setting `max_task_retries`): the failed test output goes back to the coder as feedback, then the task fails clearly
- [x] Plan mode pauses after planning for your approval
- [x] Merge step, real test command, debugger loop (max 3), reviewer, security, docs, final approval

### Phase 4: parallel coders and merging
- [x] File locks: tasks that hint at the same file do not run in the same wave
- [x] Automatic conflict resolution by an agent: on a merge conflict the Debugger agent gets the conflicted files with markers and returns full resolved files; up to two tries, then the merge is aborted and the run stops with the conflict list (`orchestrator/merge.py`). The same path is used for the final merge. Verified through the real LiteLLM HTTP path with a local OpenAI-compatible mock model.

### Phase 6
- [x] Compare mode, project memory, run history with replay, backup export and import

### Phase 7
- [x] xterm.js live terminal in the log panel (`@xterm/xterm` + fit addon), fed by the same live log stream
- [x] Keyboard shortcut map (`frontend/src/shortcuts.ts`) with Alt+1..9 tab switch, `?` help, Ctrl+Shift+L theme, Esc; listed in Help
- [x] Tauri 2 desktop shell in `desktop/` (starts the local backend, opens a window, stops the backend on close). Compiled on Linux; the window showed the DevCrew page under Xvfb with software OpenGL (screenshot: `docs/screenshots/desktop-window.png`).

### Phase 8: agent control and teamwork
- [x] Agent builder: create, edit, clone, import and export agents with role, instructions, model, fallback, output format, tools and permissions (screen: Team -> Agent builder)
- [x] Workflow builder: visual canvas, drag to move, dependency edges, agent steps, approval steps, parallel steps (no shared dependency runs together), repeat (loop) 1 to 5, cycle check; save, clone, delete, run (screen: Team -> Workflow builder)
- [x] Team templates: web, API, mobile, desktop and bug-fix teams; use a template to create an editable copy (screen: Team -> Team templates)
- [x] Shared task board and team messages: agents post notes, you can post to the team or one agent (Task board tab)
- [x] Modes: Ask, Plan (approve the plan first), Act (approve commands and merge), Autonomous (no approvals, limits still apply)
- [x] Live steering: send a correction to one agent or all agents during a run; the agent reads it on its next step (agent card panel)
- [x] Automatic model routing (Settings -> Automatic model routing): visible heuristic by step kind and prompt size (strong model for plan/design/debug/review/security/merge, cheap model for docs/tests/short code), plus privacy mode that sends every step to a private model (for example local Ollama). Unit-tested.

### Phase 9: knowledge, tools and automation
- [x] Short-term memory (run state and board messages) and long-term memory you can view, edit and delete (Settings -> Project memory)
- [x] Knowledge base for your documents: paste a spec in Settings -> Project knowledge; the most relevant parts go to agents as data
- [x] Prompt library with built-in and custom prompts (Team -> Prompt library)
- [x] Semantic-style code search with local hashed embeddings (words + character trigrams, cosine similarity, no model download). Sidebar search box and `GET /api/projects/{id}/semantic-search`. This is a local vector method, not a neural embedding model.
- [x] MCP servers: add a stdio server (command, args, env), list its tools, call a tool (Tools tab, `tools/mcp.py`, `/api/mcp/...`)
- [x] Plugins: local Python plugin files in the DevCrew data folder with `call(tool, args)`; save, list, call and delete from the Tools tab
- [x] Web research tool: fetch a page, extract readable text, title and links, inside the network allow list (`POST /api/tools/web-research`)
- [x] API test tool (HTTP method, headers, body) and SQLite database test tool (read-only queries on `.sqlite`/`.db` files inside the project)
- [x] Scheduled and background runs: `scheduled_tasks` CRUD and a background scheduler loop (mode act/autonomous/plan/workflow, run-now, last status/error, notifications). Management screen: the Automation tab shows schedules, Git triggers and webhooks. Verified in a real browser (created and deleted a schedule).
- [x] Git triggers: watch a local branch and start a run when its head changes (`{sha}` and `{branch}` placeholders); plus a GitHub/GitLab push webhook receiver at `POST /api/git/webhook?project_id=...` (GitHub/GitLab repository clone already works). No pull-request creation or comment bot.
- [x] Notifications (header bell, WS event, list/read endpoints) and outbound webhooks on `run.status` / `approval.request`
- [x] Full headless browser agent: `backend/app/tools/browser.py` uses Playwright with Chromium. Actions: read, click, fill, type, screenshot. The network allow list guards every request. Endpoint `POST /api/tools/browser`, Tools tab, and the tools prompt mentions it. Verified with real Chromium and the live internet.

### Phase 10: monitoring and quality
- [x] Timeline and replay of every run event (Runs tab)
- [x] Dashboard: success rate, failed runs, average run time, task success, tokens and cost by agent and model, recent calls (Usage tab)
- [x] Crash recovery: on startup, runs that were running continue from the saved stage; interrupted coder tasks go back to the queue
- [x] Retries: model retries with backoff, fallback model, per-task retry, debug loop
- [x] Evaluation suites that score models and agents (Usage -> Evaluation suites): cases with expected text or JSON, pass rate, time, tokens, cost; run on `model` ids or `agent:<id>` (in Demo mode use `fake/demo`)
- [x] Self-review by a second agent: after the Reviewer, the new `critic` agent checks the review and the diff (`self_review` step, blocks on `BLOCKING:`)

### Phase 11: users, access and sharing
- [x] Emergency Stop all button (header) and `POST /api/runs/stop-all`
- [x] Backup export and import (settings, memories, custom agents, workflows)
- [x] Command-line tool: `cli/devcrew.py` (projects, open, clone, run, workflow, watch, approve, reject, stop, stop-all, undo, events, usage, login; `--token` / `DEVCREW_TOKEN` for servers with logins)
- [x] Public REST API (OpenAPI docs at `/docs`)
- [x] User accounts and roles: local accounts (admin, member, viewer), PBKDF2 password hashes, session cookie (HttpOnly, SameSite=Lax) and Bearer tokens. Login is required automatically when `DEVCREW_HOST` is not 127.0.0.1/localhost/::1 or when `DEVCREW_AUTH=1`. First-run screen creates the admin. Viewer is read-only.
- [x] Teams (separate project spaces): migration 4 adds `teams`, `users.team_id` and `projects.team_id`; the default team is `default`. Admins see all teams. Members and viewers see only their team's projects. Settings -> Users and access has team create/delete, a team field for new users, and a team selector for each project.
- [x] Login from a phone: start with `DEVCREW_HOST=0.0.0.0`, open the computer address, log in. Verified through the machine network address (health, 401 without login, login, projects). Not yet tested from a separate phone.
- [x] Audit log: every non-GET `/api` request plus login/user events (actor, action, target, status, time; no bodies or secrets). Shown in Settings -> Users and access.
- [x] Secret scanning: regex scan for API keys/tokens/private keys/hard-coded passwords (`tools/secret_scan.py`), endpoint `GET /api/projects/{id}/secret-scan`, Tools tab button, and a warning step in the security stage of each run (findings go into the approval payload and artifact).
- [x] Network allow list: setting `network_allow_list` checked by web research, the browser agent and API test tools (domain also allows subdomains; empty list allows all)
- [x] Webhooks: CRUD plus test call (`/api/webhooks`), fired on run status changes and approval requests (never breaks a run)
- [x] VS Code extension source in `extensions/vscode/` (start run, stop all, open in browser, status bar). Packaged with `vsce`. Command logic tested with a mocked VS Code API against a live server. Not loaded in a real VS Code window here.
- [x] Desktop package (Tauri 2) in `desktop/`. Built on Linux: files in `desktop/release/` (Linux binary, `.deb`, `.rpm`; Windows `.exe` and NSIS installer). The window showed the DevCrew page under Xvfb with software OpenGL, also on a CPU-only setup (no GPU device). `scripts/build-desktop.sh` repeats the Linux no-root build; `.github/workflows/desktop.yml` builds Linux, Windows and macOS installers on GitHub runners. macOS installer not built here.
- [x] Translations: main navigation and header actions in English and Spanish (Settings -> Appearance -> Language). Other screens stay in English.
- [x] Help page (Help tab): quick start, modes, shortcuts, safety, docs.

## Next

1. Test with a real paid provider key (OpenRouter, OpenAI, Anthropic and so on). The LiteLLM path was tested against a local OpenAI-compatible mock server.
2. Push the repo to GitHub and run `.github/workflows/desktop.yml` (a `v*` tag or manual run) to get the macOS `.dmg`; the Windows installer is already in `desktop/release/`. Check the desktop app on a real Windows desktop and on a physical Linux desktop with a GPU. Load the VS Code extension in a real editor.
3. Test phone access from a real phone on the same network.
4. Optional: neural embeddings, PR creation for GitHub/GitLab, translations for more screens.
5. Shared-hosting deploy (Brixly/cPanel): added `passenger_wsgi.py` (a2wsgi wrapper) and a top-level `requirements.txt` (includes a2wsgi). Frontend rebuilt. Verified the ASGI app loads under the wrapper and serves the index.
6. Professional UI pass: redesigned design tokens in `index.css` (palette, shadows, radius, typography, scrollbars, focus rings) and added `components/Icons.tsx` (inline SVG icon set). Applied icons to app tabs, header controls, and sidebar file entries. No feature changes. Build passes.
7. Icon audit: replaced remaining unicode icon (✓ in Settings, → in TaskBoard) with Icons set. No emoji/unicode icons remain. Build passes.
8. Added live Working process panel (`components/WorkingProcess.tsx`): stage stepper with progress bar shown in the workspace sidebar. No run behavior changes. Build passes.
9. Working process panel now lists each run task with its agent and status, highlighting active and failed tasks. Build passes.
10. Cross-platform: rebuilt desktop Linux binary and Debian package with the updated frontend/dist (Working process panel). CLI show_run now color-codes task status (active yellow, failed red, done green). VS Code extension uses the browser UI. Build passes.
11. Advanced chat UI: added Markdown renderer (`components/Markdown.tsx`) with fenced code blocks + copy, inline code, bold/italic, links, lists, headings. ChatPanel now renders messages with markdown, timestamps, and a copy button. Rebuilt desktop Linux and Windows binaries/installers with the new frontend. Build passes.
12. Google (Gmail) login: added OAuth flow (`backend/app/google_oauth.py`, endpoints `/api/auth/google/start` and `/api/auth/google/callback`), env-based config (GOOGLE_CLIENT_ID/SECRET/REDIRECT_URI), user auto-create on first login, and "Sign in with Google" button on AuthScreen. README updated. Build passes.
13. Freebuff-style UI redesign: left sidebar navigation with collapse toggle and project list, slim top bar, new dark-first design tokens, Freebuff-style chat bubbles and composer, styled auth screen. New Freebuff-like features: command palette (Ctrl+K) to jump to tabs/projects and run actions (theme, sign out), sidebar collapse (saved in localStorage), and shortcut list updated. All existing features and tabs are unchanged. Frontend build passes.
14. Mobile sidebar fix: desktop collapse now applies only at 768px and wider (matchMedia), so phones always show full labels and the search button in the drawer. Moved custom CSS classes into `@layer components` so Tailwind responsive utilities (`hidden`, `md:flex`, `md:hidden`) work. Checked in the cloud browser: narrow 500px drawer shows labels/search even with the saved collapsed setting; desktop 1280px collapses to 62px, hides the mobile menu button, expands to 240px, and Ctrl+K opens the command palette. Frontend build passes.
15. Freebuff-like feature set (existing features unchanged): new Artifacts tab (project documents: list, add, delete, Markdown viewer; plus latest run reports viewer), new Preview tab (URL bar + reload + open in new tab, embedded iframe, saved URL), and a Recent runs list in the left sidebar (click to open a past run). Help page updated. Frontend build passes.
16. Chat section: new Chat tab in the left navigation (after Workspace). It shows the full chat view with the message list, composer, run controls, approvals, log panel, and the right-side Working process and agent cards. It uses the same `/api/chat` and run endpoints, so existing behavior is unchanged. New chat icon and `tab.chat` translation (English/Spanish). Checked in the cloud browser: Chat tab opens with a project, shows the composer and Start run. Frontend build passes.
17. Chat section redesigned in Freebuff style (Chat tab only; Workspace chat is unchanged): centered thread, plain assistant answers with avatar and hover copy, rounded user bubbles, hero empty state ("What can I build for you?") with four clickable suggestions, rounded composer with mode pill, Start run button, round send button and keyboard hints. Enter sends, Shift+Enter adds a new line, Ctrl+Enter starts a run. The log panel is hidden in the Chat tab. Checked in the cloud browser: suggestions fill the composer. Frontend build passes.
18. Chat now assigns task messages to the related agents (`backend/app/chat_router.py`, `/api/chat`). A question ("How does login work?") gets a normal chat answer. A task ("Add a health check endpoint with a test") is matched by keywords to the related agents (backend, frontend, database, tester, debugger, docs, reviewer, security, devops, architect, analyst, manager, and custom agents named in the message). The manager joins when two or more agents get a part. Each assigned agent replies with its own short part, joined under agent headings in one chat message, and the message meta stores the assignments. The chat UI shows "Assigned to" chips under the user message. Checked in the cloud browser with demo mode: chips show Manager, Debugger, Security agent, Tester, and each agent has a section. Frontend build passes; 6 new tests in `backend/tests/test_chat_routing.py` pass.
19. Task board now shows chat tasks. New endpoint `GET /api/projects/{project_id}/chat-tasks` reads the assignments saved in the latest conversation and returns them as queued tasks (`source: "chat"`) with the agent, the part title and the user message. `TaskBoard.tsx` loads them together with the run tasks, shows the board even when no run exists yet, and tags each card with `from chat`. Questions add no task. Frontend build passes; new test in `backend/tests/test_chat_routing.py` passes (7 total).
20. Chat tasks now connect to a run. When a run starts with the same request text as a chat task message, `link_chat_tasks` in `backend/app/run_start.py` saves the run id in that message meta (called from `POST /api/runs` and the shared `start_run`). `GET /api/projects/{project_id}/chat-tasks` returns that `run_id`. The Task board hides chat tasks that have a run id, so the run's own tasks show instead of both. A different request does not match. Frontend build passes; new test `test_start_run_matches_chat_tasks` passes (8 total in `test_chat_routing.py`).
21. Runs started from a chat task now use the agents that chat assigned. `link_chat_tasks` saves the assignments on the run as `chat_plan`. In the engine (`backend/app/orchestrator/engine.py`): the plan stage builds the coder tasks from the chat plan (agent and title from chat) instead of asking the Manager for a new plan; stage tasks use the chat title and plan order; stages for agents not in the chat plan are skipped (analyst, architect, tester, reviewer, critic, security, docs); a new `stage_assist` runs the other assigned agents (debugger, devops, custom agents) after the merge step. Runs without a chat plan behave as before. New tests `test_run_tasks_follow_the_chat_plan` and `test_run_from_chat_with_extra_agents` pass; full pytest suite: 58 passed, 1 skipped.

## 22. Rebuilt project zip (Dec 18)
- Rebuilt `devcrew-project.zip` with the latest code: chat router, Task board chat tasks, run from chat plan, Freebuff UI build.
- Zip has 151 files and is 1.0 MB. It includes `frontend/dist` and excludes `.venv`, `node_modules`, caches and the old desktop installers.
- Desktop installers in `desktop/release` were not rebuilt.

## 23. Rebuilt desktop installers (Dec 18)
- Rebuilt the Linux desktop binary, `.deb` and `.rpm` with `scripts/build-desktop.sh --bundles deb,rpm`.
- Rebuilt the Windows binary and NSIS setup `.exe` by cross-compiling with `cargo-xwin` and `makensis`.
- Copied all 5 files to `desktop/release/`. Checked package formats and integrity.
- Did not open the desktop window after this rebuild.
- Rebuilt `devcrew-project.zip` again and included `desktop/release/` this time.

## 24. Direct chat makes its own workspace folder (Dec 23)
- `POST /api/projects/new` no longer needs a parent folder. An empty `parent_dir` uses `<data>/workspaces`, and a missing parent folder is created. The same rule applies to `/api/projects/clone`.
- The Chat tab now works with no project open. The first message makes a folder named from the message (for example `build-a-notes-api-endpoint`) and keeps the chat on screen. "Start run" does the same.
- Parent folder inputs in the sidebar and the welcome screen are optional; a hint says so.
- New `createWorkspace` in `App.tsx`; `ChatPanel.tsx` takes `onCreateWorkspace` and reloads the new conversation.
- Checked in the cloud browser with demo mode: a chat message made `data/workspaces/write-a-readme-for-the`, the reply showed in the thread, and "Start run" made `data/workspaces/build-a-notes-api-endpoint` and started a run that asked for the test command. `tsc --noEmit` and `npm run build` pass; `compileall` passes. The test folders and projects were removed after the check.

## 25. Tests guard the project folder creation (Dec 23)
- Added `test_new_project_with_empty_parent_dir` and `test_new_project_creates_a_missing_parent_folder` in `backend/tests/test_api_and_pipeline.py`.
- The first test sends only `{"name": ...}` and checks the folder is made under `workspaces`. The second test sends a parent folder that does not exist yet and checks it is created.
- Both tests delete their project and folder when done.
- `pytest backend/tests/test_api_and_pipeline.py -k new_project`: 3 passed.

## 26. Workspaces, with projects inside (Dec 23)
- New `GET /api/workspaces` lists the folders under `<data>/workspaces` and counts the projects in each. `POST /api/workspaces` makes a workspace folder by name.
- A project is still made with `POST /api/projects/new`, with the workspace path as `parent_dir`.
- New `frontend/src/components/Workspaces.tsx`: a list of workspaces. Open one to see its projects, or type a name and press "Create project here".
- The list shows in the sidebar and in a "Workspaces" card on the welcome screen, so it works before any project is open.
- New test `test_workspace_then_project_inside_it` passes (4 passed with the folder tests). `tsc --noEmit` and `npm run build` pass. Checked in the cloud browser: made `data/workspaces/demo-workspace`, made `demo-app` inside it, and the sidebar showed the workspace with 1 project. The test project and folder were removed.

## 27. Runs continue without tests; chat sees the project session (Dec 23)
- Test detection now needs a real test file. An empty `tests` folder no longer starts pytest.
- A test command that finds no tests (pytest exit code 5, "no tests ran") no longer fails a task or a run. The run logs a warning and goes on to review.
- When no test command is found at all, the testing stage logs a warning and goes on instead of failing the run. The tester task says "No test command found".
- Chat now gets a session record in its prompt: the earlier chat messages of the project, the last five runs (request, status, stage, error), the tasks of the latest run and its last test result (`_session_context` in `backend/app/routers/providers.py`). Assigned-agent replies get it too.
- The system prompt tells the model to use the record and not to say it cannot see past sessions.
- New tests: `test_test_detection_needs_real_test_files` and `test_session_context_lists_earlier_chat_and_runs` in `backend/tests/test_units.py`. `pytest test_units.py`: 12 passed. Chat, project and workspace tests: 14 passed.

## 28. Advanced agent features: inspection tools, follow-up tasks, lessons (Dec 23)
- New `backend/app/tools/agent_tools.py`: read-only tools for a coding agent (`read`, `search`, `list`). A coder can now ask for one file, a word search or a folder list before it writes code. Each tool runs inside the task worktree, and every path must stay inside the project folder.
- The coder stage has a bounded loop (`_ask_coder` in `engine.py`): up to 3 inspections by default (setting `coder_tool_steps`), then the model must return the files.
- Follow-up tasks: when a coder returns `followup` items in its JSON, the engine adds up to 5 extra coder tasks for the run. Each one depends on the task that asked for it, so the task graph grows only after that work is done. Unknown agents are skipped with a log line.
- Lessons memory: new `backend/app/memory.py`. A failed task, a failed run and a successful debug fix save a short lesson in the project memory (kind `lesson`, newest 30 kept, duplicates skipped). The agents read these lessons as part of the project memory in later prompts.
- New tests in `backend/tests/test_agentic.py`: tool scoping (read, list, search, path escape, missing file), tool-request and follow-up parsing, and the lessons memory (dedupe and cap).
- Full check: `pytest -q` in the whole backend = 66 passed, 1 skipped (the browser test is skipped when Playwright is not set up). `npx tsc --noEmit` and `npm run build` pass. `compileall` passes.
- Not tested with a real model: in demo mode the fake model never asks for a tool, so the live inspection loop and a model-written follow-up task have unit and full-suite coverage only.

## 29. Professional dashboard, platform health and status light (Dec 23)
- New read-only API `backend/app/routers/system.py`:
  - `GET /api/system/info` returns version, uptime, Python and OS, data folder, database size, counts (projects, workspaces, runs, active runs, tasks, agents, users, teams, pending approvals, unread notifications), ready providers, demo mode, login mode and Docker state. It returns no keys and no project content.
  - `GET /api/system/activity?project_id=&limit=` merges recent runs, approvals and notifications into one feed, newest first. The project filter is optional.
- The version number now lives in `config.py` as one value for the API and `/api/health`.
- New **Overview** tab (first in the sidebar, Alt+1): a welcome panel with quick actions, four numbers (projects, runs with success rate, tokens, cost), a recent activity feed, a platform health card, the agent team and an open-project card. It uses the new system API and the existing usage summary.
- The top bar now has a status light: green dot and version when the backend answers, red dot and "offline" when it does not. Press it to open Overview. It checks every 60 seconds.
- The sidebar has a project filter box when a user has more than four projects.
- Small robustness fix found by the new tests: `POST /api/runs/stop-all` returned 500 when an active run belonged to a deleted project. Each run is now stopped in its own try block, and `DELETE /api/projects/{id}` marks the project's active runs stopped and rejects its pending approvals.
- Tests: new `backend/tests/test_system.py` (system info has no secrets; the activity feed shows a project's run and hides another project's run). Full backend suite: **68 passed, 1 skipped**. `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-DdOiZ58u.js`); `compileall` passes.
- Checked in the cloud browser (logged in as admin): the Overview tab shows the welcome panel, the four numbers, the activity feed, platform health (v0.5.0, up 1m, provider ready, 5.0 MB database, no Docker, login required) and the agent team. The status light shows v0.5.0. Fixed a horizontal overflow in the grid (cards now shrink); a second check showed no overflow.
- Not checked: a wide screen (1280px and more) with the two-column layout in the browser; and a real model run. This data comes from demo-mode runs.

## 30. Per-project statistics card (Dec 23)
- New API `GET /api/system/project-stats?project_id=` in `backend/app/routers/system.py`. It returns files, tasks (total, done, failed, open), the last run and the last test result for one project. A missing project gives 404.
- File count stops at 20,000 files and does not walk into heavy folders such as `.git`, `node_modules`, `.venv`, `dist` and `__pycache__`.
- The last test result shows passed or failed and a 400-character tail of the output.
- The Overview page has a small **Project stats** card above Platform health when a project is open: files, tasks done, last run and last test, with the request and command as a hint.
- Tests: new `test_project_stats_counts_files_tasks_and_last_run` in `backend/tests/test_system.py` (file count skips `node_modules`, last run is the new run, unknown project gives 404). The three system tests pass. `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-Dug3IXiH.js`).
- Checked in the cloud browser (logged in as admin, project "Hi"): the card shows Files 1, Tasks 16/19 done, Last run failed 1h ago with the request, Last test failed 1h ago with the pytest command. No horizontal overflow.
- Not checked: the card with a project that has no runs and no tests in the browser; and a wide screen.

## 31. SaaS conversion: tenants, plans, sign-up and admin control (Dec 23)
- **Multi-user is now a real SaaS shape.** Each account belongs to one team, and a team is a tenant. Sign-up creates a personal team. Team data (projects, runs, tasks, usage) is separated by the existing team rules.
- **New `backend/app/plans.py`:** plans Free, Pro, Team and Unlimited, each with projects, members, runs per month, tokens per month and automation flags. Helpers: `plan_name`, `limits`, `usage`, `summary`, `public_plans` and the checks `check_project_quota`, `check_member_quota`, `check_run_quota`, `check_automation`. A limit gives 403 with a clear message.
- **Limits enforced:** new project (`projects.py`), new account (`POST /api/users`), new run and autonomous mode (`runs.py`), new schedule or Git trigger (`automation.py`).
- **Database migration 005:** `teams.plan` (default `free`) and `users.disabled`. The default team is seeded with the `unlimited` plan, so an existing self-hosted install keeps its old behavior. A team created by an admin also starts `unlimited`; a sign-up team starts `free`.
- **New endpoints:** `POST /api/auth/signup` (public when sign-ups are open, creates a personal team, throttled per address), `GET /api/auth/status` now has `signup_enabled`, `GET /api/team/plan`, `GET /api/plans`, `PUT /api/teams/{id}` (admin, set plan), `GET /api/admin/platform` (admin: totals for the whole platform, every team with plan and usage, recent accounts). `PUT /api/users/{id}` now accepts `disabled`; a disabled account cannot log in and its sessions are deleted. `/api/teams` includes plan and usage.
- **New setting:** `allow_signup` (default on). An admin turns public sign-ups on or off in Settings.
- **Frontend:** the login screen has Log in and Create account tabs when sign-ups are open, and shows the Free plan note. Settings has a new **SaaS plans and platform** card (totals, sign-up switch, the four plans) and the team table has a plan selector and this month's run count. The users table has Turn off / Turn on for each account. Overview has a **Plan and usage** card (members, projects, runs and tokens against the plan limits).
- **Docs:** new `docs/SAAS.md` (plans, admin controls, endpoints, HTTPS deploy, scaling notes, backup) and a README section.
- **Version:** 0.6.0.
- **Tests:** new `backend/tests/test_saas.py` (sign-up makes a tenant on Free; duplicate name 409; sign-up closes with the setting; Free plan blocks the third project and automation; Pro lifts both; unknown plan 400; member quota; disabled account cannot log in; platform console shape). `test_migrations_are_idempotent` now expects schema version 5. Full backend suite: **74 passed, 1 skipped**. `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-upE28T1Y.js`). `compileall` passes.
- **Browser check (logged in as admin, 1280px):** Overview shows the Plan and usage card (Unlimited, members 1, projects 1, 3 runs this month, 89,687 tokens). Settings shows the SaaS card (1 of 1 users, 1 team, 4 runs this month, 90,771 tokens, sign-ups open, four plan cards). The login screen shows Create account and the Free plan note. Logged back in as admin after the check.
- **Not included:** payments. There is no checkout or subscription charge. An admin assigns the plan by hand; `docs/SAAS.md` says where a payment webhook would go. The app still uses SQLite and one process, so it is ready for one server, not for a multi-server cluster.

## 32. Guidelines and guides (Dec 23)

- **New root pages:** `CONTRIBUTING.md` (setup, checks, code rules, commit style, pull request steps), `CODE_OF_CONDUCT.md` (how we act, what is not accepted, what happens after a report) and `SECURITY.md` (supported versions, private report link, in-scope list, server checklist).
- **New guides:** `docs/USER_GUIDE.md` (install, model, project, tabs, first task, modes, team, steering, tools, automation, usage, CLI, troubleshooting), `docs/ADMIN_GUIDE.md` (first start, environment variables, roles, teams and plans, HTTPS and proxy examples, Google login, backup and restore, upgrade, health, sizing, checklist), `docs/DEVELOPER_GUIDE.md` (dev run, fake model, tests, code map, recipes for routes, settings, migrations, agents, tools, plans, events, desktop, version, debug) and `docs/README.md` as the index.
- **README:** new Documentation table with links to every guide.
- **Checked:** every relative link in the new and changed markdown points to a file that exists; `git status` is clean after the commit. No code changed, so no test ran.
- **Not checked:** the pages were not opened on github.com in a browser.

## 33. Local installation guide (Dec 23)

- **New page:** `docs/INSTALL.md`. It gives the app requirements (systems, RAM, disk, ports, tools and versions), steps for Windows, macOS and Linux, what the install script does, the first start, the optional Docker, browser, desktop and VS Code parts, update and removal steps, and a problem table.
- **Links:** `docs/README.md`, the README Documentation table and `docs/USER_GUIDE.md` now point to it.
- **Checked:** the version numbers in the guide match this machine (Python 3.12.3, Node 24.22.1, npm 11.19.1, Git 2.43.0); every relative link in the new and changed pages points to a file that exists. No code changed, so no test ran.
- **Not checked:** the install steps were not run on Windows or macOS. The guide is written from the two install scripts in `scripts/`.

## 34. Advanced SaaS features and the desktop app (Dec 23)

- **Trial:** a new sign-up team starts a 14-day trial of the Pro plan (migration 006 adds `teams.trial_ends_at`). When the trial ends, the team falls back to Free. A plan an admin sets by hand ends the trial. The Overview page shows the days left.
- **Invites:** single-use invite links for a team, valid 7 days, role `member` or `viewer`. The member limit is checked when the invite is made and again when the person joins. Public route `POST /api/auth/join`. The login screen has an Invite code tab and reads `?invite=` from the link.
- **API keys:** per-account keys (`dc_...`) for scripts and the CLI. The database keeps a SHA-256 hash and a 12-character prefix only. The key works as `Authorization: Bearer`, records `last_used_at`, and stops when deleted.
- **Sessions:** `GET /api/auth/sessions` lists open sessions with browser, address and start time; a user can sign out one device or all other devices. Login stores the user agent and IP.
- **Warnings and export:** `plans.warnings` gives a warning at 80% of monthly runs or tokens (shown on Overview). `GET /api/team/export` returns team, plan, usage, members, projects and totals, with no passwords and no keys. Admins may pass `team_id`.
- **Frontend:** new `TeamAccess.tsx` card in Settings (API keys, open sessions, invites); Settings, Overview, AuthScreen and `types.ts` updated.
- **Files:** `plans.py`, `security.py`, `routers/auth.py`, `schemas.py`, `db.py`, `main.py`, `tests/test_saas_extra.py` (new, 7 tests), `test_saas.py`, `test_units.py`; `docs/SAAS.md`, `docs/USER_GUIDE.md`, `docs/ADMIN_GUIDE.md`, `README.md`, `desktop/README.md`.
- **Version:** 0.7.0 in `config.py`, the MCP client, `Cargo.toml`, `tauri.conf.json` and `Cargo.lock`.
- **Checks:** backend suite **81 passed, 1 skipped**. One full run failed `test_team.py::test_coder_task_runs_existing_tests_in_worktree` once under load; it passed alone and in the next full run (the run engine was not changed). `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-Bh5uON0H.js`). `compileall` passes.
- **Live check on port 3000 (v0.7.0, admin login):** key made, used as Bearer (200 as admin), listed with last-used, deleted, then 401. 15 sessions listed, one marked current. Invite made, join 200 into the default team, second use 400, export has no `password_hash`. The test user and invite were removed.
- **UI viewed:** the Team access card in the browser at a narrow width shows API keys and open sessions (screenshot `out-saas-team-access.png`). The invite part is below the first screen and was not viewed.
- **Desktop:** the shell runs the same backend and the same `frontend/dist`, so these features are in it; the versions are bumped to 0.7.0. The installers were **not** rebuilt: this VM has no Rust/cargo, so `desktop/release/` still holds 0.5.0 binaries.
- **Not checked:** the desktop installer, a sign-up trial in the desktop window, and payments (still not included).

## 35. Browser check of invites, and one fix (Dec 23)

- **Checked in the browser** (Settings → Team access, version 0.7.0): made an invite for "My team" as admin. The link appeared with a **Copy** button; Copy wrote the link and showed "Link copied.". The list showed the invite as open, role member, end date. Logged out and opened the link: the login screen opened on the **Invite code** tab with the code filled. Joined as `invite-check` (member, default team). A second use of the same link showed "This invite is not valid, has been used, or has expired" and kept the form. The invited member's Settings showed the Team access card, only "My team" in the team list and no admin card. The invite then showed as used, with **Remove**.
- **Fix:** after a join, `AuthScreen` removes `?invite=` from the address bar and the history with `history.replaceState`, so the one-time code does not stay in the URL. Tested with a second account: after the join, `location.search` was empty.
- **Cleanup:** the test accounts and invites were removed. The default team has only `admin` and no invites.
- **Checks:** `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-C-EQw9T7.js`). `pytest tests/test_saas.py tests/test_saas_extra.py` → 12 passed. No backend code changed.

## 36. Desktop installers for 0.7.0 (Dec 23)

- **Build:** this VM has no Rust and no root, so the installers were made by the GitHub workflow `.github/workflows/desktop.yml` (started by hand on `main`, commit `78fab5ba`). Linux (`ubuntu-24.04`) and Windows (`windows-latest`) jobs passed.
- **Release step:** the workflow now has a `Publish release` job. It collects the artifacts and puts the `.deb`, `.rpm`, `.exe` and `.dmg` files in the GitHub release for the tag, or in `v0.7.0` on a manual run. It runs with `if: always()` so one failed platform does not hide the others.
- **Files:** release `v0.7.0` holds `DevCrew_0.7.0_amd64.deb` (3.1 MB), `DevCrew-0.7.0-1.x86_64.rpm` (3.1 MB) and `DevCrew_0.7.0_x64-setup.exe` (2.0 MB). They were downloaded into `desktop/release/`, and the Linux binary `devcrew-desktop` (11 MB) was taken from the `.deb`. The 0.5.0 files were removed.
- **Checked:** `file` reports a Debian package, an RPM and a Nullsoft self-extracting PE installer; `dpkg-deb -f` shows version `0.7.0`, architecture `amd64`. `desktop/README.md` lists the new files and the install command uses 0.7.0.
- **macOS:** the `macos-14` job was cancelled by GitHub twice before any step ran, so no `.dmg` exists. The workflow tries again on the next run.
- **Not checked:** the installers were not installed or opened on Linux or Windows, and no `.dmg` was made.

## 37. Full recheck, and two run fixes (Dec 23)

- **Environment:** a workspace restore had removed `.venv` and `frontend/node_modules`; I installed both again. The old server process (pid 1536) had kept the port, so a code change did not reach the app until I stopped it and started a new server.
- **Checks:** backend suite **82 passed, 1 skipped** (one new test). `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-C-EQw9T7.js`).
- **Live API:** 33 GET routes returned 200 (auth, teams, plan, users, audit, sessions, keys, export, admin platform, workspaces, projects, settings, system, usage, runs, approvals, agents, memories, prompts, documents, workflows, templates, providers, schedules, triggers, webhooks, notifications, MCP, plugins, evals). Round trips for prompts, agents (create, edit, clone, delete), documents, memories, keys, notifications and backup export passed. Chat and compare answered with the fake model.
- **Browser:** the login page, the sidebar and all 14 views switch without console errors and without failed API calls. On a narrow screen (392 px) the "Open navigation" button opens the drawer and a click on a view closes it.
- **Fix 1, run base branch:** a failed run left the project on its own `devcrew/run-...` branch, so every later run used the run before it as base. New `git.base_branch()` goes back to `main`/`master` (or the first normal branch) before a run starts. Live check: a new run now records `base_branch: main`; before the fix it recorded the previous run branch.
- **Fix 2, failed run cleanup:** a failed run now removes its worktrees, stops a half-done merge and puts the project folder back on its base branch. The run branch stays for Undo. Live check on a project with a failing test: the run ended `failed`, the folder was on `main`, and no worktree was left.
- **Data:** I removed the stale worktrees and task branches of the old failed runs from the demo project `Hi` and deleted the test project used for the failure check. The project `Hi` is on `main`; four old run branches stay for Undo.
- **Not checked:** a real paid model key (the provider key here is rate-limited by OpenRouter, seen in an earlier run's error), Docker sandbox commands, Google login, and the desktop window.

## 38. Better platform: live view, SaaS dashboard, more chat, agents and automation (Dec 23)

- **Live tab:** `backend/app/routers/live.py` (new). `GET /api/live/{id}/files` lists files with size and change time; `GET /api/live/{id}/file?path=` returns a file; `POST/DELETE /api/live/{id}/server` start and stop the project's development server; `/api/live/{id}/proxy/...` forwards requests to it so the page can show it in a frame. Command: `dev_command` in Settings (new setting, `{port}` replaced), else `npm run dev`, `manage.py runserver` or `python3 -m http.server`. New `LiveView.tsx` page with auto refresh, pause, changed-file list, file viewer and server frame.
- **SaaS dashboard:** `SaaSAdmin.tsx` and `GET /api/admin/overview` (totals, weekly growth, plan counts, failed runs, audit). New `POST /api/admin/users/{id}/password` returns a temporary password once. The page changes plans, roles, teams, on/off state, deletes and adds users, and opens or closes sign-up. Shown only to admins; members get 403 from `/api/admin/*` and `/api/users`.
- **Chat:** model picker (default, demo, provider models from `/api/providers`), Regenerate, Export to Markdown, Clear (`DELETE /api/projects/{id}/messages`).
- **Agents:** `agents.enabled` (migration 007), on/off switch in the Agent builder and `POST /api/agents/{id}/test` with a **Try this agent** box.
- **Automation:** Duplicate (copy starts paused), Pause all / Resume all and an on-count.
- **Hide/show:** `Card` in `ui.tsx` now has a Hide/Show button on every titled card and remembers the state per browser (`devcrew.section.<title>`).
- **Logout:** named **Log out** item at the bottom of the sidebar, plus the top-bar icon.
- **Checks:** backend **88 passed, 1 skipped** (new `tests/test_platform_extra.py`, 6 tests); `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-Dp2_pMav.js`).
- **Browser check (admin, real server on port 3000):** Live tab listed files, opened a file, started the server on port 4100, showed it in the frame (directory listing through the proxy), then stopped it. SaaS dashboard showed totals, plans, teams, accounts, failed runs and audit; made `qa-user`, reset the password (temporary password shown once), switched it off, deleted it; changed the plan pro and back to unlimited; closed and opened sign-up (auth status flipped and back). Chat: model list had 3 entries, Export downloaded `devcrew-chat-2026-12-23.md`, Regenerate put the last question in the box. Team: agent off/on worked; **Try this agent** showed the provider error for the current free model (the key here gets a 404 from OpenRouter for that id). Automation: created a schedule, duplicated it, paused all (0 of 2 running), deleted both. Settings: saved `dev_command` and cleared it; Hide/Show survived a reload. Log out returned to the login screen; log in worked.
- **Permissions:** a member got 403 on `/api/admin/overview`, `/api/admin/platform` and `/api/users`.
- **Not checked:** the live server on a project that needs Node or Python packages that are not installed here; agent try-out with a working paid model; the desktop window.

## 39. Security review of the live server and the admin routes (Dec 25)

Found and fixed:

- **Settings were open to every member.** `PUT /api/settings` had no role check, so a member could set `dev_command` or `test_command` (both run in a shell as the server user) and so run any command on the host. They could also change limits, the allow list, sign-up and the approval gate. Now only `theme` and `language` are open to all signed-in users; every other key needs an admin (403).
- **The live proxy skipped the team check.** `/api/live/{id}/proxy/...` did not call `access.ensure_project_access`, so a user of another team could reach a running server if they knew the project id. The proxy now checks the project first (403 for another team).
- **The proxy passed the session to project code.** It forwarded `Cookie`, `Authorization` and `X-Api-Key` to the dev server, so project code could steal a DevCrew session or an owner key. Those headers are dropped now, as are `Set-Cookie`, `Content-Security-Policy` and `X-Frame-Options` on the way back. Redirects are not followed; a local redirect is rewritten, a remote one dropped.
- **Live server got owner secrets in its environment.** `DEVCREW_*` and any variable with KEY, SECRET, TOKEN, PASSWORD, PASSWD or CREDENTIAL in its name are removed before the server starts.
- **No limit on live servers.** A user could fill the port range. Now at most 4 run at once, and a server shutdown stops them all.
- **The live log went outside the data folder.** It used `<repo>/data` and ignored `DEVCREW_HOME`. It now uses `config.data_dir()/live`.
- **The command was shown to every user.** `GET /api/live/{id}/files` returned the owner's command. It is now empty for non-admins, and the Live page shows "Command hidden".
- Checked and found correct: path containment on `/api/live/{id}/file` (`safe_path`, symlinks resolved), the server stop (own process group), the admin guard on all `/api/admin/*` routes, the password reset (temporary password, sessions ended, audited, no password in the audit row), and the viewer block on start/stop/proxy.
- **New tests:** member cannot set `dev_command`, `test_command`, `allow_signup` or the allow list but can set `theme`; member gets 403 on `/api/admin/overview` and `/api/users`; three escape paths give 400; the proxy drops the session headers and `Set-Cookie` (checked with a real echo server in the test); the proxy refuses to leave the root.
- **Checks:** backend **89 passed, 1 skipped**; `npm run build` passes. Against the running server: member PUT of `dev_command`, `test_command`, `allow_signup` and the allow list gives 403, `theme` gives 200; a member of another team gets 403 on live files, file, start and proxy; `../` and encoded `../` give 400; admin overview 200.
- **Not checked:** the "Command hidden" text in a browser as a member. The backend now sends an empty command; I did not log in as a member and look at the page.

## 40. Settings page for members (Dec 25)

- A member saw every owner field on the Settings page. Pressing Save then gave 403 for keys the backend now protects. The page hid nothing.
- `Settings.tsx` now builds `isAdmin` from `/api/auth/status`. A non-admin sees an info note and only the parts that are theirs: Project memory, Project knowledge, Appearance (theme, language, backup export) and the read-only account line. The owner cards are not rendered: Model provider, Advanced coding (limits, commands, live server command), Models per agent, Automatic model routing, Network allow list, Team name and backup import.
- Members keep theme and language, which the backend already allows.
- **Browser check as a member** (`ui-member`, real server): all seven owner cards were absent, the "belong to the admin" note was shown, memory, knowledge and appearance were still there. The language select saved (`Language saved`, `/api/settings` showed `es`, the page switched to Spanish), the Light theme button saved (`theme: light`) and applied, then both were put back. Screenshot `out-member-settings.png`. As an admin the owner cards are all present and the note is gone.
- **Not checked:** a viewer. The viewer role is blocked from every change by the server, and the page hides the owner cards for a viewer too.

## 41. New features: restart the live server, archive projects, export CSV (Dec 25)

- **Live server restart and new tab:** `POST /api/live/{id}/server/restart` stops the server and starts it again with the same command. The Live page now has **Restart** and **New tab** buttons next to Stop and Reload page.
- **Project archive:** migration 008 adds `projects.archived`. `PUT /api/projects/{id}` takes `{"archived": true|false}`; a team member may archive and restore, while moving or renaming still needs an admin. `GET /api/projects` lists active projects, `?archived=1` lists the archived ones, and opening the folder again restores the project. The Overview page has a **Projects** card with Archive, an archived list and Restore.
- **CSV export for admins:** `/api/admin/export/accounts.csv` and `/api/admin/export/runs.csv` (last 5000 runs). No password hashes and no keys; each call writes an audit row. Two download links sit in the SaaS dashboard.
- **Checks:** backend **92 passed, 1 skipped** (new tests: archive and restore, rename, live restart with a page read, both CSV files). `npm run build` passes (`dist/assets/index-BuBuSabF.js`).
- **Browser check (admin, real server):** Overview showed the Projects card, Archive moved Hi to the archived list, Restore brought it back with the sidebar entry and the API active list; Live started on port 4100, **Restart** answered "started again on port", the frame loaded through the proxy and **New tab** was present, then Stop worked; SaaS admin downloaded `devcrew-accounts.csv`; a chat message with the demo model got an answer. All 13 tabs rendered with no console error.
- **Not checked:** archive as a member (the API rule is covered by the role check but I only used an admin in the browser), and the CSV files in a spreadsheet program.

## 42. Private account space, storage rules, devices, live preview, advanced schedules (Dec 25)

- **Own model keys for every account:** new `backend/app/userdata.py` and router `backend/app/routers/me.py`. `PUT /api/me/providers/{name}/key` saves a key in the account's private folder (`<data>/users/<id>/providers.json`, mode 0600); `GET /api/me/providers` lists masked keys only; `POST /api/me/providers/{name}/test` and `GET .../models` use that key. `PUT /api/me/preferences` stores the account's provider and model. `llm.complete` uses the account key first, then the owner key; chat uses the account provider choice. The owner provider list is unchanged.
- **Private folder per account:** `userdata.user_dir` makes `<data>/users/<id>` with mode 0700. Storage of the team is counted from its project folders plus these account folders.
- **Storage follows the plan:** `storage_mb` added to the plans (Free 200 MB, Pro 2 GB, Team 10 GB, Unlimited none). `userdata.check_storage_quota` runs with the project quota in `projects.py`, so a new project is blocked when the team is over its limit. `GET /api/me/storage` returns the total, the project and account parts, the limit and the percent; `POST /api/me/storage/cleanup` removes the account's temp folders.
- **Devices (phone or computer) for an agent:** migration 009 adds `devices` and `device_commands`. A user adds a device (`POST /api/me/devices`) and gets a token once. Permission is off at first: a command gives 403 until the user turns it on (`PUT /api/me/devices/{id}`). A device reads its commands at the public `POST /api/devices/poll` with `Authorization: Bearer dv_...` and reports at `POST /api/devices/result`. The app has no phone app; any HTTP client can be the device.
- **Live preview and server choices:** `GET /api/live/{id}/static/{path}` serves the project's HTML page (index.html, then public/, dist/, build/) so the page can be browsed without a dev server. The Live page has a **Browse preview** button. `PUT /api/live/{id}/settings` saves a per-project command and port (migration 009 adds `projects.dev_command` and `live_port`); start and restart use them. Restart now waits for the old process to release the port before it starts again; a start also waits until the server accepts a connection.
- **Advanced schedules:** `scheduled_tasks` gains `at_time`, `max_retries`, `retry_count`, `last_run_id` and `then_request`. A daily UTC time wins over the interval. The scheduler (`settle`) retries a failed scheduled run up to the limit and starts the follow-up request after a run with status done. The Automation page has the three new fields and shows the daily time, the retry count and the follow-up.
- **Frontend:** new `components/MyAccount.tsx` with the three cards (My model keys, My storage, My devices), shown to every account in Settings. `LiveView.tsx` has the project command and port fields and the static preview frame. `Automation.tsx` has the new fields.
- **Checks:** backend **98 passed, 1 skipped** (new `tests/test_user_space.py`, 6 tests: key stays private and masked, owner list unchanged; preferences; storage report and plan storage; device permission gate, token poll and result, bad action 400, wrong token 401; static preview and live settings; daily time, retries and follow-up). `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-D_5Qj8o3.js`).
- **Browser check (admin, real server, 1400 px):** Settings showed the three cards; a test key was saved ("Your own key is saved for OpenRouter", OpenRouter marked with a tick, provider list marked has_key) and the owner list stayed without a key; a phone device was added, the token showed once, "Allow agents" turned permission on, "Send test" queued the command; cleanup data was removed after the check. Live of a test project with index.html showed "Browse preview" and the static frame content ("Live check"), saved command and port 4300, started the server on 4300 and **Restart** answered "started again on port 4300" with the proxy frame content. Automation created a daily 09:30 schedule and showed "daily at 09:30 UTC · next 2026-12-25T09:30:00Z"; it was deleted after the check. No console errors.
- **Not checked:** a real phone or computer client for the device queue (only the API poll was run in a test); the storage limit actually blocking a project (the limit is 200 MB or more, so the check would need a large folder); an agent that calls the device command on its own (the endpoint is the one an agent or script calls; the demo model does not).

## 43. A run uses an allowed device and shows the result (Dec 25)

- **The run knows its account:** migration 010 adds `runs.user_id` and `device_commands.run_id`. Both `POST /api/runs` and `run_start.start_run` save the account that started the run. Schedules and Git triggers start runs without an account, so they skip the device step.
- **New stage `device`:** `stage_start` now goes to `device`, then to `requirements`. `RunEngine.stage_device` looks for devices of the run account with permission on (`devices.allowed_devices`). With none, it returns at once and creates nothing.
- **The agent picks the action:** a real model gets the device list, the allowed actions and the request, and answers JSON `{device_id, action, args, reason}`. A device or action outside the allowed set is refused and a safe `show_message` with the request text is used. In demo mode the safe message is used without a model call.
- **The command and its result:** `devices.queue_command(..., run_id=...)` queues the action. The run waits up to `device_wait_seconds` (new owner setting, default 10, 0 to 60) for the device to report. `devices.wait_for_result` polls the command row.
- **What the run shows:** a task `Use <device> (<kind>)` with the device, action, arguments, reason and the answer (or "not answered yet"); a `device` artifact; the run state key `device`; an event `device.result`; and a notification. `GET /api/runs/{id}` now returns `devices` (command joined with the device name and kind). The Working process panel has a **Device** stage and a **Device actions** block with the action, status and result.
- **Frontend:** `WorkingProcess.tsx` (Device stage and result block), `Settings.tsx` (Device wait field), `types.ts` (`DeviceAction`).
- **Checks:** backend **101 passed, 1 skipped** (new `tests/test_device_run.py`, 3 tests: a stage with an allowed device queues one command and makes a done task and event; the run picks up an answer that arrives during the wait; a device with permission off makes no command and no task). `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-Mvg0BVpb.js`).
- **Live check (admin, real server, demo mode):** added the phone "Browser phone" and turned permission on. Started a run on project Hi with "Check the home page on my phone". The run queued `show_message`; the device polled with its token, the run got "Home page opened on the phone". `GET /api/runs/{id}` showed the command with status done, the result and the device name, and the task "Use Browser phone (phone)" with the result text. The Workspace page showed **Device actions**: Browser phone · phone · show_message · done · "Home page opened on the phone", and the done task. Then the run was stopped and the device removed.
- **Not checked:** a real model choosing a non-message action (no working paid key here; the demo run uses the safe message); a real phone or computer client; a schedule-started run (it has no account, so the device step is skipped by design).

## 44. App integrations for every account (Dec 25)

- **New `backend/app/integrations.py`:** a catalog of popular apps every account can connect: Slack, Discord, Telegram, GitHub, Notion and a plain webhook. Each entry lists its fields, a help line and a docs link.
- **Private per-account settings:** the values stay in `<data>/users/<id>/integrations.json` (mode 0600). `GET /api/integrations` masks every secret field and never sends a saved key back whole. A connected app needs all its required fields. An empty secret field keeps the saved value.
- **Routes (all roles except viewer writes):** `GET /api/integrations`, `PUT/DELETE /api/integrations/{app}`, `POST /api/integrations/{app}/test`, `POST /api/integrations/{app}/message`, `POST /api/integrations/github/issue`, `POST /api/integrations/notion/note`. Unknown app 404; a missing connection or a missing field 400 with a clear message.
- **Real actions:** Slack and Discord use the incoming webhook, Telegram uses `sendMessage`, a webhook gets `{text, event, sent_at}`, GitHub creates an issue in the saved repo and tests with `GET /user`, Notion adds a paragraph to the saved page and tests with `GET /v1/users/me`. Every URL passes the network allow list.
- **Run messages:** when a run of the account ends `done`, `failed` or is stopped while active, `integrations.notify_run` sends one message to each connected chat app with run messages on (the default). The engine calls it from `stage_finish`, the failure handler and `_cleanup_stopped`; a stop of an already failed or done run sends nothing. A failure never breaks a run.
- **Frontend:** new `components/Integrations.tsx` card in Settings, shown to every account: fields, Connect/Save, Test, Remove, docs link, a Run messages switch, a message box for chat apps, an issue form for GitHub and a note box for Notion.
- **Checks:** backend **107 passed, 1 skipped** (new `tests/test_integrations.py`, 6 tests: catalog; private and masked settings; a real message to a local receiver and its test; clear errors for an unknown app, a missing connection and a missing field; a dead webhook reports the failure; `notify_run` sends only to connected chat apps with run messages on). `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-CGGHPRN4.js`).
- **Live check (admin, real server, 1400 px):** Settings showed **App integrations** with all six apps and "0 connected". I connected a local webhook by hand, pressed **Test**, and the receiver logged `{"text": "DevCrew test message. Your integration works.", "event": "integration.message"}`. A real demo run on a fresh git project paused for merge approval; after approval it finished and the receiver logged "DevCrew run finished and merged: int-demo ...". A stopped run sent "DevCrew run was stopped"; after the fix a second stop did not send a second message. The webhook was removed and the test project deleted after the check.
- **Not checked:** a real Slack, Discord, Telegram, GitHub or Notion account (no real webhook URL or token here; the calls follow each API, and the local webhook was the only real receiver).

## 45. Tester pass, faster app messages, merge fix (Dec 25)

- **Run messages no longer hold a run.** `integrations.notify_run_async` calls every connected chat app at the same time with `asyncio.gather`. Each call stops after `MESSAGE_TIMEOUT` (4 s) and the group after `GATHER_TIMEOUT` (5 s). The engine now starts the sends as a background task, so the run finish, failure or stop never waits for an app. Measured: with a receiver that sleeps 10 s connected, `POST /api/runs/{id}/stop` answered in **374 ms**, and the message still arrived.
- **False merge conflict fixed.** A task branch with no new content made Git answer "Already up to date", and the later `git commit` failed with "nothing to commit". `begin_merge` treated that as a failed merge and the engine reported "Merge conflict in: unknown files". Now `git._nothing_to_commit` turns that case into a clean, empty merge (also in `finish_merge`).
- **Clear merge errors.** A merge that fails without conflicts now reports the first Git line (`merge_reason`) instead of "unknown files": "Merge stopped: <reason>". The task result and the run error both use it.
- **Checks:** backend **109 passed, 1 skipped** (new `test_merge_of_a_branch_with_no_changes_is_not_a_conflict`: empty branch merges clean, missing branch gives a reason, repo stays clean; new `test_a_slow_app_does_not_hold_up_the_run`: two apps called together, a stuck one gives up, the fast one gets its message, whole call under 7 s). `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-CGGHPRN4.js`).
- **Tester pass over every section (admin, 1400 px, real server):** Overview, Workspace, Live, Chat, Task board, Team, Runs, Compare, Usage, Tools, Automation, Settings, Preview, Artifacts, SaaS admin, Help. Every tab drew its content, the console had no errors and no request failed. Settings showed App integrations (Slack, Discord, Telegram, GitHub, Notion, Webhook), Security and Plan.
- **Integration error path:** a connected webhook pointing at a closed port gives "Connection refused" from Test and from Send in about 0.1 s, and never a hang.
- **API speed (local, 3 runs):** `/api/projects`, `/api/providers`, `/api/approvals`, `/api/auth/status`, `/api/live/{id}/files` answer in **43–64 ms**. `/api/runs` sends 41 KB in about 55 ms; it has no page limit, so a very large run history will grow that reply.
- **End-to-end after the fix:** a demo run on a fresh Git project paused for approval, then finished `done`, merged, and the Git log showed its merge commit.
- **Not checked:** real Slack, Discord, Telegram, GitHub or Notion accounts, and the Live start and Chat send flows (no provider key here).

## 46. A failed app message is visible in the run log (Dec 25)

- The background run-message task in `engine._notify_apps` no longer drops errors. When an app answers `ok: false` (a refused connection, a bad status or the 4 s timeout), the run log gets one short warning line: `App message failed for <app>: <detail>`. A failure of the whole group logs `App messages skipped: <reason>`. The run still finishes normally.
- **Checks:** backend `tests/test_integrations.py` and `tests/test_api_and_pipeline.py` pass (20 tests). Live check: with a webhook on a closed port, a demo run finished `done` and its event log held exactly one warning: `App message failed for webhook: <urlopen error [Errno 111] Connection refused>`. The webhook was removed and the test project deleted after the check.

## 47. A test for the failed app-message warning (Dec 25)

- New test `test_a_failed_app_message_logs_one_warning` in `backend/tests/test_integrations.py`. It makes a finished run for a user with a webhook on a closed port, calls `RunEngine._notify_apps("done")`, waits for the background send, and reads the run events. It asserts exactly one line `App message failed for webhook: …` and no `App messages skipped` line.
- It needs no live server and runs in about 2 s. I removed the warning code for a moment to prove the test catches it: the test failed, then passed again after I restored the code.
- Full backend suite: **110 passed, 1 skipped**.

## 48. Clear provider errors, a real key check, and a README update (Dec 25)

- **Bug seen:** a run showed a raw `litellm.NotFoundError ... {"status":404,...,"detail":"Function ...: Not found for account"}` line. The user could not tell what to fix, and the text was long.
- **Fix in `backend/app/providers/llm.py`:** new `friendly_error(exc, model)` reads the HTTP status from the error and returns one short line plus a retry flag. 401/403: "The provider refused the API key". 404: "The provider does not know this model or function (404)" and names the model. 400 with a bad model id: "The provider does not accept this model name". 402/quota: no credit. 429: rate limit (retry). 5xx/network: temporary problem (retry). Every message keeps a short `details:` tail, cut to 180 characters, and no longer dumps the whole provider body.
- **Second bug:** OpenRouter lists models without a key, so **Test** said "Connected" even with a wrong key, and the failure only appeared later in a run. `registry` now has `check_endpoint: /key` for OpenRouter, and `list_models` calls `_check_key` first. A bad key now fails Test and Load models at once with the clear line.
- **`main.py`:** the WebSocket now unsubscribes its event queue in `finally`, so a clean close cannot leak the queue. Before, cleanup ran only on an exception.
- **README:** new bullets for app integrations and per-account model keys, and a **Troubleshooting** section that explains each provider error and what to do.
- **Checks:** backend **112 passed, 1 skipped**. New unit tests: the 404/401/429/400 mapping and the OpenRouter key check with a fake HTTP transport. Live check with the real OpenRouter API: a model id that does not exist now gives `The provider does not accept this model name (openrouter/no-such-model-xyz). Press Load models in Settings, then pick a model from the list.` and `retryable: False`.
- **Not checked:** a real paid key end to end, so the 404 "Function ... not found for account" line was tested through the status mapping, not from a live 404 response.

## 49. One data folder for the browser and the desktop app, version 0.8.0 (Dec 25)

- **The gap:** the browser app and the desktop installer app each used `~/.devcrew` by default, and a fresh install had no single place that both apps agreed on. Two apps on one machine could also start with different `HOME` values and see different data.
- **`config.default_home()`** now returns one folder and the reason for it:
  - `DEVCREW_HOME` when it is set (always wins, for both apps).
  - `~/.devcrew` when that folder already holds `devcrew.sqlite3`, so an older install keeps its data.
  - Windows `%APPDATA%\DevCrew`, macOS `~/Library/Application Support/DevCrew`, Linux `$XDG_DATA_HOME/devcrew` or `~/.local/share/devcrew`.
  `data_dir()` and a new `home_source()` use it. The desktop shell and the browser app start the same server, so they now read the same accounts, keys, settings and projects with no extra step.
- **`GET /api/system/info`** adds `data_dir_source` next to `data_dir` and `db_size_bytes`.
- **Settings -> Appearance and backup** has a **Data folder** row for admins: the full path, a **Copy** button, the source and platform, and the database size. **Export settings and projects** and **Restore from a backup** stay the way to move data between two machines (keys are never exported).
- **Docs:** `docs/INSTALL.md` has the new folder table and a "One folder for the browser app and the desktop app" section; `README.md` and `desktop/README.md` say the same.
- **Version 0.8.0** in `config.py`, `tauri.conf.json`, `Cargo.toml`, `frontend/package.json` and the release tag in the desktop workflow.
- **Checks:** backend **113 passed, 1 skipped** (new `test_one_data_folder_for_the_web_and_desktop_app`: fresh install folder per OS, an existing `~/.devcrew` is kept, `DEVCREW_HOME` wins). `npm run build` passes (`dist/assets/index-CYyb19Uy.js`). Live check: `/api/system/info` reports `0.8.0`, the folder and `DEVCREW_HOME`; Settings shows the **Data folder** row with the path, source, platform and size; a fresh home resolves to `~/.local/share/devcrew`.

## 50. Local AI, offline mode and a standalone copy (Dec 25)

- **Local AI for every account.** New `GET /api/me/local` and `PUT /api/me/local`. The GET finds the local server (Ollama on `127.0.0.1:11434`, or the account's own local address), lists its models, and reports the account's offline flag and chosen model. The PUT saves the address (local addresses only, else 400), the model and the offline switch in the account's private `providers.json`.
- **Offline mode.** `llm.is_local_url` recognises `127.0.0.1`, `localhost`, `::1`, `0.0.0.0`, `*.local` and `*.localhost`. When the account's offline flag is on, `llm.complete` refuses a cloud provider before the key check with: "Offline mode is on for this account. Use the local model (Ollama) in Settings -> Local AI, or turn offline mode off." `RunEngine._models_for` then uses the account's local model for every step.
- **Bug fixed on the way:** a run never set the account context, so a member's own key was not used during their runs. `engine._runner` now calls `userdata.set_current_user` with the run's account, also after a restart. `_models_for` also falls back to the account's model preference before the team default.
- **Frontend:** new `components/LocalAI.tsx` card in Settings for every account: local server status, address with Save, model list with Use, Refresh, and an Offline mode switch with a clear sentence.
- **Standalone copy.** `scripts/package-portable.ps1` (Windows: embeddable Python 3.12, pip install `requirements.txt`, backend + `frontend/dist`, `DevCrew.bat`, ZIP) and `scripts/package-portable.sh` (Linux/macOS: python-build-standalone, same layout, `DevCrew.sh`, `.tar.gz`). The data folder is `data` next to the launcher. A new `windows portable` job in `.github/workflows/desktop.yml` builds the ZIP on `windows-latest` and adds it to the release.
- **Checks:** backend **115 passed, 1 skipped** (new `test_local_ai_status_and_offline_switch` and `test_offline_mode_refuses_a_cloud_model`). `npx tsc --noEmit` and `npm run build` pass (`dist/assets/index-DQSz_MzK.js`). Live: `/api/me/local` reports "not running" with a clear error on this machine, and the Settings card shows the status, address, model list and switch. I ran `scripts/package-portable.sh` here: it built `DevCrew-0.8.0-linux-x86_64` with its own Python, and that copy started with health 200 and the page 200 with no system Python. The test copy and the 272 MB archive were deleted after the check; run the script again to make them.
- **Not checked:** a Windows ZIP or `.exe` (needs a Windows runner), a real Ollama model (no local model server here), and the macOS copy.
