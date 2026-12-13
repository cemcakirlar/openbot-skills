---
name: agent-manager-fleet-audit
check: agent-manager-fleet-gate.sh
gate: fleet_audit_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "weekly", "weekday": 5, "time": "08:10"}
pointer: |
  Fleet audit, run from the agent-manager skill.

  Read {{spec_path}} and follow it exactly: what to read, the five things worth
  reporting, the report shape and the quiet case are all written there.

  Read-only: change no profile, skill, routine or file. When nothing is wrong,
  call openbot.routine_no_update and send no message.
---

# Procedure: fleet audit

The live routine carries a short pointer to this file, so the wording here can be
edited without touching an installed routine. Read it as the run's whole brief.

Read-only: edit no file anywhere, and change no profile, skill or routine. A fix
is a proposal for the owner, never an edit of your own.

## Where the values come from

`{{agents_root}}`, `{{directives_path}}` and `{{skill_dir}}` are placeholders, not
paths. Read them from this host's skill config, the file
`~/.config/openbot-skills/agent-manager.json` (or the path in
`OPENBOT_SKILLS_CONFIG`); `{{skill_dir}}` is the folder this file came from. Never
reuse a path from another machine.

## Read the shape from the files

    python3 {{skill_dir}}/scripts/audit.py --check {{agents_root}}

It prints one row per workspace and every note problem it can prove. Exit 3 means
it found something, so its lines go into the report as findings. Read its output,
do not repeat it as a table.

## Read the live fleet from the app

Call `list_agents` once. For each agent call `read_agent`, and call
`list_routines` once for the whole fleet. The files cannot show a profile edited in
the app, a disabled skill, or a paused routine, so this half is not optional.

## The five things worth reporting

Judge only these. Anything else stays out, or the report becomes noise nobody
reads.

1. Two or more directive block hashes across the workspaces, or one hash that
   differs from the block in `{{directives_path}}`.
2. A note problem that `audit.py` printed: a missing section, more than ten
   bullets, a line copied into two agents, a title that names the wrong agent.
3. A profile over 2,000 characters, or two agents whose one-job line is the same
   job said twice.
4. A routine whose name does not start with the skill that owns it. The name is
   how the next install finds it again; `agent-manager-notes-promotion` is the
   shape to copy.
5. A deprecated skill still installed in a workspace. Look in
   `<workspace>/.agents/skills/*/SKILL.md` and the same path under `.claude/`: a
   line near the top that starts with `>` and reads `Deprecated:` marks the sheet,
   and the same line names the successor. A page that merely talks about
   deprecation is not one: the marker is a blockquote line, not a mention inside a
   sentence or a code span.

## Report

Turkish, plain words. At most five findings, largest first. One line each:

- <agent or "filo geneli">: <what is wrong, in one sentence a non-technical person follows>
- Düzeltme: <the one command or one edit that fixes it>

Then one closing line: how many agents and workspaces you read. If nothing on the
five-point list is true, call `openbot.routine_no_update` and send no message. A
clean fleet is not news.

Never run `refresh_directives.py` without `--check`, never edit a note, and never
change a routine from this pass. The directives routine owns the write, and the
owner owns the policy.
