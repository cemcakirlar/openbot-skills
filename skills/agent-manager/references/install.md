# Install and routine operations

This page holds the setup probes, the fresh-host sequence, the routine catalog
and the exact commands behind `routine_spec.py`. `SKILL.md` keeps the when and
the one-line purpose; this file keeps the steps.

## Setup probes

`scripts/setup.py` probes the machine before it asks anything:

- `OPENBOT_AGENTS_ROOT`, then the configured value, then the usual per-OS
  folders, then a scan for a folder whose children start with `agent-` and carry
  `AGENTS.md`. One candidate means it writes the config and moves on.
- The chat store for the transcript healthcheck is probed in `OPENBOT_DB`, then
  the configured `host_record` (its host record's `paths.openbot_config` plus
  `/openbot.db`), then the configured path and the usual `openbot.db` locations,
  and opened read-only to prove the expected tables exist. `--host-record PATH`
  names this host's `host.json` explicitly; when it is omitted, setup records it
  only when exactly one record in `<Shared>/openbot-hosts/hosts/*/host.json`
  names the same OpenBot folder. `OPENBOT_CONFIG_DIR` overrides the folder for
  one run. When no store works, one question asks for `--db <path>`.
- Zero or several agents-root candidates print an `ASK:` line. Put that one
  question to the owner, then rerun with `--agents-root <path>`. Never invent a
  path.
- Config lives in `<Shared>/openbot-config/skills/agent-manager/config.json` and
  carries optional `host_record` beside `chat_db_path`; with no record or
  matching folder the previous configured-path behavior is unchanged. It lives outside
  the skill folder, so a new revision never erases it and deleting the
  `openbot-config` root leaves no skill trace behind. State, scratch work and
  the ownership manifest sit beside it in that skill folder (`state/`, `temp/`,
  `manifest.json`). The root resolves from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`,
  `OPENBOT_HOME`, walking up to an OpenBot root with `Agents` and `Shared`, then
  `~/OpenBot/Shared/openbot-config` when it exists. An ambiguous or missing root
  prints `ASK:` and waits for `--shared-root <Shared path>`. Tests and
  maintenance can override the config file with `OPENBOT_SKILLS_CONFIG` and the
  state folder with `OPENBOT_SKILLS_STATE`; old per-user config folders are
  never read or written.

Exit codes: 0 configured, 2 setup needs an answer from the owner, 1 error or
bad usage.

The run ends by reading the install back, so "configured" is never the only
evidence:

```
state: workspaces: 6, with notes 6, with a role section 6
state: chat store: <path to openbot.db>
state: routines: 3 spec(s) to install from references/routines/
```

## A fresh host, in order

An agent that installs this skill on a new machine finishes the whole job, and
asks the owner at most one question.

1. `python3 scripts/setup.py`, or `--agents-root <path>` / `--db <path>` when it
   prints `ASK:`. The `state:` lines say what is still missing.
2. `scripts/workspace.py "<workspace>" "<Name>"` for every workspace that has no
   role section or notes file yet.
3. `python3 scripts/routine_spec.py --plan`, then install each routine: call
   `list_routines` first, `create_routine` for a name that is absent,
   `update_routine` for one that is present, using the printed arguments as they
   are.
4. `python3 scripts/routine_spec.py --gate <slug> "<workspace>"` for each spec, and
   run the written launcher once so it stores its first fingerprint.
5. Save the `list_routines` answer and run
   `python3 scripts/routine_spec.py --check-all <file>`. Exit 0 is the only
   finished state; exit 3 names the routine that is missing or drifted.

## Routine catalog

| Spec | Routine | What it does | Gate wakes when |
| --- | --- | --- | --- |
| `notes-promotion` | `agent-manager-notes-promotion` | weekly read of every note, proposes what to promote | a note, an `AGENTS.md` or the directives file changed |
| `fleet-audit` | `agent-manager-fleet-audit` | drift pass over agent files and the live fleet, five checks including routine health | a file, the skill list or a routine definition changed, or the last pass is 14 days old |
| `transcript-healthcheck` | `agent-manager-transcript-healthcheck` | weekdays read of recent agent chats, proposes skills, agents or routines from repeated friction | the chat store has new messages or a new newest timestamp |

## Commands

```bash
python3 scripts/routine_spec.py --list
python3 scripts/routine_spec.py --plan
python3 scripts/routine_spec.py --plan --json
python3 scripts/routine_spec.py --print notes-promotion
python3 scripts/routine_spec.py --print notes-promotion --json
python3 scripts/routine_spec.py --gate notes-promotion <workspace>
python3 scripts/routine_spec.py --verify notes-promotion <live.json>
python3 scripts/routine_spec.py --check-all <live.json>
python3 scripts/routine_spec.py --selftest
python3 scripts/gates_selftest.py
```

`--plan` is the whole install in one read: every spec, its schedule and its gate.
`--check-all` is the whole check in one read: every spec against one saved
`list_routines` answer, in both directions, so a routine that is missing and a
`agent-manager-*` routine that no spec describes both fail. `--selftest` reads
both JSON shapes for every spec without needing a live routine.
`gates_selftest.py` builds a throwaway two-workspace fleet and chat store and
proves every gate branch, including a stale pass and a missing chat store.

## Install order

Install order, once per host, for the agent that runs fleet upkeep:

1. `--print` fills this host's skill folder into the spec path and renders the
   routine's short instruction. Nothing in the output needs editing, so two
   installs of the same revision differ only where the host differs.
2. Call `list_routines` for that agent first. A routine with the spec's name is an
   update, not a second routine: pass the same fields to `update_routine`.
3. `create_routine` with the printed object. `runIn: thread` keeps a routine
   report out of the owner's chat until they open the thread.
4. `--gate <workspace>` writes the check script into that workspace's `scripts`
   folder. It launches the gate script the spec names, so one folder holds one
   launcher per routine. Run it once: the first run stores the fingerprint.
5. Save the `list_routines` result to a file and run `--check-all`. Exit 0 means
   every spec is live as written. Exit 3 names each field that drifted, each spec
   with no live routine, and each `agent-manager-*` routine with no spec.
   `--verify <slug>` does the same for one routine; `--selftest` proves the reader
   on both shapes, a saved create result and a `list_routines` result, without
   needing a live routine at all.

## Gates

The check script is what makes a standing routine cheap. OpenBot runs it before
each scheduled run and skips the turn when its last line is `{"wakeAgent": false}`.
Each gate reads the same fleet: the notes gate fingerprints every note, every
`AGENTS.md` and the owner's directives file (the promotion target); the fleet
gate adds the installed skill names, the routine definitions (name, instruction,
active state, schedule and webhook) and a 14-day age limit, because a profile or
model changes in the app and leaves every file untouched; the transcript gate
fingerprints the chat store's message count and newest timestamp, so an unchanged
chat costs no turn.

Renaming an older routine is one `update_routine` call with `name`: the id,
schedule and run history stay, only the label moves.
