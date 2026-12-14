---
name: host-manager
description: "Takes a bare machine to a fleet-ready host and keeps it there from a declared state: update what is declared, verify the machine, apply the difference, carry the owner's standing directives into every agent workspace, then register the host into a hosts repository as one file. Use on a new host, after drift, when a host requirement changes, or when a host enters the fleet's record."
---

# Host manager

Outcome: the machine matches one declared state, or a report says what differs
and which lane owns each fix. A finished host can also write its own record into
a hosts repository, one file, when someone asks for it.

## When to use

- A host is new and has to become fleet-ready; a working host has to enter the fleet's record.
- A machine drifted (a folder, tool, clone, directives file or OpenBot chat
  store), a requirement changed, or someone asks what this machine has.

When not to use: agent profiles, creating repositories or deploys, installing
OpenBot itself, or editing a host file by hand.

## Procedure

Four commands, and no question inside any of them.

```bash
bin/hm update     # refresh what is declared; only the clones are touched
bin/hm verify     # compare this host with the declared state; records the answer
bin/hm apply      # close the diff; a second run prints "no change"
bin/hm register   # export this host into the hosts repository, one file
```

1. `hm update` fetches the configured clones and reports how far behind each one
   is; a failed clone exits 1 and names itself, so a network fault is not drift.
2. `hm verify` prints DECLARED, DRIFT and UNEXPECTED, exits 0 when clean and 3
   on drift. Each drift line names its lane: `host` is closed by `hm apply`,
   `owner` is a person's act with the command. The run is recorded unless `--no-record`.
3. `hm apply` closes the `host` lane: folders, clones, declared version, and the
   standing directives block where carrying it is safe. No packages.
   `hm apply --only directives` closes that group alone.
4. Send what remains to the owner in one paragraph; `hm verify --json` has the fields.
5. `hm register` runs only when the owner asks, on a clean host: it writes
   `hosts/<name>/host.json` from this host's config, checks it against the clone's
   schema, commits one file, and pushes only with `--push`. A differing file is
   shown as a diff until `--force`; it reads no other host's file.

## Setup

Run `python3 scripts/setup.py` once; it probes the two folders and local OpenBot
chat store and writes `<Shared>/openbot-config/config/host-manager.json`. State,
history and gate fingerprints live under the same root's `state` folder. The
root resolver order and `--shared-root` / `OPENBOT_SKILLS_HOME` overrides are in
`references/state.md`; a missing or ambiguous root prints `ASK:` and exits 2,
and old per-user folders are never read or written. Every command exits 2 with
the setup command when config is missing. `--set key=<value>` sets a probe or
dashboard key, `--scaffold` writes the directives skeleton from
`references/directives-schema.md`, and `hm register` remembers bootstrap keys.
`config.example.json` lists keys; `references/state.md`, `verbs.md`,
`dashboard.md` and `proof.md` hold the rest. Exit codes: 0 success; 1 error or bad usage; 2 setup required; 3 drift.

## Independence

This skill stands alone: no import, read or call into another skill's folder or
config; a helper it needs, it copies. `register` writes this host's own file
into a hosts repository and reads only that clone's schema, never another host's
file. Every other command answers from the machine and this config alone.

## Standing directives

The owner's rules live in one file at `directives_path` (empty means
`<Shared>/openbot-config/directives.md`), never in this repository. `hm verify`
compares each workspace `AGENTS.md` block: `in-sync` is clean; one older block or
a fresh workspace with a clear role section is `host` lane closed by `hm apply`;
a split or broken boundary is `owner` lane and no command rewrites it.
Format in `references/directives-schema.md`.

## Routines

Definitions ship in `references/routines/` (`directives-sync`, `verify`,
`dashboard-refresh`). `scripts/routine_spec.py` renders their tool arguments,
writes a workspace check launcher, and checks a saved `list_routines` answer
against the specs. The launchers run `scripts/directives_gate.py`,
`scripts/verify_gate.py` and `scripts/dashboard_gate.py`, which print the
`wakeAgent` decision so an unchanged host costs no model turn. Run
`scripts/routine_spec.py --plan`, `--gate <slug> <workspace>`, `--check-all
<live.json>` or `--selftest`.

## What is declared

Tools, folders, free disk, counters, standing directives, local OpenBot chat
store and its tables, dashboard surfaces, and verify freshness: all data in
`state/declared.json`. Cards and report page are rendered from verify history by
`scripts/dashboard.py` with the template in `references/dashboard.md`; `verify`
names a missing surface by exact title and reports template and page freshness
as `dashboard.content`. A folder OpenBot creates under the agents root is
declared with its reason. `references/state.md` holds the layout standard:
configured prefix (`agent-`), skills under `.agents/skills` and `.claude/skills`,
and OpenBot's store under its config folder.

## Failure paths and done

Every line says what differs and who owns it; `references/verbs.md` has the
rest. What must be true before saying done:

- `bin/hm verify --json` exits 0 with `counts.drift` 0, and each run appends one
  history line equal to the payload plus `recorded_at` and `host`.
- A second `bin/hm apply` prints `no change`; a directives split or broken
  boundary stays `owner` lane and `apply` writes nothing there.
- `bin/hm register` writes one file, repeats `already registered, no change`, and
  `--dry-run` writes nothing.
- `python3 scripts/gate.py` prints `SHAPE OK`, `scripts/selftest.py` passes and `scripts/routine_spec.py --selftest` reads both shapes.
