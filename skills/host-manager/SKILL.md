---
name: host-manager
description: "Takes a bare machine to a fleet-ready host and keeps it there from a tracked declaration: provision a machine from its host file, update what is declared, verify the machine against it, apply the difference. Use on a new host, after a machine drifts, when a host requirement changes, or when someone asks what is missing on this machine."
---

# Host manager

Outcome: the machine matches one declared state, or a report says exactly what
differs and which lane owns each fix.

## When to use

- A host is new and has to become ready for a fleet of agents.
- A machine drifted: a folder moved, a tool disappeared, a clone is stale.
- A requirement changed and the host has to catch up with it.
- Someone asks what this machine has, what it lacks, and what is odd about it.

When not to use:

- Agent profiles, notes, routines, retirement. Those belong to `agent-manager`.
- Project repositories, tags, deploys. Those belong to `repo-bootstrap`.
- Installing OpenBot itself or creating the first agent. A person does that.

## Procedure

Four commands. Nothing else, and no question inside any of them.

```bash
bin/hm provision  # build this machine from a tracked host file; then verify
bin/hm update     # refresh what is declared; only the clones are touched
bin/hm verify     # compare this host with the declared state; records the answer
bin/hm apply      # close the diff; a second run prints "no change"
```

0. Run `hm provision` on a machine that has no config yet. It reads the host
   file declared in a hosts repo, creates the declared paths, clones the declared
   repos, and writes a pointer, so every later command reads that tracked file
   instead of a local copy. It never overwrites a path that already exists, and
   it does not write the pointer when a step failed, because a half-built host
   must not claim to be declared. `hm hosts-check --repo <path>` validates every
   host file in that repo and names the field that is wrong.
1. Run `hm update` when the declared state may have moved: it pulls the
   configured clones and reports how far behind each one is. A failed clone exits
   1 and names itself, so a network fault never looks like drift.
2. Run `hm verify`. It prints three sections and exits 0 when no declared line
   differs. Every drift line carries the lane that owns the fix: `host` means
   `hm apply` closes it, `owner` means a person must act and the line says how.
   A line under `UNEXPECTED` is reported and does not change the exit code,
   because the declared state names nothing it could hold wrong. The host is not
   touched; the answer itself is appended to a history file, one JSON line per
   run (see `references/verbs.md`). `--no-record` skips that write.
3. Run `hm apply` to close the `host` lane. It creates missing folders, clones
   missing repositories, writes the config on a first run, and records the
   declared version this host now carries. It never installs system packages:
   those lines stay under `owner`.
4. Send what remains to the owner in one short paragraph. This is the only step
   that needs a model; `hm verify --json` carries every field it needs.

## Setup

A host has two possible sources, and the tracked one wins.

- **Tracked** — `hosts/<name>/host.json` in a hosts repo, which is what
  `hm provision` reads. The machine records the repo and the folder in
  `~/.config/openbot-skills/host-manager.host`, a two-line pointer, so a command
  can answer "which repo do I belong to" without an exported variable. Point the
  run elsewhere with `OPENBOT_HOSTS` and `OPENBOT_HOST`, or move the pointer with
  `OPENBOT_SKILLS_POINTER`.
- **Local** — `~/.config/openbot-skills/host-manager.json`, overridable with
  `OPENBOT_SKILLS_CONFIG`. `hm apply` writes it on a first run from what the probe
  found, and never writes it while a pointer exists. `config.example.json` shows every key, `references/state.md` explains
what goes in it and what must never go in it, `references/verbs.md` holds one
page per command, and `references/proof.md` carries the runs that back this
page.

## Independence

This skill stands alone and is meant to stay that way.

- No import, no read, no call into another skill's folder or config, in either
  direction. A helper it needs, it copies.
- Nothing is shared but words: a report may name the lane that owns a fix as
  plain text, and never opens that skill.
- Every command answers from the machine and this skill's own config alone, so
  it works on a host where it is the only skill installed.
- Features may move here from another skill over time. A move is a copy and then
  a delete, never two halves joined by shared code.

## What is declared

Tools, folders, free disk, the two counters, the dashboard surfaces, and how
fresh the last verify run has to be: all data in `state/declared.json`, so adding
a requirement changes no code. A card or page counts as a host fact, so `verify`
names the missing one and its exact title. A folder OpenBot creates for itself
under the agents root is declared with its reason, so it is not a stray one.

## Failure paths

- **No config** — `verify` uses the documented defaults, adds one drift line
  naming the missing file, writes nothing, exits 1.
- **The pointer names a host file that is gone** — one drift line names both the
  pointer and the missing file, and the fix is that file, not a local config.
- **`provision` finds no host folder** — the message lists the hosts the repo does
  declare, and nothing is created.
- **A declared repo cannot be cloned** — that line names the repo, the pointer
  stays unwritten, and the exit code is 1.
- **A tool is missing or too old** — reported under `owner` with the command that
  fixes it. `apply` does not install packages.
- **A clone cannot be fetched** — `update` exits 1 and names that clone, rather
  than reporting the host as behind.
- **A key the skill does not know** — listed under `UNEXPECTED` and ignored, so a
  typo never silently changes a check.
- **A path does not exist** — `apply` creates it; if the parent is missing too,
  the line says which config key to set instead of guessing a location.
- **The history cannot be written** — one line says so and the exit code stays as
  the checks gave it, because a lost record is not a wrong host.
- **A card was renamed** — reported as missing with the title that was declared.
  Titles are matched exactly, so a near miss never counts as a hit.
- **The config names `{me_folder}` and this copy runs outside the agents root** —
  `unverified` with that reason, never an empty folder name.
- **An agent-scoped repo is missing here** — `ok` naming the workspace that holds
  the clone, so agents that never touch it stay quiet.

## Done means

- `bin/hm verify --json` exits 0 and `counts.drift` is 0.
- Each run appends exactly one JSON line to the history, and the last line equals
  what `--json` printed plus `recorded_at` and `host`.
- A second `bin/hm apply` prints `no change` and exits with the same code
  `verify` would give.
- `python3 scripts/gate.py` prints `SHAPE OK`.
