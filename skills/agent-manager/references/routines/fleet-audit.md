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

`{{agents_root}}` and `{{skill_dir}}` are placeholders, not paths. Read them from
this host's skill config, `<Shared>/openbot-config/skills/agent-manager/config.json`
(the shared root resolves via `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`,
`OPENBOT_HOME`, or `~/OpenBot/Shared/openbot-config`; `OPENBOT_SKILLS_CONFIG`
overrides the file path); `{{skill_dir}}` is the folder this file came from.
Never reuse a path from another machine.

## Read the shape from the files

    python3 {{skill_dir}}/scripts/audit.py --check {{agents_root}}

It prints one row per workspace and every note problem it can prove. Exit 3 means
it found something, so its lines go into the report as findings. Read its output,
do not repeat it as a table.

## Read the live fleet from the app

Call `list_agents` once. For each agent call `read_agent`, and call
`list_routines` once for the whole fleet. The files cannot show a profile edited in
the app, a disabled skill, or a paused routine, so this half is not optional.

## Run the routine health check

    python3 {{skill_dir}}/scripts/routine_health.py --check

It reads the local OpenBot store read-only and prints one finding per routine
problem: a schedule that runs more often than hourly (over 24 runs a day), an
active routine on an agent whose main chat has 500 or more messages, an active
instruction with no quiet case, a routine paused for 30 days or more, duplicate
active routines (same name or same instruction), or an active routine with no
schedule or webhook. Exit 3 means there are findings to add to the report; exit
0 means there are none; exit 2 means the chat store is missing or not configured,
so report that setup problem instead of guessing. Translate each finding into
plain Turkish and keep its one-line fix. Never change a routine from this pass.

## The five things worth reporting

Judge only these. Anything else stays out, or the report becomes noise nobody
reads. Machine-wide inventory (installed skill copies, workspace folders, the
standing directives block across the fleet) belongs to the host's own verify
and stays out of this list.

1. A note problem that `audit.py` printed: a missing section, more than ten
   bullets, a line copied into two agents, a title that names the wrong agent.
2. A profile over 2,000 characters, or two agents whose one-job line is the same
   job said twice.
3. A routine whose name does not start with the skill that owns it. The name is
   how the next install finds it again; `agent-manager-notes-promotion` is the
   shape to copy.
4. A deprecated skill still installed in a workspace. Look in
   `<workspace>/.agents/skills/*/SKILL.md` and the same path under `.claude/`: a
   line near the top that starts with `>` and reads `Deprecated:` marks the sheet,
   and the same line names the successor. A page that merely talks about
   deprecation is not one: the marker is a blockquote line, not a mention inside a
   sentence or a code span.
5. A routine health finding from `routine_health.py --check`: too frequent, long
   chat, no quiet case, paused long, duplicate or no trigger. Keep the routine
   name, the flag in plain words and the one-line fix. If several routines on one
   agent share the same flag, group them on one line with the count and names.

## Report

Turkish, plain words. At most five findings, largest first. One line each:

- <agent or "filo geneli">: <what is wrong, in one sentence a non-technical person follows>
- Düzeltme: <the one command or one edit that fixes it>

Then one closing line: how many agents, workspaces and routines you read. If
nothing on the five-point list is true, call `openbot.routine_no_update` and send
no message. A clean fleet is not news.

Never edit a note, `AGENTS.md` or the directives file, and never change a routine
from this pass. The owner owns every fix it proposes.
