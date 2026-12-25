# Run DevCrew as a SaaS

DevCrew is multi-tenant. One server can host many users. Each user signs up and
gets a personal team (a tenant). An admin controls the whole platform.

## What a tenant gets

- Its own team, members, projects and runs.
- Projects of one team are not visible to another team.
- A plan with limits: projects, members, runs each month, tokens each month and storage.
- A trial of the Pro plan when the team is new.
- Its own invite links, API keys and signed-in devices.
- A private folder for each account, for its own model keys (see below).

## Plans

| Plan | Price | Projects | Members | Runs / month | Tokens / month | Storage | Automation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Free | $0 | 2 | 1 | 40 | 500,000 | 200 MB | no |
| Pro | $19 | 15 | 10 | 500 | 5,000,000 | 2 GB | yes |
| Team | $79 | 60 | 50 | 2,500 | 25,000,000 | 10 GB | yes |
| Unlimited | $0 | no limit | no limit | no limit | no limit | no limit | yes |

- A new sign-up starts a **14-day trial of the Pro plan**. When the trial ends,
  the team falls back to Free.
- The default team (the first admin on a self-hosted server) starts on Unlimited.
- A team that an admin makes in Settings starts on Unlimited. The admin can pick
  another plan at any time. Setting a plan by hand ends a trial.

The plan checks are in `backend/app/plans.py`:

- New project: `check_project_quota`.
- New account: `check_member_quota`. This check also guards an invite.
- New run: `check_run_quota` (also blocks autonomous mode when the plan has it off).
- New schedule or Git trigger: `check_automation`.
- Storage: `userdata.check_storage_quota` (called with the project quota).
- Trial start and expiry: `start_trial`, `plan_name`.
- Near-limit warnings: `warnings` (a warning at 80% of runs or tokens).

When a limit is reached, the API answers 403 with a clear message. The user sees
that message in the app.

## Team access

### Invites

An admin, or a member of the team, makes a single-use invite link in
**Settings → Team access**.

- The link ends after 7 days.
- It works one time. The person joins with the code and an account is made.
- The role of the invite is `member` or `viewer`. Never `admin`.
- The member limit of the plan is checked before the invite is made and again
  when the person joins.
- Invites work even when public sign-ups are closed.

### App integrations

Every account can connect its own Slack, Discord, Telegram, GitHub, Notion or
plain webhook in **Settings → App integrations**.

- The settings stay in the account's private folder and are masked in the API.
- Slack and Discord use an incoming webhook; Telegram uses a bot token and a
  chat id; the plain webhook gets a JSON POST with a `text` field.
- GitHub can create an issue in a saved `owner/name` repository. Notion can add
  a paragraph to a shared page.
- Chat apps get one message when a run of that account finishes, fails or is
  stopped while active. Each app has a Run messages switch.
- A blocked host gives a clear error, and a failed app never breaks a run.

The code is in `backend/app/integrations.py` and
`backend/app/routers/integrations.py`.

### Devices in a run

A user can let an agent use a phone or a computer. The permission is on or off
for each device.

1. A run saves the account that started it.
2. The device step of the run lists that account's allowed devices.
3. An agent picks one action for one device, from `show_message`, `open_url`,
   `notify`, `screenshot`, `read_page` and `click`.
4. The command waits in the device queue. The device reads it at
   `POST /api/devices/poll` and reports at `POST /api/devices/result`.
5. The run shows the action and the result as a task, an artifact, an event and
   a block in the Working process panel.

The run waits `device_wait_seconds` (default 10) for an answer. A run with no
allowed device skips the step. A run started by a schedule or a Git trigger has
no account, so it skips the step too.

### API keys

An account can make API keys for scripts and the command-line tool.

- A key acts as the account that made it. It has the same team and role.
- The full key is shown **once**. The database keeps only a SHA-256 hash and the
  first 12 characters.
- Send the key as `Authorization: Bearer dc_...`.
- The list shows when a key was last used. Delete a key to stop it at once.

### Sessions and devices

Each login makes a session. In **Settings → Team access** a user sees every open
session with its browser, address and start time, and can:

- sign out one other device;
- sign out every other device at once.

The app never sends a session token back to the browser. A session id is only a
hash prefix.

### Usage warnings and export

- The Overview page shows the trial days left and a warning when 80% of the
  monthly runs or tokens are used.
