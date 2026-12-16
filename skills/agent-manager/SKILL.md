---
name: agent-manager
description: "Run the teammate fleet: create a new OpenBot teammate from a brief, then audit, update, promote notes, review recent agent chats for user friction, check routine health and cost, install the routines this skill owns and retire existing ones. Use when the owner asks for a new agent or a specialist, when a fleet checkup, routine healthcheck or transcript healthcheck is due, when an agent's profile, skills or routines must change, or when an agent is retired."
---

# Agent manager

Outcome: a teammate that sits in the sidebar with one job and a voice of its own,
or an existing teammate whose profile, rules and notes now agree with each other.
Every change is read back from the live state before it is reported as done.

## When to use

- The owner asks for a new teammate, a specialist, or a whole team.
- A fleet checkup is due: who exists, what each one owns, where the shape drifted.
- A transcript healthcheck is due, or the owner asks what to automate next from
  recurring friction in recent agent chats.
- An existing teammate needs a profile edit, a model, skills, a routine, or a folder.
- A teammate is retired and its work has to land somewhere first.

When not to use:

- A one-off task that a routine or a single request covers. Do not create an agent for it.

## Setup

Run once per machine, right after install.

```bash
python3 scripts/setup.py
```

The script probes the machine before it asks anything:

- `OPENBOT_AGENTS_ROOT`, then the configured value, then the usual per-OS
  folders, then a scan for a folder whose children start with `agent-` and carry
  `AGENTS.md`. One candidate means it writes the config and moves on.
- The chat store for the transcript healthcheck is probed in `OPENBOT_DB`, the
  configured path, then the usual `openbot.db` locations, and opened read-only
  to prove the expected tables exist. When none works, one question asks for
  `--db <path>`.
- Zero or several agents-root candidates print an `ASK:` line. Put that one
  question to the owner, then rerun with `--agents-root <path>`. Never invent a
  path.
- Config lives in `<Shared>/openbot-config/skills/agent-manager/config.json`, outside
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

### A fresh host, in order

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

The shared standing directives block is host policy: the machine's host checks
write it into each workspace and verify it agrees across the fleet. This skill
never edits that block or the directives file.


## What lives where

One rule, one home. This table decides where an edit belongs.

| Layer | Location | Holds | Written by |
| --- | --- | --- | --- |
| Default | inside this skill | the procedure, the schemas, the checks | this repository |
| Host | the config file; the directives file and its block belong to the host's own checks | agent folder, chat store path | the owner, once per machine |
| Agent | the agent's own workspace | `# Role Specifics` in `AGENTS.md`, `_my_agent_notes.md` | the agent, reviewed by this skill |

Consequences:

- Never put host text into the skill, and never commit the directives file.
- The standing directives block is host policy, not a teammate fact; this skill
  neither writes it nor refreshes it.
- Never copy an agent's role section into another agent's workspace.
- When a fact is true for every teammate, it belongs in the directives file once,
  not in six workspaces.

## The four fields

1. **One job.** One sentence. What the agent does every time it wakes.
2. **Anti-jobs.** What it never does, even when asked. The adjacent work goes to
   another agent.
3. **Voice.** A few specific words. Match the owner or a named character. Never a
   generic assistant.
4. **Wake.** On-demand chat, a standing routine, or both. Quiet when there is
   nothing to report.

The name is short. The profile `description` carries all four and is capped at
2,000 characters.

## Create

1. **Intake.** Ask only what no experiment can settle: the one job, a name or
   voice if the owner cares, on-demand versus routine, who it talks to. Skip
   anything already answered. Never ask "should I create it" once the job is clear.
2. **Copy what already works.** Call `list_agents`, then `read_agent` on a working
   sibling before asking about tools, skills or model. Check the fleet first: if a
   current agent already covers the job, improve that one instead of adding a twin.
3. **Write the profile.** Follow `references/profile-schema.md`. Coding agents
   get the `pstack poteto-mode` bar only when those skills are actually installed;
   a quality bar is a bar, not a standing instruction. Non-coding agents name the
   concrete service, inbox or channel, never "use whatever tools you have".
4. **Create it.** Call `create_agent` with name, title, description, and any
   folder the work needs. Reversible details such as a colour: pick one, say
   which, keep moving.
5. **Read the live profile back** with `read_agent`. The create result is not
   evidence. Compare name, title and description to what you wrote.
