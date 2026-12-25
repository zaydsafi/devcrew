# Admin guide

This guide is for the person who runs a DevCrew server for other people.

## 1. Before the first start

You need:

- A server with Python 3.11+ , Node.js 20+ and Git.
- A domain name and HTTPS. Use Caddy or Nginx in front of the app.
- A disk for `DEVCREW_HOME` that you back up.

Install and build:

```bash
bash scripts/install.sh
```

Start the server on the network with logins on:

```bash
DEVCREW_HOME=/srv/devcrew DEVCREW_HOST=0.0.0.0 DEVCREW_AUTH=1 \
  .venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

Open the site and make the first admin account on the first-run screen.

## 2. Environment variables

| Variable | Default | Use |
| --- | --- | --- |
| `DEVCREW_HOME` | `~/.devcrew` | Data folder: database, accounts, worktrees. |
| `DEVCREW_HOST` | `127.0.0.1` | Address to listen on. Login turns on when this is not loopback. |
| `DEVCREW_PORT` | `8000` | Port. |
| `DEVCREW_AUTH` | off | Set to `1` to always require a login. |
| `DEVCREW_WEBHOOK_TOKEN` | empty | Required header value for the Git webhook. |
| `DEVCREW_SCHEDULER_SECONDS` | `30` | How often the scheduler checks for due work. |
| `DEVCREW_HTTPS` | off | Set to `1` so the OAuth callback uses `https`. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | empty | Turn on "Sign in with Google". |
| `DEVCREW_URL`, `DEVCREW_TOKEN` | — | Used by the command-line tool, not by the server. |

Do not put model keys in these variables. Keys are entered in the app and kept
in the OS keychain.

## 3. Users and roles

Open **Settings → Users**.

| Role | Can |
| --- | --- |
| admin | See all teams, change settings, users, teams and plans, use every tool. |
| member | Work on the projects of their own team. |
| viewer | Read only. Cannot change files or start a run. |

An admin can:

- Add an account with a name, password, role and team.
- Change the role or the team of an account.
- Set a new password.
- **Turn off** an account. A turned-off account cannot log in. **Turn on**
  gives access back.
- Delete an account.

Every change is written to the audit log: who, which route, which status and
when. No request body and no key is stored.

## 4. Teams and plans

A team is a tenant. A team has its own members, projects, runs and usage.

New sign-up accounts get a personal team with a 14-day trial of the Pro plan.
When the trial ends the team falls back to Free. The first admin on a
self-hosted server gets the Unlimited plan. A team that an admin makes in
Settings starts on Unlimited. A plan that an admin sets ends the trial.

Open **Settings → SaaS plans and platform** to:

- See all users, teams, projects, runs this month and total tokens.
- Set the plan of each team.
- Open or close public sign-ups.
- Turn accounts off and on.

Plans and limits are in [SAAS.md](SAAS.md). When a limit is reached, the API
answers 403 and the user sees the reason in the app. The Overview page shows a
warning at 80% of the monthly runs or tokens.

An admin or a team member can make a single-use invite link in
**Settings → Team access**. The link ends after 7 days, gives the role `member`
or `viewer`, and is checked against the member limit of the plan.

Each account can make API keys for scripts and the CLI. A key acts as its
owner, with the same team and role. The database keeps only a hash. Delete the
key in **Settings → Team access** to stop it at once.

The same data is at `GET /api/admin/platform`. Admin only.

## 5. HTTPS

Put the app behind a reverse proxy that has the certificate.

Caddy example:

```
app.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Nginx example:

```
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
}
```

The `Upgrade` lines are needed for the live terminal and the event stream.

Set `DEVCREW_HTTPS=1` when the public address is HTTPS.

## 6. Google login

1. Make an OAuth 2.0 client (Web application) in Google Cloud Console.
2. Add `https://app.example.com/api/auth/google/callback` as a redirect URI.
3. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `GOOGLE_REDIRECT_URI`.
4. Restart the server. The login screen then shows **Sign in with Google**.

## 7. Backup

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

## 8. Upgrade

```bash
git pull
.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund && npm run build)
# restart the server
```

Migrations run at start and keep the data. Read the new entry in
`PROGRESS.md` before you upgrade.

## 9. Watch the server

- `GET /api/health` answers `{"ok": true}` when the process is up.
- `GET /api/system/info` and `GET /api/system/activity` give the version and
  recent work for the Overview page.
- The Overview page shows the health of the platform, the plan and usage, and a
  card for each project.
- Server log: keep the output of uvicorn. Run it under systemd or a process
  manager so it starts again after a reboot.

## 10. Plan the size

- One SQLite file serves one server with light traffic.
- The run engine lives in the server process. Keep one worker process.
- Model keys belong to the platform owner. Each team is limited by its plan.
- Payments are not included. An admin sets a plan by hand. To sell plans, add a
  payment provider and change the plan from its webhook.

## 12. App integrations (per account)

Every account connects its own Slack, Discord, Telegram, GitHub, Notion or plain
webhook in **Settings → App integrations**. The settings stay in the account's
private folder and are masked in the API.

- Slack and Discord use an incoming webhook; Telegram uses a bot token and a
  chat id; the plain webhook gets a JSON POST with a `text` field.
- GitHub can create an issue in a saved `owner/name` repository. Notion can add
  a paragraph to a shared page.
- Chat apps get one message when a run of that account finishes, fails or is
  stopped. Each app has a Run messages switch.
- A blocked host gives a clear error, and a failed app never breaks a run.

## 13. Local AI and offline mode

Each account can use a local model. The admin does not set it; the user does,
in **Settings → Local AI**. Offline mode blocks every cloud model call for that
account, so runs work with no internet. See `docs/INSTALL.md` section 9.

## 14. Shared data folder

The browser app and the desktop installer app run the same server and read the
same per-user folder on Windows, macOS and Linux. One shared folder means
accounts, keys, settings and projects are in both.

- `DEVCREW_HOME` wins if it is set.
- An older `~/.devcrew` folder keeps being used.
- Otherwise the per-OS app-data folder is used.

The path is shown in **Settings → Appearance and backup**. **Export/Restore
backup** moves data between two machines.

## 15. One model for all users (optional)

An admin can force one model for every account:

1. Open **Settings** and pick a model in **Default model for agents**.
2. Turn on **Apply this model to all users**.
3. The model is then used for every agent and account, instead of each
   account's own choice.

Leave the switch off to keep per-account choices. A user who turns on
**Offline mode** still uses their local model; the admin choice is ignored
then.

## 11. Checklist before you open the site

1. HTTPS works.
2. `DEVCREW_AUTH=1` and a network host are set.
3. The admin password is strong and saved in a password manager.
4. Public sign-ups are in the state you want.
5. The plan of each team is correct.
6. `DEVCREW_WEBHOOK_TOKEN` is set if the Git webhook is on.
7. Backup runs on a schedule.
8. The network allow list is set if the web tools must stay narrow.

See also: [SAAS.md](SAAS.md), [SECURITY.md](../SECURITY.md),
[USER_GUIDE.md](USER_GUIDE.md).
