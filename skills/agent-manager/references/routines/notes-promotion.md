---
name: agent-manager-notes-promotion
check: agent-manager-notes-gate.sh
gate: notes_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "weekly", "weekday": 1, "time": "08:05"}
pointer: |
  Fleet notes promotion pass, run from the agent-manager skill.

  Read {{spec_path}} and follow it exactly: the scope, both promotion tiers, the
  maturity gate, the report shape and the quiet case are all written there.

  Read-only: edit no file anywhere. When nothing passes the gate, call
  openbot.routine_no_update and send no message.
---

# Procedure: fleet notes promotion

The live routine carries a short pointer to this file, so the wording here can be
edited without touching a single installed routine. Read it as the run's whole
brief.

Read-only: edit no file anywhere.

## Where the values come from

`{{agents_root}}`, `{{directives_path}}` and `{{skill_dir}}` are placeholders, not
paths. Read them from this host's skill config,
`<Shared>/openbot-config/skills/agent-manager/config.json` (the shared root resolves
via `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`, or
`~/OpenBot/Shared/openbot-config`; `OPENBOT_SKILLS_CONFIG` overrides the file
path): `agents_root` and `directives_path` are the two keys a run reads
(`directives_path` only to name the target of a Tier 1 proposal, never to edit
it), and `{{skill_dir}}` is the folder the pointer's file came from. Never reuse
a path from another machine.

## Scope

Every agent workspace under `{{agents_root}}`, meaning a folder whose name starts
with `agent-`. For each one read `_my_agent_notes.md` and `AGENTS.md`.

## Shape first

A broken note is a finding, not a surprise later:

    python3 {{skill_dir}}/scripts/notes.py check {{agents_root}}

Fold any note problem it prints into the report as its own bullet, before the
promotion candidates.

## Judge one bullet at a time

The question is: who needs this rule?

Tier 1, shared block. The rule must hold for every agent, whatever its job: how
to treat another agent, how to touch shared assets, resource limits, language,
secrets. Target is `{{directives_path}}`; read that file and name the exact
`# Heading` the rule belongs under, or write "new section".

Tier 2, own profile. The rule only makes sense for that agent's own job, tools or
voice. Target is that agent's `AGENTS.md` under "Role Specifics", and name the
bullet it extends.

Maturity gate for both tiers: the habit already repeated at least twice, or the
owner had to state it again, or it is a lasting always/never rule that touched
more than one task. Everything else stays in notes: one-off outcomes, tool paths,
ids, file locations, open threads, time-bound facts, local setup details.

## Report

Turkish, plain words, no English idiom and no unexplained technical phrase. For
each candidate four short lines:

- Kim ve kademe: <agent> / <Kademe 1 paylasilan blok | Kademe 2 kendi profili>
- Ne oldu: <one plain Turkish sentence telling the situation the note came from, as if explaining it to a colleague who was not there>
- Not: "<short quote>" / Nereye: <file and heading> / Neden olgun: <one clause>
- Ne demek: <translate the note into one plain Turkish sentence, so the owner never has to decode English>

Order the two tiers separately, strongest candidate first, at most 3 candidates in
total. Close with one line: how many agents you read and which had nothing.

Never edit `AGENTS.md`, a notes file, or the shared directives file. Promotion is
the owner's call; write the proposal only.
