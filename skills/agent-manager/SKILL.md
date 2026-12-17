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

It probes the agents folder and the chat store before it asks anything, and
prints one `ASK:` question when a path is ambiguous. `references/install.md`
holds the probe order, resolver order, config layout and the `state:` lines a
successful run prints.

Exit codes: 0 configured, 2 setup needs an answer from the owner, 1 error or
bad usage.

On a fresh host, follow the install sequence in `references/install.md`: setup
first, then workspace files for any workspace missing them, then the routine
specs and their gates.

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
judgement list, earlier-proposal ledger and report shape.

```bash
python3 scripts/fleet_window.py --since 2026-12-09T04:44 --chars 200
```

Read the local chat store instead of messaging agents: a message lands in a
teammate's main chat, costs a turn, and shows up in the owner's chat. A
finished routine that stayed quiet is a `[quiet]` line plus a `[done]` line,
not silence. A context reset is a `[reset]` line, not a gap. Exit 1 means a
bad argument or unknown agent id, 2 means the chat store is missing or not
configured, 3 means no agent wrote in the window.

## Routine healthcheck

The weekly fleet audit runs this check, and the owner can ask for it on demand:
is any standing routine too frequent, noisy or stale?
`references/routine-health.md` lists the findings, their thresholds and the exit
codes.

```bash
python3 scripts/routine_health.py --check
python3 scripts/routine_health.py --json
```

A flag shared by several routines of one agent is already one line. Translate
that line into the fleet audit report without touching a routine; the owner
picks fixes and applies them with `update_routine` or `delete_routine`.

## Routine runs

A clock wake is a row in the run table. Read that row before treating a user
line in the fleet window as a person. `references/routine-runs.md` has the
match rule and the exit codes.

```bash
python3 scripts/routine_runs.py --since 2026-12-16T20:40
python3 scripts/routine_runs.py --since 2026-12-16T20:40 --check
```

The script prints the name, kind, status and time. It does not print the
instruction or the message. `--check` exits 3 when a run was stored as a
person. It does not edit a routine.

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

```bash
python3 scripts/instruction_size.py --check
```

An active routine whose instruction is longer than 1000 characters is one
finding. The line gives the length, not the text. Exit 3 means at least one
is wide. The script does not edit the routine.

One rule for names: the skill that owns the routine comes first, then the job, as
in `agent-manager-notes-promotion`. A prefixed name is found again on the next
install instead of being created a second time, and the owner can tell from the
name which skill to open when a run goes wrong.

`references/install.md` carries the routine catalog, the full `routine_spec.py`
command list, the install order and what each gate fingerprints.

```bash
python3 scripts/routine_spec.py --plan
python3 scripts/routine_spec.py --check-all <live.json>
```

Exit 0 from `--check-all` means every spec is live as written; exit 3 names each
field that drifted, each spec with no live routine, and each `agent-manager-*`
routine with no spec.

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
- `references/transcript-healthcheck.md`: window, collector, judgement, ledger and report for chat friction reviews.
- `references/routine-health.md`: routine health findings, thresholds and exit codes.
- `references/instruction-size.md`: the length check for a live routine instruction.
- `references/routine-runs.md`: how a scheduled run is read, and when it was stored as a person.
- `references/install.md`: fresh-host sequence, routine catalog, commands, install order and gates.
- `references/manager-notes.md`: why the layers exist, and how to verify a change.
- `references/routines/`: one file per routine this skill owns, read by
  `scripts/routine_spec.py`.
