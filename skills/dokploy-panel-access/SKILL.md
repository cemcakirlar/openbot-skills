---
name: dokploy-panel-access
description: "Call the Dokploy panel API with a stored panel address and the DOKPLOY_API_KEY kept in the OpenBot vault. Use when the owner asks to inspect or operate a Dokploy panel, to find which panel endpoints and fields are available, or to set up Dokploy API access, without creating database or application resources on its own."
---

# Dokploy panel access

Outcome: a saved Dokploy panel address on this host and a thin API client that
uses the vault key to call any panel endpoint. This skill owns panel connection
setup, the vault key flow, and the map of what can be read or changed through
the API. Creating projects, databases, or applications is a separate task and
needs the owner's explicit request.

## When to use

- The owner asks to inspect or operate a Dokploy panel through its API.
- A call needs the right endpoint, query values or payload shape; read
  `references/api.md` for the common read and write calls.
- A host needs Dokploy API access configured once and reused across calls.
- Not for creating projects, databases, or applications on its own. Those
  actions need the owner's explicit request for that action.

## Setup

This skill needs the panel address of one Dokploy instance. Run once per host
from the installed skill folder:

```bash
python3 scripts/setup.py
python3 scripts/setup.py --url https://panel.example.com
```

The panel address is stored at
`<Shared>/openbot-config/skills/dokploy-panel-access/config.json`, never inside
this folder. The root resolves from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`,
`OPENBOT_HOME`, walking up to an OpenBot root with `Agents` and `Shared`, then
`~/OpenBot/Shared/openbot-config` when it exists. An ambiguous or missing root
prints `ASK:` and waits for `--shared-root <Shared path>`, exit 2. Setup also
writes the ownership manifest `manifest.json` beside the config, and
`OPENBOT_SKILLS_CONFIG` overrides the config file path for tests and
maintenance. The `DOKPLOY_URL` environment variable overrides the stored
address at read time and is never written.

Running `python3 scripts/setup.py` without `--url` shows the stored address or
prints `ASK:` when no address is known yet. `--json` prints the same result as a
JSON object. Exit codes: 0 configured, 2 an answer from the owner is needed, 1
error or bad usage.

## API key

Never ask for the key in chat prose or write it to a file. Resolve
`DOKPLOY_API_KEY` in one order:

1. Call `openbot.list_api_keys` and use the saved vault key when it exists.
2. Otherwise use `DOKPLOY_API_KEY` from the environment when it is already set.
3. Otherwise call `openbot.request_api_key` with that name and a short title so
   the owner enters it in the secure form and OpenBot saves it in the vault.
4. If a key is pasted into chat, save it at once with `openbot.save_api_key`
   and never repeat it.

When a vault key exists, quote its returned path only in the environment of the
single command that needs it. Pass it only in the environment of that command,
never in a file, log, or message.

## Calling the panel

From the installed skill folder, with `DOKPLOY_API_KEY` in the environment of
the single command:

```bash
python3 scripts/panel.py get project.all
python3 scripts/panel.py get postgres.one --param postgresId=<id>
python3 scripts/panel.py post project.create --json '{"name": "<project>"}'
echo '<json object>' | python3 scripts/panel.py post <entity.action> --json -
```

- Endpoints use `entity.action` names such as `project.all`, `project.create`.
  `get` takes repeatable `--param key=value`; `post` takes a JSON object via
  `--json`, `--json-file`, or stdin.
- Put payloads that carry passwords or connection values on stdin or in an
  untracked file, never on the command line or in the report.
- Read-only calls are the default. Any create, update, deploy, or delete call
  needs the owner's explicit request for that action.
- `references/api.md` lists common read endpoints, write endpoints by area, the
  key fields each one takes, and the failure paths. When a call needs the exact
  schema for this panel release, read `settings.getOpenApiDocument`; the panel's
  own document is the final word.
- Exit codes: 0 success, 1 HTTP/network/bad usage error, 2 missing config or
  vault key (run setup or save the key). On 401/403, stop and replace the vault
  key through `openbot.request_api_key`; do not loop.

## Failure paths

- No config or missing panel address: setup prints `ASK:` or the client exits 2
  with the setup command; never guess a panel address.
- Missing `DOKPLOY_API_KEY`: exit 2 before any request; resolve it through the
  vault flow instead of writing it into config.
- 400 validation error: read the field the panel rejected and the endpoint
  schema, fix the payload, then retry once.
- 401/403: stop; replace the expired or insufficient vault key once, and do not
  loop.
- 404: the endpoint name or entity id is wrong, or the panel release lacks it.
  Check `references/api.md` and the panel's OpenAPI document instead of trying
  variations.
- 5xx or unreachable: exit 1 names the endpoint and status. Check the panel
  address and health; before retrying a failed write, read the resource back
  because the first request may have landed.
- A wrong path or missing header comes back from the panel as 404 or 401, not
  as a helpful message.

## Done means

The panel address is saved and a simple read call, such as `project.all`,
answers through `scripts/panel.py` without revealing the API key in output,
files, or chat. The full endpoint map and failure table live in
`references/api.md`.