6. **Prepare the workspace files** for the new teammate:

   ```bash
   python3 scripts/workspace.py "<workspace>" "<Name>"
   ```

   It writes the `# Role Specifics: <Name>` section in `AGENTS.md` (or appends
   it to an existing file), creates `_my_agent_notes.md` from the template, and
   exits 3 when the workspace holds a character sheet. Idempotent. It never
   touches the standing directives block; the machine's host apply step adds
   that block above the role section afterward and its verify proves the fleet
   agrees.
7. **Give the first task:** the new agent fills its own `_my_agent_notes.md` from
   what it learns, following the four sections and the limits in
   `references/profile-schema.md`.
8. **A standing routine,** when the job needs one: call `create_routine` with the
   new agent's id, a concrete name, an instruction to stay quiet when there is
   nothing to report, and the coarsest useful schedule. Confirm it with
   `list_routines` for that agent. The name carries the skill that owns it, as in
   `agent-manager-notes-promotion`; see Routines.
9. **Report:** name, the one-job line, and that the owner can delete the agent in
   the app.

## Audit

```bash
python3 scripts/audit.py <agents-root>
python3 scripts/audit.py <agents-root> --check   # exit 3 on drift
```

The table lists each workspace: name, role bullets, note bullets and note
problems. Machine-wide facts such as installed skill copies, workspace folders
and whether the standing directives block agrees are reported by the host's own
verify, not repeated here. What the script cannot see, ask the live fleet for:

- `list_agents` for status, queue and model.
- `read_agent` for skills, routines, model, folders and browser profile.
- `list_routines` when a routine's schedule matters.

A healthy fleet has a role section and notes in every workspace, no note
problem, and a job per agent that no second agent repeats. Report drift as
findings, largest first, and propose the fix instead of rewriting six files
quietly.

## Transcript healthcheck

Review recent chats of local agents for user friction and propose a skill, agent
or routine only where corrections repeat. Read
`references/transcript-healthcheck.md` for the full window rule, collector,
judgement list and report shape.

```bash
python3 scripts/fleet_window.py --since 2026-12-09T04:44 --chars 200
```

- Read the local chat store instead of messaging agents: a message lands in a
  teammate's main chat, costs a turn, and shows up in the owner's chat.
- Exit 1 means a bad argument or unknown agent id. Exit 2 means the chat store
  is missing or not configured: rerun setup with `--db <path>`. Exit 3 means no
  agent wrote in the window: report the silent list and stop.
- Keep a proposal ledger in the auditing agent's workspace at
  `reports/transcript-healthcheck-ledger.md`. Check every open row against the
  live file or setting; report rows whose state changed (`open` -> `partial` or
  `closed`) with proof. Open the target artifact before proposing, so a fix that
  already landed is reported as closed instead of proposed again.
- Report a capsule of at most five bullets, then a table of changed rows and
  new proposals with columns `# | Opened | Tag | Proposal | How to fix | State |
  Proof`. Row numbers are stable ledger ids and `Opened` is the date first
  proposed. `How to fix` is a generalized recommendation for the class of
  friction, naming the rule or mechanism and where it lands, not a patch for
  the quoted line alone. Each new proposal carries the quote and approximate
  time. When a routine run finds nothing to propose and no earlier proposal
  changed state, call `openbot.routine_no_update` and send no message.
- Save the time with `remember` as "agent chat healthcheck: last reply at
  <time>" after the report, and offer to implement only after the owner picks.

## Routine healthcheck

The weekly fleet audit runs this check, and the owner can ask for it on demand:
is any standing routine too frequent, noisy or stale? It reads the local OpenBot
store read-only and reports what to change without touching a routine.

```bash
python3 scripts/routine_health.py --check
python3 scripts/routine_health.py --json
```

- Too frequent: an active schedule that runs more often than hourly (more than 24
  runs a day).
- Long chat: an active routine lives on an agent whose main chat has 500 or more
  messages (`--long-chat` changes the count).
- No quiet case: an active instruction never says to stay quiet when nothing
  changed.
- Dead or duplicate: a routine paused 30 days or more, two active routines with
  the same name or instruction, or an active routine with no schedule or webhook.
- Exit 0 means clean (or reported without `--check`), 2 means the chat store is
  missing or not configured, 3 means findings with `--check`. Fold findings into
  the fleet audit report; the owner picks fixes and applies them with
  `update_routine` or `delete_routine`.

## Update

Read the agent first, change one thing, read it back.

- Profile, model, reasoning effort, account, folders: `update_profile`,
  `add_agent_folders`, or `update_agents` for the same change on several agents.
