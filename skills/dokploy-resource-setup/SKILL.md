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

Exit codes: 0 configured, 2 one answer needed, 1 error. The config is written to
`~/.config/openbot-skills/dokploy-resource-setup.json`, never inside this
folder, and `OPENBOT_SKILLS_CONFIG` overrides the location. The `DOKPLOY_URL`
environment variable wins over the stored value, so a second panel needs no
rewrite.

The API key is never stored here. It is read from `DOKPLOY_API_KEY` inside the
command that needs it, so it never lands in a file, a log or a message.

## Procedure

1. **Read the panel address from config.** Do not ask for it again. Ask the
   owner for an API key only when `DOKPLOY_API_KEY` is empty, and ask for a
   time-limited key made in **Settings → Profile → API/CLI Keys**. A key pasted
   into chat has to be rotated afterwards.
2. **Build the call shape once.** Base address `<panel>/api`, header
   `x-api-key`, endpoints written `entity.action`: `project.create`,
   `postgres.create`, `postgres.deploy`, `postgres.readLogs`,
   `application.create`, `application.deploy`, `deployment.logs`. A wrong path
   or a missing header comes back as 404 or 401, not as a helpful message.
3. **Create the project, then the database.** `project.create` first, then
   `postgres.create` with the image named explicitly as `postgres:16-alpine`.
   The default image can be another major version, and the application expects
   16.
4. **Deploy and prove it is up.** Call `postgres.deploy`, then
   `postgres.readLogs`. Creating a service is not deploying it, and a
   connection test before the log looks clean is a test of nothing.
5. **Choose the connection path.** Default to an SSH tunnel: the database stays
   inside and appears on this machine's loopback. When the application runs on
   the same Dokploy host, use the internal address. Open an external port only
   when forced, and then with `saveExternalPort` on one port, restricted to this
   machine's address, a separate development database and a strong password.
   Dokploy does not terminate TLS on that port, so an open port is an open
   database.
6. **Put the application next to it when needed.** `application.create` with
   its environment variables, then `application.deploy`, then `deployment.logs`.
   An application on the internal address removes the reason to open a port at
   all.
7. **Write the connection string to an untracked file.** Keep it in a `.env`
   that git ignores, never in chat, a commit or a log. Define two databases,
   development and test, and keep real data out of the test one: tests create
   and delete rows.
8. **Verify before reporting.** The deploy log is clean, `SELECT version()`
   answers `16`, the user has DDL rights, the test database is a separate one,
   and the external port is closed or restricted to one address.

## Failure paths

- No config: print the setup command and exit 2, never guess a panel address.
- 401 or 403: the key is expired, rotated or lacks the scope. Stop, ask for a
  fresh key, do not loop the call.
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
