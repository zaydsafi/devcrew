# User guide

This guide takes you from a new install to your first finished task. For the
step-by-step install on Windows, macOS or Linux, read [INSTALL.md](INSTALL.md).

## 1. Install and start

You need Python 3.11 or newer, Node.js 20 or newer and Git.

```bash
bash scripts/install.sh
bash scripts/start.sh
```

On Windows use `scripts\install.ps1` and `scripts\start.ps1`.

Open http://127.0.0.1:8000. On a local address the app opens without a login.
On a network address you see a first-run screen: make the admin account there.

## 2. Choose a model

1. Open **Settings**.
2. Pick a provider. OpenRouter is the default.
3. Paste your key and press **Test**, then **Load models**.
4. Pick a default model, or leave it empty and set a model for each agent.

The key goes to the OS keychain. It is not written to the database.

No key yet? Turn on **Demo mode** in Settings. A fake model answers, the pipeline
still runs, and the output is marked as demo output.

An admin can set one model for every user: turn on **Apply this model to all users**
in Settings and pick the model. This is optional. If you turn on **Offline mode**,
your local model is used and the admin choice is ignored.

## 3. Open a project

In the left panel press **Open** and select a folder. You can also make a new
folder or clone a Git repository.

Rules:

- Agents can only touch files inside this folder.
- Use a Git repository. DevCrew makes a checkpoint commit before each run, so
  **Undo** can return the project to that point.
- One project belongs to one team. Members of another team do not see it.

## 4. The tabs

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

## 5. Your first task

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

## 6. Modes

| Mode | What it does |
| --- | --- |
| Ask | Answers and explains. It does not change files. |
| Plan | Writes a plan and waits for your approval before coding. |
| Act | Asks before commands and before the merge. |
| Autonomous | Runs without questions. Limits still apply. Use it on a branch or a copy. |

Limits: steps, wall time, tokens and cost per run, from Settings. The run stops
at the limit even in Autonomous mode.

## 7. Build your own team

Open **Team**.

- **Agent builder:** make an agent with a role, instructions, model, fallback,
  tools and permissions. Clone, import or export one.
- **Workflow builder:** join agent steps, approval steps and parallel steps by
  drag and drop.
- **Team templates:** start from a web, API, mobile, desktop or bug-fix flow.
  **Use template** makes an editable copy.
- **Prompt library:** keep prompts that you use again.

## 8. Steering and notes

- Send a message to one agent or to the whole team during a run. The agent reads
  it at its next step.
- Project memory keeps decisions and notes for the next run.
- Knowledge documents are added to a run when the request matches them.

## 9. Tools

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

## 10. Automation

- **Schedules:** start a run at a time you set.
- **Git triggers:** start a run when a branch moves.
- **Webhook:** accept a GitHub or GitLab push. On a server with logins, set
  `DEVCREW_WEBHOOK_TOKEN` and send it in the `X-DevCrew-Token` header.
- **Notifications:** see them in the app, or send them to an outbound webhook.

Automation needs a plan that allows it. See [SAAS.md](SAAS.md).

## 11. Usage, compare and backup

- **Usage** shows tokens and cost by agent and model for each run.
- **Compare** runs the same prompt on two models and shows both answers.
- **Settings → Export** saves settings, memories, custom agents and workflows
  as one file. **Import** reads it back. The file has no keys.

## 12. App integrations (chat apps)

Open **Settings → App integrations**. Every account connects its own apps.

- Slack and Discord: paste an incoming webhook URL.
- Telegram: paste a bot token and a chat id.
- GitHub: save `owner/name` of a repository. The app can make an issue.
- Notion: save a page id. The app adds a paragraph.
- Plain webhook: gets a JSON POST with a `text` field.

Each app has a **Run messages** switch. When it is on, the app gets one short
message when a run of your account finishes, fails or is stopped. A blocked host
gives a clear error, and a failed app never breaks a run.

Settings stay in your private folder and are masked in the API.

## 13. Local AI and offline mode

Open **Settings → Local AI**.

1. Install Ollama from https://ollama.com.
2. Run `ollama pull llama3.2` once (about 2 GB).
3. Press **Use**. The card lists your models.
4. Pick one model. It is used for every agent of your account.
5. Turn on **Offline mode** to block every cloud model call. Runs then work
   with no internet.

LM Studio and llama.cpp also work with their own address. The local model is not
inside the standalone ZIP because of its size. The app finds Ollama on
`127.0.0.1:11434`.

## 14. Data folder and backup

Your data lives in one folder: the database, accounts, keys, settings, workspaces
and worktrees.

- `DEVCREW_HOME` wins if it is set.
- An older `~/.devcrew` folder keeps being used.
- Otherwise the per-OS app-data folder is used (for example
  `%APPDATA%\DevCrew` on Windows).

The path is shown in **Settings → Appearance and backup**. **Export/Restore
backup** moves data between two machines. Back up the whole folder for a full
copy.

## 15. API keys, devices and invites

Open **Settings → Team access**.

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

## 16. Command line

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

## 17. Problems and answers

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

More help: [docs index](README.md), [admin guide](ADMIN_GUIDE.md),
[architecture](ARCHITECTURE.md).
