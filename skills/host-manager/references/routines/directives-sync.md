---
name: host-manager-directives-sync
check: host-manager-directives-gate.sh
gate: directives_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "weekly", "weekday": 3, "time": "08:15"}
pointer: |
  Directives sync, run from the host-manager skill.

  Read {{spec_path}} and follow it exactly: which shape the fleet is in, the one
  write this pass may do, when to stop instead, and the report shape.

  Never edit the directives file itself. When the fleet already agrees, call
  openbot.routine_no_update and send no message.
---

# Procedure: directives sync

The live routine carries a short pointer to this file, so the wording here can be
edited without touching an installed routine. Read it as the run's whole brief.

The directives file is the owner's text. This pass only carries it to the
workspaces that already promise to follow it, and only when that is safe.

## Where the values come from

`{{agents_root}}`, `{{directives_path}}` and `{{skill_dir}}` are placeholders, not
paths. Read them from this host's skill config,
`<Shared>/openbot-config/skills/host-manager/config.json` (the shared root resolves via
`OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`, or
`~/OpenBot/Shared/openbot-config`; `OPENBOT_SKILLS_CONFIG` overrides the file
path): `directives_path`, `paths.agents_root` and `paths.shared_root`;
`{{skill_dir}}` is the folder this file came from. Never reuse a path from
another machine.

## Look first, write nothing

    python3 {{skill_dir}}/scripts/directives_gate.py --status

It prints the source hash, one line per workspace and a verdict. The verdict
decides the whole run:

| Verdict | Meaning | What this run does |
| --- | --- | --- |
| `in-sync` | every workspace block equals the directives file | nothing; stay quiet |
| `all-follow-older <hash>` | every workspace still carries one and the same older block | propagate once, see below |
| `needs-block` | one or more workspaces carry no block and their role section is clear | insert the block, see below |
| `split ...` | the workspaces disagree with each other | write nothing, report |
| `broken ...` | a workspace lost a boundary, its role heading or its file | write nothing, report |

## The one write this pass may do

Only when the verdict is `all-follow-older` or `needs-block`: no two workspaces
disagree with each other, and the only difference is the block text the owner
already wrote, or a workspace that has no copy yet.

    cd {{skill_dir}}
    bin/hm apply --only directives --dry-run
    bin/hm apply --only directives

The second command carries the block and prints the new source hash. Confirm
afterwards with `directives_gate.py --status`; an `in-sync` verdict is the proof
the write landed.

In `split` or `broken`, write nothing. A run that guesses there rewrites the
wrong part of someone's rules file.

## Report

Turkish, plain words, at most three lines:

- Ne yaptım: how many workspaces now carry the new block, and the short hash.
- Ne değişti: the directive heading that changed, in one clause, if the size moved.
- Ne bekliyor: on `split` or `broken`, the workspace that disagrees, its hash or
  the broken boundary, and the one command that would settle it, marked as the
  owner's call.

Nothing to do is not news: call `openbot.routine_no_update` and send no message.
Never edit the directives file, never paste a block from another machine, and never
touch a role section.
