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

Run the procedure in `{{skill_dir}}/references/transcript-healthcheck.md` from
the top: the window, the read-only collector command, the judgement list, the
earlier-proposal ledger, the report shape and the quiet case are all written
there. Fill its skill folder with `{{skill_dir}}` and its chat store with
`{{chat_db_path}}`; never reuse a path from another machine.
