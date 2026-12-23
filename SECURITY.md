# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.6.x | Yes |
| 0.5.x and older | No |

## Report a problem in private

Do not open a public issue for a security problem.

1. Open https://github.com/zaydsafi/devcrew/security/advisories/new, or use the
   **Security** tab of the repository and choose **Report a vulnerability**.
2. Write what you found, how to repeat it, and which version you ran.
3. Say if the problem is already public.

You get an answer as soon as possible. This is a small project with no paid
support, so there is no fixed time limit.

Please do not test against another person's server. Use your own local copy.

## What is in scope

- A path that leaves the project folder.
- A login bypass, a role bypass, or a team that sees another team's data.
- A command that runs without the approval it needs.
- A stored key that can be read from the database, an API response or a log.
- A missing access check on an API route.
- Stored or reflected script injection in the interface.
- A broken plan limit that lets a team use more than it pays for.

## What is out of scope

- The app runs commands and code that the user asks for. Use it only with
  people you trust.
- MCP servers and plugins run local commands and code. Install only what you
  trust.
- A weak password on your own account.
- A missing HTTPS certificate on your own test server.
- Demo mode output. It is fake by design.

## How DevCrew protects itself

- File paths stay inside the selected project folder.
- Commands and merges need approval, unless Docker is on or the run is
  Autonomous.
- Model keys live in the OS keychain. They are masked in responses, never
  logged and never written to the database.
- Sessions use HttpOnly cookies, or Bearer tokens for the command-line tool.
  The database keeps only a hash of each token.
- Every change is written to the audit log: actor, route, status and time. No
  body and no key is stored.
- Text from files, web pages and command output goes to the model as data
  inside data tags.

## If you run a public server

1. Put the app behind HTTPS.
2. Start it with `DEVCREW_AUTH=1` and a host that is not loopback.
3. Set `DEVCREW_WEBHOOK_TOKEN` before you use the Git webhook.
4. Add a host to the network allow list if you do not want open web access.
5. Turn off public sign-ups until you are ready for new accounts.
6. Back up `DEVCREW_HOME`.

See [docs/ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) for the full checklist.