- `GET /api/team/export` gives one team's data: team, plan, usage, members,
  projects and totals. It has no passwords and no keys. Use it for a backup or a
  move to another server.

## Admin controls

In **Settings → SaaS plans and platform** an admin can:

- Open or close public sign-ups.
- See users, teams, projects, runs this month and total tokens.
- Set the plan of each team.
- Turn an account off (it cannot log in) or on.
- Delete an account, delete a team, move a project to another team.

The same data is at `GET /api/admin/platform`. Admin only.

## Endpoints

| Method | Path | Who |
| --- | --- | --- |
| POST | `/api/auth/signup` | public, when sign-ups are open. Starts a Pro trial. |
| POST | `/api/auth/join` | public, with a valid invite code |
| GET | `/api/auth/status` | public, shows `signup_enabled` |
| GET | `/api/auth/sessions` | current user, own sessions |
| DELETE | `/api/auth/sessions/{id}` | current user, sign out one device |
| POST | `/api/auth/sessions/revoke-others` | current user, sign out other devices |
| GET | `/api/keys` | own keys; an admin sees all |
| POST | `/api/keys` | current user, makes a key |
| DELETE | `/api/keys/{id}` | owner or admin |
| GET | `/api/team/plan` | current user's plan, usage, trial and warnings |
| GET | `/api/team/export` | current team; an admin may pass `team_id` |
| GET | `/api/plans` | public plan list |
| GET | `/api/teams` | team list with plan and usage |
| PUT | `/api/teams/{id}` | admin, set the plan |
| GET | `/api/teams/{id}/invites` | admin, or a member of that team |
| POST | `/api/teams/{id}/invites` | admin, or a member of that team |
| DELETE | `/api/invites/{id}` | admin, or a member of that team |
| GET | `/api/admin/platform` | admin, platform totals and all teams |
| PUT | `/api/users/{id}` | admin, set role, team, password or `disabled` |

## Deploy for real users

1. Put the app behind HTTPS. Use a reverse proxy (Caddy or Nginx) with a real
   domain and a TLS certificate.
2. Start the server on `0.0.0.0`. Login is then always on:
   `DEVCREW_HOST=0.0.0.0 DEVCREW_AUTH=1 .venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`
3. Open the app, make the first admin account, then make your first team and
   project.
4. Keep public sign-ups off until you are ready. Turn them on in Settings.
5. Set `DEVCREW_HOME` to a disk that you back up. It holds the database, the
   accounts and the workspace folders.
6. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `GOOGLE_REDIRECT_URI` to
   allow Google login.

### Limits to plan for

- The database is SQLite in one file. It is good for one server and light
  traffic. For many servers, move to Postgres and move agent work to a job queue.
- Runs execute in the server process. Use one worker process, or a queue, to
  keep the run engine correct.
- API keys for model providers belong to the platform owner, not to a tenant.
  Each team's spend is tracked and limited by its plan.
- Payments are **not** included. There is no Stripe or other checkout. An admin
  sets a plan by hand. To sell plans, add a payment provider and change the plan
  from its webhook.

## Local AI and offline mode

Each account can use a local model (Ollama, LM Studio, llama.cpp). The choice is
stored in the account's private folder, so it is not shared between accounts.

- **Settings → Local AI** lists the models of a local server and sets one model
  for every agent of that account.
- **Offline mode** blocks every cloud model call for that account. Runs then use
  the local model and need no internet.
- The server still needs a model for accounts that do not set one.

## Desktop app

The desktop app runs the same backend and the same interface, so all of these
features are in it. On a local desktop the server listens on `127.0.0.1`, so
login is off and the local user has no account. To use teams, invites and keys
on the desktop, start it with `DEVCREW_AUTH=1` (or on a network address) and
make an account. Read [desktop/README.md](../desktop/README.md).

## Backup

- `GET /api/backup/export` gives settings, memories, agents and workflows. It has
  no keys.
- `GET /api/team/export` gives one team's accounts, projects and totals.
- Back up the whole `DEVCREW_HOME` folder for accounts, projects and runs.

## SaaS dashboard (admin only)

The **SaaS admin** tab (and the **SaaS** button in the top bar) opens the
platform console. Only admins see it; other roles get 403 from the API.

- **Totals:** users and active users, new users and teams this week, projects,
  runs, this month's runs, tokens and spend, and spend for all time.
