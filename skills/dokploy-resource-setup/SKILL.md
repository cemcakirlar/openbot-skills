---
name: dokploy-resource-setup
description: "Create a remote Postgres and, when needed, the application that uses it on a Dokploy panel through its API, then choose the connection path that keeps the database off the public internet. Use when a development or staging database has to live on a Dokploy host, or when an app next to it needs an internal database address."
---

# Dokploy resource setup

Outcome: a Postgres service and, when the app runs on the same host, that app,
both deployed on one Dokploy panel, reached over the connection path the owner
approved, with no secret in the chat and no database open to the internet by
default.

## When to use

- A development or staging database must live on a Dokploy host.
- An application will run on that host and should reach the database through an
  internal address, not a public port.
- Not for customer data over an external port. That decision belongs to the
  owner, and this skill only prepares the options.

## Setup

This skill needs the panel address of one Dokploy instance. It is written once
per host and read on every run:

```bash
python3 scripts/setup.py
```

Exit codes: 0 configured or done, 2 config or vault key needed (run setup or
save the key), 1 error or bad usage. The config is written to
`<Shared>/openbot-config/skills/dokploy-resource-setup/config.json`, never inside this
folder. The root resolves from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`,
`OPENBOT_HOME`, walking up to an OpenBot root with `Agents` and `Shared`, then
`~/OpenBot/Shared/openbot-config` when it exists; an ambiguous or missing root
asks with `ASK:` for `--shared-root <Shared path>`. `OPENBOT_SKILLS_CONFIG`
overrides the config file path for tests and maintenance, and old per-user
config folders are never read or written. The `DOKPLOY_URL` environment
variable wins over the stored value, so a second panel needs no rewrite.

The panel API key is never stored in this config or in chat. Resolve
`DOKPLOY_API_KEY` in one order: call `openbot.list_api_keys` and use the saved
vault key when it exists; otherwise use `DOKPLOY_API_KEY` from the environment
when it is already set; otherwise call `openbot.request_api_key` with that name
so the owner enters it in the secure form and OpenBot saves it in the vault. If
a key is pasted into chat, save it at once with `openbot.save_api_key` and never
repeat it. Pass it only in the environment of the single command that needs it.

## Procedure

1. **Read the panel address from config and the key through the secret flow.**
   Do not ask for either again when they exist. Call `openbot.list_api_keys`;
   when `DOKPLOY_API_KEY` is present, quote the returned path in the environment
   of the single command that needs it. Otherwise use `DOKPLOY_API_KEY` from the
   environment when it is already set. When neither exists, call
   `openbot.request_api_key` with that name and a short title such as "Dokploy
   panel API key"; the owner enters a time-limited key from **Settings → Profile
   → API/CLI Keys** in the secure form. Never print the key or paste it into a
   file or a message.
2. **Call the panel through the shipped client.** `scripts/panel.py` wraps
   `scripts/dokploy_api.py`; it sends `x-api-key` and JSON to
   `<panel>/api/<endpoint>`. Endpoints are written `entity.action`:
   `project.create`, `postgres.create`, `postgres.deploy`, `postgres.readLogs`,
   `application.create`, `application.deploy`, `deployment.logs`. Pass query
   values with `--param key=value`; send a POST body with `--json '<object>'`,
   `--json-file <path>` or on stdin (`--json -`). Put payloads that carry a
   password or connection value on stdin or in an untracked file, never on the
   command line. For example:

   ```bash
   python3 scripts/panel.py get project.all
   python3 scripts/panel.py post project.create --json '{"name": "<project>"}'
   ```

   Success prints the JSON response and exits 0; bad usage, an HTTP error or an
   unreachable panel exits 1 and names the endpoint and status; a missing config
   or `DOKPLOY_API_KEY` exits 2 before any request. A wrong path or a missing
   header comes back from the panel as 404 or 401, not as a helpful message.
3. **Create the project, then the database.** `project.create` first, then
   `postgres.create` with the image named explicitly as `postgres:16-alpine`.
   The default image can be another major version, and the application expects
   16. Send the payload on stdin or from an untracked file when it carries a
   password.
4. **Deploy and prove it is up.** Call `postgres.deploy`, then
   `postgres.readLogs` with the service id. Creating a service is not deploying
   it, and a connection test before the log looks clean is a test of nothing.
5. **Choose the connection path.** Default to an SSH tunnel: the database stays
   inside and appears on this machine's loopback. When the application runs on
   the same Dokploy host, use the internal address. Open an external port only
   when forced, and then with `saveExternalPort` on one port, restricted to this
   machine's address, a separate development database and a strong password.
   Dokploy does not terminate TLS on that port, so an open port is an open
   database.
6. **Put the application next to it when needed.** `application.create` with
   its environment variables (payload on stdin or in an untracked file), then
   `application.deploy`, then `deployment.logs`. An application on the internal
   address removes the reason to open a port at all.
7. **Write the connection string to an untracked file.** Keep it in a `.env`
   that git ignores, never in chat, a commit or a log. Define two databases,
   development and test, and keep real data out of the test one: tests create
   and delete rows.
8. **Verify before reporting.** The deploy log is clean, `SELECT version()`
   answers `16`, the user has DDL rights, the test database is a separate one,
   and the external port is closed or restricted to one address.

## Failure paths

- No config: print the setup command and exit 2, never guess a panel address.
- 401 or 403: the key is expired, rotated or lacks the scope. Stop, replace the
  vault key through `openbot.request_api_key` (or `openbot.save_api_key` if
  pasted), and do not loop the call.
- 404 on an endpoint: the path or the entity name is wrong. Re-read the panel's
  own API page instead of trying variations.
- Deploy log shows a crash loop: read the log and report the first real line.
  Do not open an external port to "make it work".

## Done means

One short table with the project, the Postgres service and the application, each
row naming its address and the check that proves it. Then one or two lines on
the chosen connection path and why, and a separate list of the decisions still
waiting for the owner. No secret, password or full connection string in the
report.
