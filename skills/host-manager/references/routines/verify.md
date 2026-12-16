---
name: host-manager-verify
check: host-manager-watch.sh
gate: verify_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "weekly", "weekday": 2, "time": "08:10"}
pointer: |
  Weekly host check, run from the host-manager skill.

  Read {{spec_path}} and follow it exactly: what to run, what to report and the
  quiet case are all written there.

  Read-only: do not run hm apply, do not install a package, do not edit any file
  or config. If hm verify exits 0, call openbot.routine_no_update and send no
  message.
---

# Procedure: weekly host verify

The live routine carries a short pointer to this file, so the wording here can be
edited without touching an installed routine. Read it as the run's whole brief.

A gate already ran before this turn and woke you only because the check failed,
so something on this machine no longer matches the declared host state.

## Where the values come from

`{{skill_dir}}` is the folder this file came from; `{{agents_root}}` is the
agents folder from this host's config (`paths.agents_root` in
`<Shared>/openbot-config/skills/host-manager/config.json`; the shared root resolves via
`OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`, or
`~/OpenBot/Shared/openbot-config`, and `OPENBOT_SKILLS_CONFIG` overrides the file
path). Never reuse a path from another machine.

## Run

1. From the skill folder run `bin/hm verify` and read the three sections.
2. Write one short Turkish paragraph. Name the drift lines that `hm apply`
   would close, then the ones that need the owner with the exact command or
   sign-in the report printed. Do not use tables, do not list lines that are
   fine.
3. If `hm verify` now exits 0, call `openbot.routine_no_update` and send no
   message.

Read-only: do not run `hm apply`, do not install a package, do not edit any file
or config.
