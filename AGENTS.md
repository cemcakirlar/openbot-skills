# AGENTS

Rules for anyone, human or agent, adding a skill to this repository. Read it
before the first edit: `scripts/doctor.py` enforces the mechanical half, and the
other half is a judgement call this file describes.

A first clone on an OpenBot host that does not yet have host-manager's config
follows **First clone on an OpenBot host** in `README.md` before anything else.
An agent, or the main agent of a host, that has not worked in this repository
and wants to offer a skill it already runs follows **Offer a skill you already
run** in `README.md` before the first edit. Adding or editing a skill starts
with the rules below.

## Layout

- One skill per folder: `skills/<slug>/SKILL.md`.
- `<slug>` is kebab-case and equals `name` in the frontmatter, so the same
  folder installs in OpenBot and in the `npx skills` CLI.
- Frontmatter carries only OpenBot's supported keys: `name`, `description`, and
  optional `example-prompt`. Put state or warnings such as deprecation in the
  body, never in a custom frontmatter flag.
- No root `SKILL.md`. It shadows nested skills.
- Long command catalogs and reference tables go in the skill's `references/`,
  not in `SKILL.md`. Keep `SKILL.md` readable in one sitting.

## Portability

This repository is public and host-agnostic. Before a skill is committed:

- No absolute path from one machine. A path passes only when it is relative,
  starts with `~`, or reaches the machine through an environment variable or a
  key declared in `config.example.json`. Anything else fails, and `/tmp` or a
  per-user config/state/temp folder fails too: scratch work goes under the
  shared `openbot-config/skills/<slug>/temp/` root through a skill script, never
  the operating system temp folder.
- No command that only one operating system has: no `TZ=`, `chmod +x`,
  `bash x.sh`, `export NAME=`, `setsid` or `nohup`. Put the work in `scripts/`
  behind `platform.system()`, or write the sentence so it names the platform
  and the alternative.
- A host mount is named in exactly one place, `references/host-paths.md`, one
  `allow <prefix>  key <CONFIG_KEY>  why <one clause>` line per mount, and the
  key must exist in `config.example.json`. An allowance with no live key is the
  old blocklist with better manners.
- No host name, user name, internal repository name, agent id or chat id in
  the procedure. Those are values, not text.
- No credentials, tokens, cookies, `.env` files or exports of a database.
- Personal examples are fine when anonymized. A lesson keeps its value without
  the name of the project it came from.

## Independence

- A skill stands alone: no import, read or call into another skill's folder or
  config. If a helper is needed, copy it; share words, not code.
- Avoid naming another skill in a procedure when plain words describe the
  boundary. A named reference is documentation, never a dependency or a required
  install.
- Designed exceptions to the folder rule, each part of the skill's own job:
  `uninstall-managed-skill` reads every skill's data folder and manifest under
  the shared config root to list or remove one; `hindsight-setup` installs and
  enrolls `hindsight-memory` before its onboarding is done;
  `dokploy-postgres-setup` assumes panel access configured by
  `dokploy-panel-access` and calls its shipped panel client instead of keeping
  a second config, key flow or client; `host-manager` calls the workspace gate
  shipped by `repo-workspace-gate` before cloning an agent-scoped repository;
  and `host/directives.md` is written by `host-manager` and read by
  `agent-manager` as the target of a promotion proposal. No other skill reads
  another skill's folder or config.

## Setup contract

If a skill needs a machine-local value, ship `config.example.json` and
`scripts/setup.py`, and add a `Setup` section to `SKILL.md`:

- Setup probes first, asks second, at most three questions.
- Every config, state and scratch file lives under the shared OpenBot config
  tree `<Shared>/openbot-config/` in the skill's own folder:
  `skills/<slug>/config.json`, `skills/<slug>/state/`,
  `skills/<slug>/temp/<run>/`. Host-wide files shared by every skill live under
  `host/` (for example `host/directives.md`); a skill never owns or deletes
  anything under `host/`. Setup also writes `skills/<slug>/manifest.json`: the
  ownership record (`schema_version`, `slug`, `registered_at`, `owned` paths
  inside the skill folder, `shared_refs`, `routine_patterns`) that lets the
  management skill uninstall the skill without guessing even after its files
  are gone. The root resolves from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`,
  `OPENBOT_HOME`, walking up to an OpenBot root with `Agents` and `Shared`, then
  `~/OpenBot/Shared/openbot-config` when it exists. An ambiguous or missing root
  prints `ASK:` and waits for `--shared-root <Shared path>`, exit `2`.
  `OPENBOT_SKILLS_CONFIG` and `OPENBOT_SKILLS_STATE` are explicit
  test/maintenance overrides only. Never keep a legacy per-user folder or the
  retired flat `config/<slug>.json` layout as a fallback, and never write a
  config inside the skill folder, so an update cannot erase it and deleting
  `<Shared>/openbot-config/` removes every trace the skill owns.
- The skill reads its config on every run and stops with a clear message when a
  value is missing. It never guesses a path, a port or a time.
- Shared exit codes: `0` success; `1` general error or bad usage; `2` setup
  required (missing or incomplete config, a missing vault credential, or an
  `ASK:` answer needed) with the setup command printed; `3` and above only where
  the script documents its own non-error result, such as drift found by a check.
  A routine gate prints its `wakeAgent` decision and exits `0`.

## Secrets

A secret key is never a config value, a repository file or a chat message. Every
skill uses the same lookup order and names the variable in uppercase:

1. Ask the OpenBot Vault through `openbot.list_api_keys`; when a saved key exists,
   quote its returned file path only in the environment of the single command
   that needs it.
2. When the Vault has no matching key, use the same-named environment variable
   already set on the host.
3. When neither exists, call `openbot.request_api_key` with the variable name and
   a short title so the owner enters the value in the secure form and OpenBot
   saves it in the Vault. If the owner pastes a key into chat, call
   `openbot.save_api_key` at once and never repeat it.
4. Never ask for a secret in plain chat prose, print it, copy it into a file or
   pass it as a command argument. A script that needs a key reads the environment
   and exits `2` with the secure next step when it is missing.

## Before you push

- Start from `python3 scripts/new_skill.py`, so the folder shape is not retyped.
- `python3 scripts/doctor.py` passes, with the isolated setup run.
- The skill was run at least once on a real machine after the last edit, and the
  result is written in the pull request.
- The catalog row in `README.md` names the skill and says whether it needs setup.
- A released change is noted in `CHANGELOG.md`. At a version boundary, close the `[Unreleased]` section under a dated `[MAJOR.MINOR.PATCH]` heading, leave `Nothing yet.` under `[Unreleased]`, and update the current version in `README.md`. Versions live in the changelog only; no git tag or GitHub release is created.

## What the gate cannot see

`doctor.py` checks shape and behaviour that can be observed: names, paths,
secrets, syntax, the setup contract, and whether a setup run writes inside its
own folder. It cannot judge the rest, so a reader decides:

- whether the procedure is complete and ordered
- whether a skill needs no setup step at all, or invents one to look thorough
- whether a lesson lost its meaning while the identifying detail was removed
- whether two skills now do the same job under different names

## Do not

- Do not copy an installed skill back into this repository. The installed copy
  is an artifact; edits happen here and are installed again.
- Do not keep two versions of one procedure under different names. If a host
  needs a variant, that is a config value or a fork, not a second skill. The one
  temporary exception is a marked deprecation handoff: the old folder stays
  readable with the deprecation marker only until the successor's first real
  run, then it is removed.