- Skills: `list_local_skills`, then `install_local_skill` for a local one, and
  `set_skill_enabled` or `uninstall_skill` with the `skillId` from `read_agent`.
- Routines: `list_routines` first, then `create_routine` or `update_routine`.
  A corrected fact that a routine uses is an update, not a note.
- After every change, `read_agent` again and compare. Report only what the live
  read shows.

## Notes

`_my_agent_notes.md` belongs to its agent. This skill creates it, checks its
shape, and moves a promoted line out of it, nothing more.

```bash
python3 scripts/notes.py check <agents-root>
python3 scripts/notes.py create "<workspace>" "<Name>"
python3 scripts/notes.py promote "<workspace>" "<habit line>"
```

- `check` proves the shape: title with the name, the four sections in order, ten
  bullets at most each, no line twice, no line copied from `AGENTS.md`, and no
  line that a second agent also wrote.
- `promote` is the one-way move. It runs only after the rule is already written
  under the agent's `# Role Specifics`, removes the habit line from the note, and
  refuses with exit 3 when the rule is not there yet. Promotion is one move, so
  the rule never lives in two places.
- Never rewrite an agent's note on its behalf, and never delete a line you cannot
  trace. A note is the agent's memory, not a second profile.

## Routines

A routine belongs to one agent, not to a machine, and no shell script can create
one: OpenBot has no routine command and its local endpoints need an authenticated
client. So the skill ships the definition, and the agent makes the one tool call.

The live instruction stays short: it names the spec file and says to follow it, so
the wording can be edited in this repository without touching an installed
routine. The scope, both tiers, the maturity gate and the report shape all live in
the spec.

One rule for names: the skill that owns the routine comes first, then the job, as
in `agent-manager-notes-promotion`. A prefixed name is found again on the next
install instead of being created a second time, and the owner can tell from the
name which skill to open when a run goes wrong.

| Spec | Routine | What it does | Gate wakes when |
| --- | --- | --- | --- |
| `notes-promotion` | `agent-manager-notes-promotion` | weekly read of every note, proposes what to promote | a note, an `AGENTS.md` or the directives file changed |
| `fleet-audit` | `agent-manager-fleet-audit` | drift pass over agent files and the live fleet, five checks including routine health | a file, the skill list or a routine definition changed, or the last pass is 14 days old |
| `transcript-healthcheck` | `agent-manager-transcript-healthcheck` | weekdays read of recent agent chats, proposes skills, agents or routines from repeated friction | the chat store has new messages or a new newest timestamp |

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

## Retire

1. Move what has to survive: notes worth keeping, a routine, a folder of output.
   Deleting an agent takes its workspace with it.
2. Ask the owner, because a deletion cannot be undone. One `delete_agent` call
   with every id to remove, so the owner approves one card.
3. After deletion, run `audit.py --check` again: a workspace left behind shows up
   as a drift, not as a silent leftover.

## Verification checklist

Before saying done, every item must be true:

- [ ] `read_agent` shows the intended name, title and profile, under 2,000 characters
- [ ] `AGENTS.md` exists and carries exactly one role section
- [ ] `workspace.py` exits 0, which also proves no character sheet is left
- [ ] `_my_agent_notes.md` has the title with the name and the four sections in order
- [ ] `audit.py --check` is green, or every finding is named in the report
- [ ] the agent is not duplicating an existing teammate's job
- [ ] the first real task is known, or the agent is explicitly idle
- [ ] every routine the agent wakes on carries the skill name, and every spec this
      skill owns passes `routine_spec.py --check-all`

## Anti-jobs

- Do not create an agent for a one-off task that a routine or a single request covers.
- Do not pad a profile with tool lists, model essays or "I can also help with".
- Do not write the directives block into a repository or a second workspace copy.
- Do not edit a teammate's role section beyond the rule that was promoted there.
- Do not install, disable or uninstall a shared skill without the owner's word.
- Do not delete an agent, a routine or a workspace without approval.
- Do not let `_my_agent_notes.md` grow into a diary, a task log or a second profile.

## References

- `references/notes-template.md`: the note skeleton this skill writes.
- `references/profile-schema.md`: profile budget, role section shape, note rules.
- `references/transcript-healthcheck.md`: window, collector, judgement and report for chat friction reviews.
- `references/manager-notes.md`: why the layers exist, and how to verify a change.
- `references/routines/`: one file per routine this skill owns, read by
  `scripts/routine_spec.py`.
