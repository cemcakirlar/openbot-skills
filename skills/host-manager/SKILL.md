---
name: host-manager
description: "Takes a bare machine to a fleet-ready host and keeps it there from a declared state: update what is declared, verify the machine, apply the difference, carry the owner's standing directives into every agent workspace, then register the host into a hosts repository as one file. Use on a new host, after drift, when a host requirement changes, or when a host enters the fleet's record."
---

# Host manager

Outcome: the machine matches one declared state, or a report says what differs
and which lane owns each fix. A finished host can also write its own record into
a hosts repository, one file, when someone asks for it.

## When to use

- A host is new and has to become ready for a fleet of agents; a working host
  has to enter the fleet's record.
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

Run `python3 scripts/setup.py` once; it probes the two folders and the local
OpenBot chat store, and writes `~/.config/openbot-skills/host-manager.json`
(`%APPDATA%` on Windows), overridable with `OPENBOT_SKILLS_CONFIG`. Every command
stops with exit 2 and the setup command when that file is missing. `--set
key=<path>` answers a probe, `--scaffold` writes an empty directives skeleton
from `references/directives-schema.md`, and `hm register` remembers three
bootstrap keys. `config.example.json` shows every key, `references/state.md`
what belongs, `references/verbs.md` every command and `references/proof.md` the
runs. Exit codes: 0 success, 1 error or bad usage, 2 setup required, 3 drift.

## Independence

This skill stands alone: no import, no read, no call into another skill's folder
or config; a helper it needs, it copies, and only words are shared. `register`
writes this host's own file into a hosts repository and reads only that clone's
schema, never another host's file. Every other command answers from the machine
and this skill's config alone. A feature that moves here is a copy, then a delete.

## Standing directives

The owner's rules for every teammate live in one file at `directives_path`
(`~/.config/openbot-skills/directives.md` by default), never in this repository.
`hm verify` compares each workspace `AGENTS.md` block with that file: `in-sync`
is clean; one identical older block, or a fresh workspace with a clear role
section, is `host` lane and `hm apply` carries the block; a split fleet or a
broken boundary is `owner` lane and no command rewrites it. The format is in
`references/directives-schema.md`; the config keys are in `references/state.md`.

## Routines

Definitions ship in `references/routines/` (`directives-sync`, `verify`).
`scripts/routine_spec.py` renders their tool arguments, writes a workspace check
launcher, and checks a saved `list_routines` answer against the specs. The
launchers run `scripts/directives_gate.py` and `scripts/verify_gate.py`, which
print the `wakeAgent` decision so an unchanged host costs no model turn. Run
`scripts/routine_spec.py --plan`, `--gate <slug> <workspace>`, `--check-all
<live.json>` or `--selftest`.

## What is declared

Tools, folders, free disk, the two counters, the standing directives, the local
OpenBot chat store and its expected tables, the dashboard surfaces, and verify
freshness: all data in `state/declared.json`, so adding a requirement changes no
code. A card or page counts as a host fact, so `verify` names the missing one and
its exact title. A folder OpenBot creates under the agents root is declared with
its reason. `references/state.md` holds the layout standard: the configured
prefix (`agent-` by default), skills under `.agents/skills` and `.claude/skills`,
and OpenBot's own store under its config folder.

## Failure paths and done

Every line says what differs and who owns it; `references/verbs.md` has the
rest. What must be true before saying done:

- `bin/hm verify --json` exits 0 with `counts.drift` 0, and each run appends one
  history line equal to the payload plus `recorded_at` and `host`.
- A second `bin/hm apply` prints `no change`; a directives split or broken
  boundary stays `owner` lane and `apply` writes nothing there.
- `bin/hm register` writes one file, repeats `already registered, no change`, and
  `--dry-run` writes nothing.
- `python3 scripts/gate.py` prints `SHAPE OK`, `scripts/selftest.py` passes and
  `scripts/routine_spec.py --selftest` reads both shapes.
