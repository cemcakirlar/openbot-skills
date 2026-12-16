---
name: agent-manager-transcript-healthcheck
check: agent-manager-transcript-gate.sh
gate: transcript_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "weekdays", "time": "07:44"}
pointer: |
  Transcript healthcheck, run from the agent-manager skill.

  Read {{spec_path}} and follow it exactly: the window, the read-only collector,
  the report shape and the quiet case are all written there.

  When nothing is worth proposing and no earlier proposal changed state, call
  openbot.routine_no_update and send no message.
---

# Procedure: transcript healthcheck

The full procedure lives in `{{skill_dir}}/references/transcript-healthcheck.md`.
Read that file and follow it exactly.

## Where the values come from

`{{skill_dir}}` and `{{chat_db_path}}` are placeholders, not paths. Read them
from this host's skill config, `<Shared>/openbot-config/skills/agent-manager/config.json`
(the shared root resolves via `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`,
`OPENBOT_HOME`, or `~/OpenBot/Shared/openbot-config`; `OPENBOT_SKILLS_CONFIG`
overrides the file path); `{{skill_dir}}` is the folder this file came from.
Never reuse a path from another machine.

## Run

1. Window: since the memory "agent chat healthcheck: last reply at <time>",
   else the last 24 hours. Call `list_agents`, keep agents active in the
   window, and include your own chat.
2. Collect read-only; never message another agent for this audit:

       python3 {{skill_dir}}/scripts/fleet_window.py --since <window start, ISO UTC> --chars 200

   Exit 2 means the chat store is missing or not configured: run
   `python3 {{skill_dir}}/scripts/setup.py --db <path>` once. Exit 3 means no
   agent wrote in the window: report the silent line and stop.
3. Judge the friction yourself from the collected text: frustration, stop or
   undo, the same instruction restated with tighter conditions, work the owner
   had to do, a claim that had to be corrected, a quiet failure.
4. Check earlier proposals against the live thing each names, using the ledger
   at `reports/transcript-healthcheck-ledger.md` in this workspace. Open the
   target artifact before writing any new proposal: a fix already present is a
   closure, not a proposal. Report a capsule of at most 5 bullets, then one
   table of changed and new rows with columns `# | Opened | Tag | Proposal |
   How to fix | State | Proof`; every row starts with its stable ledger number
   and opened date, and `How to fix` states a generalized remedy for the class
   of friction with where it lands, not a patch for the quoted line alone. Give
   the quote and approximate time for each new proposal. Name the agents with
   no user message in the window, and update the ledger.
5. After the report, save the time with `remember` as
   "agent chat healthcheck: last reply at <time>".

Read-only on the fleet: edit no profile, skill, routine or other agent's file.
The only write this pass may make is its own proposal ledger,
`reports/transcript-healthcheck-ledger.md` in its workspace. When nothing is
worth proposing and no earlier proposal changed state, call
`openbot.routine_no_update` and send no message.
