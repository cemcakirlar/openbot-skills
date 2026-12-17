---
name: openbot-host-on-dokploy
description: "Create an OpenBot host as a Dokploy compose app, deploy it, register it to the owner's account with a one-time claim, and set the name the account shows. Use when the owner asks for a new OpenBot host or test host on the panel, or when an existing host has to be rebuilt (its name fixed, its status proven) entirely over the panel API."
---

# OpenBot host on Dokploy

Outcome: a compose app on the panel, deployed and running, signed in to the
owner's account with a one-time claim that stays out of the repository, the panel
environment, messages and logs, and is blanked from the container as soon as it
is spent, showing the display name the owner typed, and proven online by
`openbot status` and by the account's server list.

The whole flow runs over the panel API with a key. No SSH, no panel terminal, no
browser.

## Setup

Run setup once on a machine before the first host. The config lives outside the
skill folder in the shared OpenBot config tree, so installing a new revision
never erases it and deleting that tree leaves no skill trace behind:

- `<Shared>/openbot-config/skills/openbot-host-on-dokploy/config.json`
- the root resolves from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`,
  `OPENBOT_HOME`, walking up to an OpenBot root with `Agents` and `Shared`, then
  `~/OpenBot/Shared/openbot-config` when it exists
- an ambiguous or missing root prints `ASK:` and waits for
  `--shared-root <Shared path>`; `OPENBOT_SKILLS_CONFIG` overrides the config
  file path for tests and maintenance; old per-user config folders are never
  read or written

```bash
python3 scripts/setup.py
```

Setup probes the environment first (`DOKPLOY_PANEL` supplies the panel address
when set, and an existing config keeps its values), then asks only for the three
values it cannot know:

1. the Dokploy panel address
2. the Dokploy project that receives host apps
3. the GitHub template repository holding the Docker template

Optional flags fill the rest when the defaults do not fit: `--environment`,
`--provider`, `--service-name`, `--template-owner`, `--template-repository`,
`--branch`, `--container-work-dir`. There is no `compose_path` config value and
no default docker folder: `create` requires `--compose-path`. The panel API key
is never stored in the config or in chat: resolve `DOKPLOY_API_KEY` from the OpenBot
vault through `openbot.list_api_keys` first, then from the environment variable
when it is already set, and only otherwise through `openbot.request_api_key`
(the secure form saves it in the vault; a key pasted into chat is saved at once
with `openbot.save_api_key`). Pass it only in the environment of the command
that runs `hostctl.py`.

Exit codes: 0 done, 1 error or bad usage, 2 setup or vault key needed (run
`scripts/setup.py` or provide `DOKPLOY_API_KEY` through the secret flow).

## Inputs

Ask only for what changes the result:

| Input | Default | Notes |
| --- | --- | --- |
| display name | none | free text, 6 to 32 characters, spaces and Turkish letters are fine |
| project | config `project` | an existing Dokploy project |
| compose path | none, required | path of the compose file inside the template repository, for example `./hosts/<name>/docker/docker-compose.yml`; `create` exits 1 without touching the panel when it is missing |

Everything else has a working default from the config: the template repository,
branch, service name and container work folder. Do not ask about them. The
compose path is not a config value and has no default docker folder.

Two steps need the owner: minting the claim (an approval card appears) and,
if the host is meant to be used, a model provider on the host afterwards.

## Before anything

1. Resolve `DOKPLOY_API_KEY` through the standard secret flow. Call
   `openbot.list_api_keys`; when a saved key fits, read it from the returned
   path and quote that path in the environment of the single command that needs
   it. When the vault has none, use `DOKPLOY_API_KEY` from the environment when
   it is already set. When neither exists, call `openbot.request_api_key` with
   name `DOKPLOY_API_KEY` and a short title such as "Dokploy panel API key": the
   owner enters it in the secure form and OpenBot saves it in the vault. If a
   key is pasted into chat, call `openbot.save_api_key` at once and never repeat
   it. Never print the key, copy it into a file, or ask for it in plain chat
   prose.
2. The panel address comes from the config key `panel_url`, or `DOKPLOY_PANEL`
   in the environment when that is set. When the config is missing or
   incomplete, stop and run `python3 scripts/setup.py`.
3. Check the display name against the name rules below, and refuse early when it
   cannot work, before an app is created.
4. Know the compose path before the first call: the host's own docker folder in
   the template repository must exist and be pushed, for example
   `./hosts/<name>/docker/docker-compose.yml` rendered by the host's Docker
   template tooling. Never deploy a new host from a shared docker folder.
   `create` has no default path and fails with a usage error when
   `--compose-path` is missing.

## Procedure

Run from the folder that holds `scripts/`, with `DOKPLOY_API_KEY` set in the
environment for that single command:

```bash
python3 scripts/hostctl.py create --name "<display>" --compose-path "<path in template repo>"
```

1. **Create and deploy.** `create` adds the compose app from the given compose
   path, writes the git fields again (the panel drops them on create), deploys,
   and waits for `composeStatus: done`. It prints the composeId, app name,
   container and volume. Stop here if the status is `error`: read the deploy
   log, do not continue to the claim.
2. **Mint one claim.** Call `openbot.create_server_install_command` with the
   slug (not the display text), which shows the owner an approval card. A claim
   is a ticket in the owner's account: it does nothing until a host spends it,
   and it dies unused after about 15 minutes. Never save it, echo it, or put it
   in the panel environment.
3. **Register.** Feed the claim on standard input only, inline in the single
   command that spends it. Never save a claim file on this machine or in the
   repository; the script writes one short-lived copy inside the container and
   deletes it as soon as the login ends:

   ```bash
   python3 scripts/hostctl.py register --name "<display>" --claim-stdin
   ```

   `register` signs in as the slug, then applies the display name with
   `openbot name`, and proves both with `openbot status`. Success is
   `login exit=0`, then `Server: <display>` plus an account line that is not
   `signed out` in the `== after ==` block; the `== before ==` block still shows
   the signed-out state and is ignored.
4. **Verify from outside the host.** `python3 scripts/hostctl.py status --slug
   <slug>` prints the host's own view. Cross-check the account server list when
   the owner will look for the host there.
5. **Report** one row per fact: app, composeId, container state, volume, account,
   display name, and what was left running.

A host that is already signed in cannot be registered again: `login` refuses with
`signed_in`. Rename it instead of registering it.

## Names

| Name | Example | Rule |
| --- | --- | --- |
| display | `Ayşe Yılmaz` | free text, 6 to 32 characters, set with `openbot name` |
| app slug | `ayse-yilmaz` | lower case, Turkish letters folded, spaces to hyphens |
| login name | the slug | a valid public hostname, used once at sign-in |

A name shorter than 6 characters gets a numeric tail (`Osman` -> `Osman1`), longer
than 32 is refused rather than cut. Sign in with the slug and rename right after:
quoting a spaced name through a shell is the one step that silently loses words.

## How a command runs inside a host

The docker router has no exec. `docker.writeContainerFile` copies a file in,
`docker.readContainerFile` reads one back, and a Dokploy schedule starts the
process as `docker exec <container> <shell> -c <command>`. The schedule row keeps
its command in the panel database in plain text, so a claim never goes into it:
the command reads the claim from a file in the configured container work folder.

`scripts/container_ops.py` does this in order: delete a stale output file, create
the schedule (`enabled: false`), `runManually`, poll for the `== done ==` marker,
delete the schedule in a `finally`. The helper script, claim file and output
file live in the `container_work_dir` folder named in `references/host-paths.md`
and are removed as soon as the call ends. Container lookup makes one panel call
with the stored compose `appName` and `appType=docker-compose`, so it matches the
compose project label even when the rendered template sets a fixed
`openbot-<host>` container name. Read `references/panel-api.md` for the exact
calls and the failure paths.

## Fixing a host that already exists

```bash
python3 scripts/hostctl.py rename --name "<new display name>" --slug <slug>
```

The app slug, the hostname and the volume stay as they are; only the name the
account shows changes. A host name that the owner wants corrected later is this
one command, not a redeploy.

## Removing a host

Removal has two separate steps. **Logout** signs the host out of the OpenBot
account; `openbot logout` does not delete the account's server record, so the
owner removes the remaining entry in the app with **Remove server** under Server
settings. The Dokploy app, its container and its data stay where they are:

```bash
python3 scripts/hostctl.py logout --slug <slug>
```

**Delete** removes the compose app from Dokploy. Add `--logout` to sign out in
the same call, and `--delete-volumes` to also remove the compose volumes and the
data they hold. Without `--delete-volumes` the volume stays on disk:

```bash
python3 scripts/hostctl.py delete --slug <slug> --logout --delete-volumes
```

`logout` reads `openbot status` before and after `openbot logout` and succeeds
only when the host reports `Account: signed out`. `delete` verifies the panel
answers 404 for the compose app and no container remains; a stopped container
skips `--logout` with a note. Deleting an app or its volumes is irreversible:
the volume holds the host's data. The app name, slug and compose id all identify
the same app; pass `--name`, `--slug` or `--compose-id`.

## Limits and traps

- A fresh host has no model provider: it appears in the account and cannot answer
  until one is signed in. Say so instead of reporting a working teammate.
- `docker cp` writes files as root, so the file a command redirects into must be
  deleted, not emptied, between runs, or the container user cannot write it.
  `container_ops.exec_sync` already does this.
- `readContainerFile` and `deleteContainerFile` use `docker exec`, so they need a
  running container. `writeContainerFile` uses `docker cp`, so it also works on a
  stopped one.
- A redeploy recreates the container and wipes its writable layer. The
  persistent container volume and the account session survive.
- The template repository is shared, so a change under its template folder
  reaches a host only after that host's docker folder is rendered again and its
  app is redeployed. `create` takes the host's own compose path as a required
  argument; never point two apps at one compose file.

## Files

| File | Role |
| --- | --- |
| `config.example.json` | shape of the machine-local config and its defaults |
| `scripts/setup.py` | probes, asks the three setup questions and writes the config outside the skill |
| `scripts/config.py` | resolves the shared `openbot-config` root and reads `skills/openbot-host-on-dokploy/config.json` |
| `scripts/hostctl.py` | CLI: `create`, `register`, `status`, `rename`, `logout`, `delete` |
| `scripts/dokploy_api.py` | panel client, project/environment/provider resolution |
| `scripts/container_ops.py` | run a command inside a host container, read its output |
| `scripts/selftest.py` | offline checks for helper cleanup, argument quoting and container lookup |
| `scripts/register.sh` | runs inside the container: spends the claim, prints status |
| `references/panel-api.md` | endpoints in use, what is proven, failure paths |
| `references/host-paths.md` | the one container folder this skill writes into and its config key |

Python 3 standard library only.
