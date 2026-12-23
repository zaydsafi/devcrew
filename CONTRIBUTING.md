# Contributing to DevCrew

Thank you for your help. This page tells you how to set up the project, make a
change and send it.

## 1. Before you write code

- Small fix or clear bug: open the change directly.
- New feature or a change to behavior: open an issue first. Say what you want
  to change and why. This avoids double work.
- One change per pull request. Do not mix a fix with a refactor.

## 2. Set up the project

You need:

- Python 3.11 or newer.
- Node.js 20 or newer and npm.
- Git. DevCrew uses Git for checkpoints and worktrees.
- Docker is optional. It lets agents run commands without an approval step.
- Rust and the Tauri CLI are optional. They are only for `desktop/`.

Install everything with one command:

```bash
bash scripts/install.sh
```

This makes `.venv`, installs `backend/requirements.txt`, installs Chromium for
the browser tool, and builds the frontend.

Start the app:

```bash
bash scripts/start.sh        # http://127.0.0.1:8000
```

For frontend work, use hot reload:

```bash
cd frontend && npm run dev   # http://127.0.0.1:3000, proxies /api and /ws to 8000
```

## 3. Run the checks before you send

Backend tests. They use a fake model and a local test server. They need no
network and no key.

```bash
cd backend
DEVCREW_FAKE=1 DEVCREW_NO_DOCKER=1 ../.venv/bin/python -m pytest -q
```

Frontend type check and build:

```bash
cd frontend
npx tsc --noEmit
npm run build
```

Python syntax check:

```bash
.venv/bin/python -m compileall -q backend cli
```

Add a test when you change logic. A new rule, a new limit or a fixed bug needs
a test that fails before your change and passes after it.

## 4. Rules for the code

**Paths.** Every file path must stay inside the project folder. Use the helpers
in `backend/app/tools/paths.py`.

**Keys.** Never write a key, token or password to a file, the database, a log,
a test or a commit. Keys go to the OS keychain through
`backend/app/secrets.py`.

**Team access.** Every route that reads or changes a project, run, chat or
account must check the team of the caller. Use the helpers in
`backend/app/access.py`.

**Settings.** Put a new setting in `DEFAULT_SETTINGS` in
`backend/app/config.py`. Add the name to the bool list in
`backend/app/routers/settings.py` if it is a true/false value. The Settings
route rejects unknown keys on purpose.

**Database.** Add a new numbered migration at the end of the list in
`backend/app/db.py`. Do not change an old migration. Update the expected
version in `backend/tests/test_units.py`.

**Python.** Use type hints. Keep the code plain and readable. Do not add a
library for a small job.

**Frontend.** Use React function components and TypeScript. Put shared types in
`frontend/src/types.ts`. Use Tailwind classes and the small components in
`src/components/ui.tsx`, so the pages look the same.

**Text for users.** Write short sentences. Say what happened, not how the code
works.

## 5. Where new code goes

| What | Folder |
| --- | --- |
| API route | `backend/app/routers/` |
| Run engine, routing, merge | `backend/app/orchestrator/` |
| Model providers | `backend/app/providers/` |
| Tools: files, shell, git, web, MCP | `backend/app/tools/` |
| Data models | `backend/app/models.py` |
| Background jobs, notices | `backend/app/scheduler.py`, `backend/app/notify.py` |
| Page or panel | `frontend/src/components/` |
| Command-line command | `cli/devcrew.py` |

A new route is added in `backend/app/main.py` with `app.include_router`.

## 6. Write down the change

- Update `README.md` when a feature, command or setting changes.
- Update `docs/` when a guide becomes wrong.
- Add a short entry at the end of `PROGRESS.md`. Say what you changed, what you
  checked and what you did not check.

## 7. Commit messages

Use a short first line in the imperative mood:

```
Add team plan limits to the run route

A Free team could start more runs than its plan allows. Check the plan
before a run starts and return 403 with a clear message.
```

Do not commit:

- `data/` (accounts and database)
- `.venv/`, `node_modules/`, `frontend/dist/`, `desktop/release/`
- zip files, installers and local screenshots
- keys, tokens or `.env` files

## 8. Send the pull request

In the pull request description say:

1. What changed and why.
2. How you checked it. Give the commands and the result.
3. What you did not check.

A maintainer reviews the change. Small pull requests get reviewed faster.

## 9. Questions

Open an issue with the label question. For a security problem, read
[SECURITY.md](SECURITY.md) and do not open a public issue.