- **Plans in use:** the plan cards with their limits and the number of teams on
  each plan. Change a team's plan in the team row. A plan set by hand replaces
  the trial. `PUT /api/teams/{id}` with `{"plan": "free|pro|team|unlimited"}`.
- **Accounts:** find a user, change role (admin, member, viewer) or team, switch
  the account off or on, reset the password, delete the account, and make a new
  account. A password reset returns a temporary password once and ends the
  user's open sessions: `POST /api/admin/users/{id}/password`.
- **Sign-up:** close or open public sign-up without leaving the page
  (`PUT /api/settings` with `allow_signup`).
- **Trouble spots:** the last eight failed runs with their error, and the last 15
  audit rows.
- `GET /api/admin/overview` gives all of these numbers in one call.

## Hide and show sections

Every card with a title has a small **Hide** button. Press it to fold the card;
the page remembers the choice per browser (`localStorage`,
`devcrew.section.<title>`). Press **Show** to open it again. Pages with many
cards have a Hide button on each card: Overview, Settings, Usage, Automation,
Live, and the SaaS dashboard.

## Live view and live server

The **Live** tab watches the project folder while agents write code.

- `GET /api/live/{project_id}/files` lists the files with their size and change
  time. The page reads it every 2.5 seconds, marks files that changed while you
  watch, and reloads the open file every 4 seconds. **Pause auto refresh** stops
  both.
- `GET /api/live/{project_id}/file?path=` returns one text file.
- **Start server** runs the project's development server in the project folder
  and returns the address. **Stop** ends it. The page shows the server in a frame
  and its output below.
- The command is `dev_command` in Settings (Advanced coding), where `{port}`
  becomes the port number. When it is empty, DevCrew looks for `npm run dev`
  (`package.json`), `manage.py runserver`, or uses
  `python3 -m http.server {port}` for static files.
- The browser reaches the server through
  `/api/live/{project_id}/proxy/...`, so no second port is opened on the host.
- A live server needs project access; a member of another team gets 403/404.

## Chat tools

The Chat tab has a small toolbar above the thread:

- **Model** picker: choose the model for this chat, or keep the default model.
- **Regenerate**: puts the last question back in the box, so you can send it
  again (with a different model, for example).
- **Export**: saves the whole chat as a Markdown file.
- **Clear**: removes the messages of the project (`DELETE
  /api/projects/{id}/messages`). Runs, tasks and reports stay.

## Agents: on/off and try-out

- In Team → Agent builder, **Agent is on** switches an agent off without deleting
  it. An off agent stays in the list with a red `off` badge and is left out of
  runs. `PUT /api/agents/{id}` with `{"enabled": false}`. Migration 007 adds the
  column; existing agents start on.
- **Try this agent** sends one prompt to the agent's own instructions and model
  and shows the answer with the token count (`POST /api/agents/{id}/test`). It
  changes no files and is not a run. A missing model gives a clear 400 error.

## Automation extras

- **Duplicate** copies a schedule and starts the copy paused.
- **Pause all** and **Resume all** switch every schedule at once and show how
  many are running.
- The page already shows the next run, the last run and its status per schedule.

## Log out

There is a **Log out** item at the bottom of the sidebar (with the user name in
its tooltip) and a log-out icon in the top bar. On a phone both are in the
navigation drawer or top bar. Logging out ends the session on the server.

## Archive a project

The Overview page has a **Projects** card.

- **Archive** puts a project away. Its folder and files stay on disk. It no
  longer shows in the sidebar, in the project list, or on the Overview card.
- **Archived (n)** opens the archived list. **Restore** brings the project back.
- A user of the project's team can archive and restore it. A viewer cannot
  change data. Opening the folder again also restores the project.
- `PUT /api/projects/{id}` with `{"archived": true|false}`. Moving a project to
  another team or renaming it still needs an admin.
- `GET /api/projects` lists active projects. `GET /api/projects?archived=1`
  lists the archived ones.

## Export the platform data (CSV)

The SaaS dashboard has two download links in **Sign-up and access**:

- **Accounts CSV** (`/api/admin/export/accounts.csv`): user name, role, team,
  on/off state and creation time. No password hash and no key.
- **Runs CSV** (`/api/admin/export/runs.csv`): the last 5000 runs with status,
  mode, tokens and cost.
- Both need an admin account and both write an audit row.
