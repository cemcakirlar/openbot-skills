---
name: host-manager
description: "Takes a bare machine to a fleet-ready host and keeps it there from a declared state: update what is declared, verify the machine against it, apply the difference, then register the finished host into a hosts repository as one file. Use on a new host, after a machine drifts, when a host requirement changes, or when a working host has to enter the fleet's record."
---

# Host manager

Outcome: the machine matches one declared state, or a report says what differs
and which lane owns each fix. A finished host can also write its own record into
a hosts repository, one file, when someone asks for it.

## When to use

- A host is new and has to become ready for a fleet of agents.
- A machine drifted: a folder moved, a tool disappeared, a clone is stale.
- A requirement changed and the host has to catch up with it.
- Someone asks what this machine has, what it lacks, and what is odd about it.
- A working host has to enter the fleet's record, so the next one starts from it.

When not to use: agent profiles (`agent-manager`), repositories and deploys
(`repo-bootstrap`), installing OpenBot itself, or editing a host file by hand.

## Procedure

Four commands, and no question inside any of them.

```bash
bin/hm update     # refresh what is declared; only the clones are touched
bin/hm verify     # compare this host with the declared state; records the answer
bin/hm apply      # close the diff; a second run prints "no change"
bin/hm register   # export this host into the hosts repository, one file
```

1. `hm update` pulls the configured clones and reports how far behind each one
   is; a failed clone exits 1 and names itself, so a network fault is not drift.
2. `hm verify` prints DECLARED, DRIFT and UNEXPECTED and exits 0 when nothing
   declared differs. Each drift line names its lane: `host` is closed by
   `hm apply`, `owner` is a person's act and the line carries the command. The
   host is untouched; the run is appended to a history file, and `--no-record`
   skips that write.
3. `hm apply` closes the `host` lane: missing folders, missing clones, the config
   on a first run, the declared version this host then carries. No packages.
4. Send what remains to the owner in one paragraph; `hm verify --json` has the fields.
5. `hm register` runs only when the owner asks, on a host that already verifies
   clean. It writes `hosts/<name>/host.json` from this host's config, checks it
   against the schema in the same clone, commits that one file, and pushes only
   with `--push`. The same config again prints `already registered, no change`;
   a differing file is shown as a diff and left alone until `--force`. It reads
   no other host's file and scans nothing.

## Setup

One source: `~/.config/openbot-skills/host-manager.json` (`%APPDATA%` on
Windows), overridable with `OPENBOT_SKILLS_CONFIG`. `hm apply` writes it on a
first run from the probe and never overwrites an existing file; `hm register`
remembers three bootstrap keys there (host slug, hosts clone, its remote), so a
second run needs no flags. `config.example.json` shows every key,
`references/state.md` says what belongs in it, `references/verbs.md` has one page
per command, and `references/proof.md` carries the runs behind this page.

Exit codes: 0 success, 1 drift, failed action or bad usage, 2 setup required
(an `ASK:` answer from `scripts/setup.py`, or `hm register` before `hm apply`
wrote the config).

## Independence

This skill stands alone and is meant to stay that way.

- No import, no read, no call into another skill's folder or config; a helper it
  needs, it copies, and only words are shared.
- `register` is the one command that touches a hosts repository: it writes this
  host's own file there and reads only that clone's schema, never another host's
  file, and nothing in the repository calls back into this skill.
- Every other command answers from the machine and this skill's config alone, so
  it works where this is the only skill installed.
- A feature that moves here is a copy and then a delete, never two halves joined
  by shared code.

## What is declared

Tools, folders, free disk, the two counters, the dashboard surfaces, and how
fresh the last verify run has to be: all data in `state/declared.json`, so adding
a requirement changes no code. A card or page counts as a host fact, so `verify`
names the missing one and its exact title. A folder OpenBot creates for itself
under the agents root is declared with its reason, so it is not a stray one.

## Failure paths

Every line says what differs and who owns it; `references/verbs.md` has the rest.

- **No config** — `verify` uses the defaults, adds one drift line naming the
  missing file, exits 1; `register` stops with exit 2 and names `hm apply`.
- **A tool is missing or too old** — under `owner` with the command that fixes
  it; `apply` installs no packages.
- **A clone cannot be fetched** — `update` exits 1 and names that clone.
- **A card was renamed, a key is unknown, a path is missing** — named, never guessed.
- **`{me_folder}` outside the agents root** — `unverified` with the reason, and
  an agent-scoped clone held elsewhere is `ok`.
- **No hosts repository** — `register` names the path and the two ways to fill
  it: clone there, or pass `--remote`.
- **A container hostname** — twelve hex characters is a container id, so `register`
  asks for `--name`.
- **A rejected push** — one rebase retry, then git's own line; the commit stays
  local and the exit is 1, so nobody reads it as published.

## Done means

- `bin/hm verify --json` exits 0 and `counts.drift` is 0.
- Each run appends exactly one JSON line to the history, and the last line equals
  what `--json` printed plus `recorded_at` and `host`.
- A second `bin/hm apply` prints `no change` and exits with the code `verify` gives.
- `bin/hm register` writes one file and commits it, a second run prints
  `already registered, no change`, and `--dry-run` writes nothing.
- `python3 scripts/gate.py` prints `SHAPE OK`.
