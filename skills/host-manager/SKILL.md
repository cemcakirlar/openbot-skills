---
name: host-manager
description: "Takes a bare machine to a fleet-ready host and keeps it there from a declared state: update, verify, apply the difference, carry standing directives, declare a host, render its docker folder, register the host as one file and keep its agents folder in a hosts repository. Use on a new host, after drift, or when a requirement changes."
---

# Host manager

Outcome: the machine matches one declared state, or a report says what differs and which lane
owns each fix. A finished host writes its one-file record, its docker build context and its
agents folder into the hosts repository.

## When to use

- A host is new and has to become fleet-ready, or a working host has to enter the fleet's record. The ordered first-clone steps are **First clone on an OpenBot host** in the repository README. `hm onboard` only prints four values for that section.
- A machine drifted (folder, tool, clone, directives file or chat store), a requirement changed, or someone asks what this machine has.

Not for: creating repositories or deploys, installing OpenBot, or editing a host file by hand.

## Procedure

Eight commands, and no question inside any of them. Flags, gates and exit codes for
every verb are in `references/verbs.md`; what each routine runs is under Routines below.

```bash
bin/hm update     # refresh what is declared; only the clones are touched
bin/hm verify     # compare this host with the declared state; records the answer
bin/hm apply      # close the diff; a second run prints "no change"
bin/hm register   # export this host into the hosts repository, one file
bin/hm agents sync|check  # copy this host's agent workspaces into hosts/<name>/agents
bin/hm prepare --host <name>  # declare a host that does not exist yet and render its docker folder
bin/hm docker render|check  # fill hosts/<name>/docker from templates/docker, or check its drift
bin/hm onboard --host <name>  # print the four values a new host needs; the steps are in the README
```

1. `hm update` then `hm verify`: verify prints DECLARED, DRIFT and UNEXPECTED, exits 0 when clean and 3 on drift. Each drift line names its lane: `host` is closed by `hm apply`; `owner` is tried by the agent when it needs no `sudo`, secret or decision (`references/owner-fixes.md`), then verified again. `--no-record` skips history.
2. `hm apply` closes the `host` lane: folders, clones, declared version, and the standing directives block where carrying it is safe. No packages. `hm apply --only directives` closes that group alone.
3. After `hm apply`, try the remaining owner fixes in `references/owner-fixes.md` and re-run `hm verify`; send only genuine blockers with the failing command.
4. `hm prepare --host <name>` declares a host before it exists: empty first-state hosts/<name>/host.json plus its rendered docker folder for a docker host, checked against the clone schema and committed once. `--push` opens or updates one pull request on `<host>/prepare` and does not push main. The host's own `hm register` confirms it.
5. `hm register` runs only when the owner asks, on a clean host: it exports this host's config into hosts/<name>/host.json, checks the clone schema, and commits that one file. `--push` opens or updates one pull request on `<host>/register` and does not push main. A differing file is shown as a diff until `--force`; it reads no other host's file.
6. `hm docker render --host <name>` fills hosts/<name>/docker for one docker host from templates/docker and commits it. `--push` opens or updates one pull request on `<host>/docker` and does not push main. `hm docker check` writes nothing and exits 3 on drift.
7. `hm agents sync` copies this host's agent workspaces into hosts/<name>/agents/<slug> (profile from the OpenBot store read-only, AGENTS.md, notes, lock file, avatar and workspace scripts) and commits that folder. `--push` opens or updates one pull request on `<host>/agents` and does not push main. `hm agents check` writes nothing and exits 3 on drift. It never touches host.json or docker.

## Setup

Run `python3 scripts/setup.py` once; it probes the two folders, the OpenBot data folder that holds `openbot.db` and the chat store, and writes `<Shared>/openbot-config/skills/host-manager/config.json`, keeping state, scratch work and the ownership manifest beside it. The probed OpenBot folder is saved as `paths.openbot_config` and `hm register` writes it into the host record; readers open the chat store, dashboard pages and avatars from that recorded path and fall back to the OS default when no record names one. Resolver order and overrides are in `references/state.md`; a missing root prints `ASK:` and exits 2, old per-user folders are never used, and every command exits 2 with the setup command when config is missing. Missing directives: answer with `--directives empty` or `--directives sample:<name>` from `samples/directives/` (`--list-samples` lists them). `--set key=<value>` sets a probe key; a missing or invalid `agent_email_pattern` prints `ASK:` and exits 2, answer with `--set agent_email_pattern='{agent}@{host}.<domain>'` to set the agent commit email form (`{agent}` and `{host}` are slugs); runtime defaults to `docker` on Linux, `native` elsewhere; `hm register` writes os and runtime. See `state.md`, `verbs.md`, `owner-fixes.md`, `dashboard.md`, `proof.md`; exit 0 ok, 1 error, 2 setup/answer, 3 drift.

