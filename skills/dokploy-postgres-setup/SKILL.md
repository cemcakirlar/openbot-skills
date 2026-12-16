---
name: dokploy-postgres-setup
description: "Create a remote Postgres and, when needed, the application that uses it on a Dokploy panel through its API, then choose the connection path that keeps the database off the public internet. Use when a development or staging database has to live on a Dokploy host, or when an app next to it needs an internal database address."
---

# Dokploy Postgres setup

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

## Panel access

This skill has no setup, config or credentials of its own. It assumes the host
already has panel access configured by `dokploy-panel-access`: that skill owns
the saved panel address, the vault key flow, the generic endpoint client and
the endpoint reference. Do not save a second panel address, ask for the key
again, or copy that client here.

If panel access is missing, configure it with `dokploy-panel-access` first. Call
the panel from that installed skill's folder with its `scripts/panel.py` client,
for example `python3 scripts/panel.py get project.all`; its own reference lists
the common endpoints and fields.

## Procedure

1. **Read the panel first.** With the panel access client, call `project.all`
   to find the project and its environments, then `postgres.one` or
   `application.one` when checking an existing service. Get ids from these
   read calls; never invent an id or guess a panel address.
2. **Create the project, then the database.** `project.create` takes a `name`;
   read `project.all` or `project.one` back for the project's `environmentId`.
   `postgres.create` takes `name`, `databaseName`, `databaseUser`,
   `databasePassword` and `environmentId`, and accepts optional `appName`,
   `dockerImage`, `description` and `serverId`. Pass `dockerImage` explicitly to
   the version the application expects (for example `postgres:16-alpine`); the
   panel default can be another major version. Send the payload with the
   password on stdin (`--json -`) or from an untracked file, never on the
   command line.
3. **Deploy and prove it is up.** Call `postgres.deploy` with `postgresId`, then
   read `postgres.readLogs` (`--param postgresId=<id>`, optional `tail`,
   `since`, `search`) until the service starts cleanly. Creating a service is
   not deploying it, and a connection test before the log looks clean is a test
   of nothing.
4. **Choose the connection path.** Default to an SSH tunnel: the database stays
   inside and appears on this machine's loopback. When the application runs on
   the same Dokploy host, use the internal address. Open an external port only
   when forced, and then with `postgres.saveExternalPort` on one port, restricted
   to this machine's address, a separate development database and a strong
   password. Dokploy does not terminate TLS on that port, so an open port is an
   open database.
5. **Put the application next to it when needed.** `application.create` takes
   `name` and `environmentId` (optional `appName`, `description`, `serverId`).
   Set its environment with `application.saveEnvironment` (`applicationId`,
   `env`, plus the build fields its schema expects), sending any secret value
   on stdin or in an untracked file. Then call `application.deploy` and confirm
   with `application.readLogs` or `deployment.all` plus `deployment.readLogs`.
   An application on the internal address removes the reason to open a port at
   all.
6. **Write the connection string to an untracked file.** Keep it in a `.env`
   that git ignores, never in chat, a commit or a log. Define two databases,
   development and test, and keep real data out of the test one: tests create
   and delete rows.
7. **Verify before reporting.** The deploy log is clean, `SELECT version()`
   answers the expected major version, the user has DDL rights, the test
   database is a separate one, and the external port is closed or restricted to
   one address.

## Failure paths

- Panel access missing or no panel address or key: the access client exits 2.
  Configure `dokploy-panel-access` first; never guess a panel address or write a
  key into this skill.
- 401 or 403: the key is expired, rotated or lacks the scope. Stop and replace
  it through the vault flow; do not loop the call.
- 400 from a write: the payload fails validation. Read the rejected field and
  the endpoint's schema, fix the payload, then retry once.
- 404 on an endpoint: the path, action or entity id is wrong, or this panel
  release does not offer it. Check the panel access reference and the panel's
  OpenAPI document instead of trying variations.
- A write timed out or returned 5xx: read the resource back before retrying; the
  first request may already have created or deployed it.
- Deploy log shows a crash loop: read the log and report the first real line.
  Do not open an external port to "make it work".

## Done means

One short table with the project, the Postgres service and the application, each
row naming its address and the check that proves it. Then one or two lines on
the chosen connection path and why, and a separate list of the decisions still
waiting for the owner. No secret, password or full connection string in the
report.
