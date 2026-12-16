---
name: host-manager
description: "Takes a bare machine to a fleet-ready host and keeps it there from a declared state: update what is declared, verify the machine, apply the difference, carry standing directives into every agent workspace, declare a new host and render its docker folder, and register the host as one file in a hosts repository. Use on a new host, after drift, or when a requirement changes."
---

# Host manager

Outcome: the machine matches one declared state, or a report says what differs and which lane
owns each fix. A finished host writes its one-file record and its docker build context.

## When to use

- A host is new and has to become fleet-ready, or a working host has to enter the fleet's record.
- A machine drifted (folder, tool, clone, directives file or chat store), a requirement changed, or someone asks what this machine has.

Not for: agent profiles, creating repositories or deploys, installing OpenBot, or editing a host file by hand.

## Procedure

Six commands, and no question inside any of them.

```bash
bin/hm update     # refresh what is declared; only the clones are touched
bin/hm verify     # compare this host with the declared state; records the answer
bin/hm apply      # close the diff; a second run prints "no change"
bin/hm register   # export this host into the hosts repository, one file
bin/hm prepare --host <name>  # declare a host that does not exist yet and render its docker folder
bin/hm docker render|check  # fill hosts/<name>/docker/ from templates/docker/, or check its drift
```

1. `hm update` fetches the configured clones and reports how far behind each one
   is; a failed clone exits 1 and names itself, so a network fault is not drift.
2. `hm verify` prints DECLARED, DRIFT and UNEXPECTED, exits 0 when clean and 3
   on drift. Each drift line names its lane: `host` is closed by `hm apply`;
   `owner` is tried by the agent when it needs no `sudo`, secret or decision
   (`references/owner-fixes.md`), then verified again. `--no-record` skips history.
3. `hm apply` closes the `host` lane: folders, clones, declared version, and the
   standing directives block where carrying it is safe. No packages.
   `hm apply --only directives` closes that group alone.
4. After `hm apply`, try the remaining owner fixes in `references/owner-fixes.md`
   and re-run `hm verify`; send only genuine blockers with the failing command.
5. `hm prepare --host <name>` declares a host before it exists: it writes the empty first-state `hosts/<name>/host.json`, renders its docker folder from `templates/docker` for a docker host, checks the file against the clone's schema and commits once (`--push` sends it); flags and overrides are in `references/verbs.md`. The host's own `hm register` confirms the declaration once it is up.
6. `hm register` runs only when the owner asks, on a clean host: it exports this host's config into one `hosts/<name>/host.json`, checks it against the clone's schema, commits that one file and pushes only with `--push`. A differing file is shown as a diff until `--force`; it reads no other host's file.
7. `hm docker render --host <name>` fills the docker folder for one docker host from `templates/docker`, commits it and pushes only with `--push`; `hm docker check` writes nothing and exits 3 on drift.

## Setup

Run `python3 scripts/setup.py` once; it probes the two folders and OpenBot chat store,
writes `<Shared>/openbot-config/skills/host-manager/config.json`, and keeps state, scratch work and the ownership manifest beside it in that skill folder.
Resolver order and `--shared-root` / `OPENBOT_SKILLS_HOME` overrides are in `references/state.md`;
a missing root prints `ASK:` and exits 2, old per-user folders are never used, and every command
exits 2 with the setup command when config is missing. When directives are missing, setup prints
`ASK:` and exits 2: answer with `--directives empty` (`--scaffold` alias) or
`--directives sample:<name>` from `samples/directives/` (`--list-samples` lists them).
`--set key=<value>` sets a probe key; `runtime` defaults to `docker` on Linux, `native` elsewhere;
`--set runtime=...` overrides it; `hm register` writes `os` and `runtime`.
See `state.md`, `verbs.md`, `owner-fixes.md`, `dashboard.md`, `proof.md`; exit 0 ok, 1 error, 2 setup/answer, 3 drift.

## Independence

This skill stands alone: no import, read or call into another skill's folder or config;
a helper it needs, it copies. `register` and `docker` touch only the hosts
repository clone, and every other command answers from this machine alone.

## Standing directives

The active rules live on the host at `directives_path` (empty means
`<Shared>/openbot-config/host/directives.md`), never edited in this repo. Optional
samples ship under `samples/directives/`; setup copies only the owner's choice.
`hm verify` compares each workspace `AGENTS.md` block: `in-sync` is clean; one
older block or a fresh workspace with a clear role section is `host` lane closed
by `hm apply`; a split or broken boundary is `owner` lane. Format and fixes:
`references/directives-schema.md`, `references/owner-fixes.md`.

## Routines

Definitions ship in `references/routines/` (`directives-sync`, `dashboard-refresh`).
`scripts/routine_spec.py` renders their tool arguments, writes a workspace check
launcher, and checks a saved `list_routines` answer against the specs. The
launchers run `scripts/directives_gate.py` and `scripts/dashboard_gate.py`;
`scripts/verify_gate.py` is the wake gate the agent's evening routine calls
beside the mirror check. Every gate prints the `wakeAgent` decision so an
unchanged host costs no model turn.
Run `--plan`, `--gate <slug> <workspace>`, `--check-all <live.json>` or `--selftest`.

A new or rebuilt host also gets the `Skill config'leri` report page and its
`host-manager-skill-configs-refresh` routine. The page's generator, gate and
refresh definition live in the owning agent's workspace (`scripts/skill-configs-page.py`,
`scripts/skill_configs_gate.py`, `scripts/skill-configs-gate.sh`,
`scripts/skill-configs-dashboard.md` and `scripts/skill-configs-refresh.md`);
make sure those five files are present on the new host before creating the page.
The page is created once and linked to the routine, which runs daily at 08:40
Europe/Istanbul and wakes only when the stored page is missing, outside the v1
template, or its fingerprint changed. Follow `references/dashboard.md` for the
exact titles, icons, write rule and done checks.

## What is declared

Tools, folders, free disk, counters, standing directives, local OpenBot chat
store and its tables, the report page, and verify freshness: all data in
`state/declared.json`. The report page is rendered from verify history by
`scripts/dashboard.py` with the template in `references/dashboard.md`; `verify`
names a missing page by exact title and reports its template and freshness as
`dashboard.content`. Dashboard cards are not declared or checked. A folder OpenBot creates under the agents root is
declared with its reason. `references/state.md` holds the layout standard: configured
prefix (`agent-`), skills under `.agents/skills` and `.claude/skills`, and the OpenBot store.

## Failure paths and done

Every line says what differs and who owns it; `references/verbs.md` has the
rest. What must be true before saying done:

- `bin/hm verify --json` exits 0 with `counts.drift` 0, and each run appends one
  history line equal to the payload plus `recorded_at` and `host`.
- A second `bin/hm apply` prints `no change`; a directives split or broken
  boundary stays `owner` lane and `apply` writes nothing there.
- `bin/hm register` writes one file, repeats `already registered, no change`, and
  `--dry-run` writes nothing. `bin/hm prepare --host <name>` repeats
  `already prepared, no change`, writes `host.json` plus the rendered docker
  folder in one commit, and `hm docker check` is clean for the result.
- `python3 scripts/gate.py` prints `SHAPE OK`, `scripts/selftest.py` passes and `scripts/routine_spec.py --selftest` reads both shapes.