## Independence

This skill calls one other skill: `repo-workspace-gate` checks an agent-scoped clone
before `apply` writes it; every other helper it copies. `register`, `agents` and
`docker` touch only the hosts repository clone; every other command answers from this machine alone.

## Standing directives

The active rules live on the host at `directives_path` (empty means
`<Shared>/openbot-config/host/directives.md`), never edited in this repo. Samples ship
under `samples/directives/`; setup copies only the owner's choice. `hm verify` compares
each workspace `AGENTS.md` block: `in-sync` is clean; one older block or a fresh
workspace with a clear role section is `host` lane closed by `hm apply`; a split or
broken boundary is `owner` lane. Format and fixes: `references/directives-schema.md`,
`references/owner-fixes.md`.

## Routines

Definitions ship in `references/routines/` (`directives-sync`, `dashboard-refresh`, `agents-sync`, `skill-configs-refresh`).
`scripts/routine_spec.py` renders their tool arguments, writes the workspace check launcher
and checks a saved `list_routines` answer against the specs. The launchers run
`scripts/directives_gate.py`, `scripts/dashboard_gate.py`, `scripts/agents_gate.py` and
`scripts/skill_configs_gate.py`; `scripts/verify_gate.py` is the wake gate the agent's
evening routine calls beside the mirror check. Every gate prints the `wakeAgent` decision
so an unchanged host costs no model turn. Run `--plan`, `--gate <slug> <workspace>`,
`--check-all <live.json>` or `--selftest`.

The `host-manager-agents-sync` routine runs daily at 08:45 Europe/Istanbul; its gate wakes the
agent only when the agents folder in the hosts clone differs, then the agent runs
`bin/hm agents sync --push` and reports the pull request in one line. It does not merge.

A new or rebuilt host also gets the `Skill config'leri` report page from
`scripts/skill_configs_page.py` and its `host-manager-skill-configs-refresh` routine. Both ship
in this skill; create the page once, link it to the routine, and install the
`host-manager-skill-configs-gate.sh` launcher with `routine_spec.py --gate skill-configs-refresh
<workspace>`. The routine runs daily at 08:40 Europe/Istanbul and wakes only when the stored
page is missing, outside the v1 template, or its fingerprint changed. Follow
`references/dashboard.md` for exact titles, icons, write rule and done checks.

## What is declared

Tools, folders, free disk, counters, standing directives, local OpenBot chat store and its
tables, the report page, and verify freshness: all in `state/declared.json`. The report page is
rendered from verify history by `scripts/dashboard.py` with the template in
`references/dashboard.md`; `verify` names a missing page by exact title and reports its
template and freshness as `dashboard.content`. Cards are not declared or checked. A folder
OpenBot creates under the agents root is declared with its reason. `references/state.md` holds
the layout standard: configured prefix (`agent-`), skills under `.agents/skills` and
`.claude/skills`, and the OpenBot store.

## Failure paths and done

Every line says what differs and who owns it; `references/verbs.md` has the rest. Done means:

- `bin/hm verify --json` exits 0 with `counts.drift` 0 and each run appends one history line
  equal to the payload plus `recorded_at` and `host`.
- A second `bin/hm apply` prints `no change`; a directives split or broken boundary stays
  `owner` lane and `apply` writes nothing there.
- `bin/hm register` repeats `already registered, no change`; `bin/hm prepare --host <name>`
  repeats `already prepared, no change`, and `hm docker check` is clean for the result.
- A second `bin/hm agents sync` prints `in sync: nothing to write or remove`; `hm agents check`
  is clean and the hosts folder stays unchanged.
- `python3 scripts/gate.py` prints `SHAPE OK`, `scripts/selftest.py` passes and
  `scripts/routine_spec.py --selftest` runs its cases.
