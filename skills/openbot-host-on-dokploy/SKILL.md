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

## Inputs

Ask only for what changes the result:

| Input | Default | Notes |
| --- | --- | --- |
| display name | none | free text, 6 to 32 characters, spaces and Turkish letters are fine |
| project | `Open Bot` | an existing Dokploy project |

Everything else has a working default: the template repository, branch, compose
path and service name. Do not ask about them.

Two steps need the owner: minting the claim (an approval card appears) and,
if the host is meant to be used, a model provider on the host afterwards.

## Before anything

1. Read the panel key from the vault path given by `openbot.list_api_keys`
   (`DOKPLOY_API_KEY`). Export it inside the command that needs it. Never print
   it, never paste it into a file or a message.
2. Panel address comes from `DOKPLOY_PANEL`, default `https://cakirlar.cloud`.
3. Check the display name against the name rules below, and refuse early when it
   cannot work, before an app is created.

## Procedure

Run from the folder that holds `scripts/`:

```bash
export DOKPLOY_API_KEY="$(cat '<vault path>')"
python3 scripts/hostctl.py create --name "<display>" --project "Open Bot"
```

1. **Create and deploy.** `create` adds the compose app, writes the git fields
   again (the panel drops them on create), deploys, and waits for
   `composeStatus: done`. It prints the composeId, app name, container and
   volume. Stop here if the status is `error`: read the deploy log, do not
   continue to the claim.
2. **Mint one claim.** Call `openbot.create_server_install_command` with the
   slug (not the display text), which shows the owner an approval card. A claim
   is a ticket in the owner's account: it does nothing until a host spends it,
   and it dies unused after about 15 minutes. Never save it, echo it, or put it
   in the panel environment.
3. **Register.** Feed the claim on standard input only, inline in the single
   command that spends it. Never create or keep a claim file:

   ```bash
   python3 scripts/hostctl.py register --name "<display>" --claim-stdin <<< "<claim>"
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
| display | `Necmi ve Yarrakları` | free text, 6 to 32 characters, set with `openbot name` |
| app slug | `necmi-ve-yarraklari` | lower case, Turkish letters folded, spaces to hyphens |
| login name | the slug | a valid public hostname, used once at sign-in |

A name shorter than 6 characters gets a numeric tail (`Osman` -> `Osman1`), longer
than 32 is refused rather than cut. Sign in with the slug and rename right after:
quoting a spaced name through a shell is the one step that silently loses words.

## How a command runs inside a host

The docker router has no exec. `docker.writeContainerFile` copies a file in,
`docker.readContainerFile` reads one back, and a Dokploy schedule starts the
process as `docker exec <container> <shell> -c <command>`. The schedule row keeps
its command in the panel database in plain text, so a claim never goes into it:
the command reads the claim from a file.

`scripts/container_ops.py` does this in order: delete a stale output file, create
the schedule (`enabled: false`), `runManually`, poll for the `== done ==` marker,
delete the schedule in a `finally`. Read `references/panel-api.md` for the exact
calls and the failure paths.

## Fixing a host that already exists

```bash
python3 scripts/hostctl.py rename --name "<new display name>" --slug <slug>
```

The app slug, the hostname and the volume stay as they are; only the name the
account shows changes. A host name that the owner wants corrected later is this
one command, not a redeploy.

## Limits and traps

- A fresh host has no model provider: it appears in the account and cannot answer
  until one is signed in. Say so instead of reporting a working teammate.
- `docker cp` writes files as root, so the file a command redirects into must be
  deleted, not emptied, between runs, or the container user cannot write it.
  `container_ops.exec_sync` already does this.
- `readContainerFile` and `deleteContainerFile` use `docker exec`, so they need a
  running container. `writeContainerFile` uses `docker cp`, so it also works on a
  stopped one.
- A redeploy recreates the container and wipes its writable layer. `/data` and
  the account session survive.
- One build context serves every host: changing the template repo changes the
  next deploy of every host in the project. Check who else is on that compose
  path before editing it.

## Files

| File | Role |
| --- | --- |
| `scripts/hostctl.py` | CLI: `create`, `register`, `status`, `rename` |
| `scripts/dokploy_api.py` | panel client, project/environment/provider resolution |
| `scripts/container_ops.py` | run a command inside a host container, read its output |
| `scripts/register.sh` | runs inside the container: spends the claim, prints status |
| `references/panel-api.md` | endpoints in use, what is proven, failure paths |

Python 3 standard library only.
