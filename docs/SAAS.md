# Run DevCrew as a SaaS

DevCrew is now multi-tenant. One server can host many users. Each user signs up and gets a personal team (a tenant). An admin controls the whole platform.

## What a tenant gets

- Its own team, members, projects and runs.
- Projects of one team are not visible to another team.
- A plan with limits: projects, members, runs each month and tokens each month.

## Plans

| Plan | Price | Projects | Members | Runs / month | Tokens / month | Automation |
| --- | --- | --- | --- | --- | --- | --- |
| Free | $0 | 2 | 1 | 40 | 500,000 | no |
| Pro | $19 | 15 | 10 | 500 | 5,000,000 | yes |
| Team | $79 | 60 | 50 | 2,500 | 25,000,000 | yes |
| Unlimited | $0 | no limit | no limit | no limit | no limit | yes |

- A new sign-up starts on Free.
- The default team (the first admin on a self-hosted server) starts on Unlimited.
- A team that an admin makes in Settings starts on Unlimited. The admin can pick another plan at any time.

The plan checks are in `backend/app/plans.py`:

- New project: `check_project_quota`.
- New account: `check_member_quota`.
- New run: `check_run_quota` (also blocks autonomous mode when the plan has it off).
- New schedule or Git trigger: `check_automation`.

When a limit is reached, the API answers 403 with a clear message. The user sees that message in the app.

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
| POST | `/api/auth/signup` | public, when sign-ups are open |
| GET | `/api/auth/status` | public, shows `signup_enabled` |
| GET | `/api/team/plan` | current user's plan and this month's usage |
| GET | `/api/plans` | public plan list |
| GET | `/api/teams` | team list with plan and usage |
| PUT | `/api/teams/{id}` | admin, set the plan |
| GET | `/api/admin/platform` | admin, platform totals and all teams |
| PUT | `/api/users/{id}` | admin, set role, team, password or `disabled` |

## Deploy for real users

1. Put the app behind HTTPS. Use a reverse proxy (Caddy or Nginx) with a real domain and a TLS certificate.
2. Start the server on `0.0.0.0`. Login is then always on:
   `DEVCREW_HOST=0.0.0.0 DEVCREW_AUTH=1 .venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`
3. Open the app, make the first admin account, then make your first team and project.
4. Keep public sign-ups off until you are ready. Turn them on in Settings.
5. Set `DEVCREW_HOME` to a disk that you back up. It holds the database, the accounts and the workspace folders.
6. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `GOOGLE_REDIRECT_URI` to allow Google login.

### Limits to plan for

- The database is SQLite in one file. It is good for one server and light traffic. For many servers, move to Postgres and move agent work to a job queue.
- Runs execute in the server process. Use one worker process, or a queue, to keep the run engine correct.
- API keys for model providers belong to the platform owner, not to a tenant. Each team's spend is tracked and limited by its plan.
- Payments are **not** included. There is no Stripe or other checkout. An admin sets a plan by hand. To sell plans, add a payment provider and change the plan from its webhook.

## Backup

- `GET /api/backup/export` gives settings, memories, agents and workflows. It has no keys.
- Back up the whole `DEVCREW_HOME` folder for accounts, projects and runs.
