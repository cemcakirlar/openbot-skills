# Manager notes

Why this skill exists, how the three layers stay apart, and what each script can
prove without trusting a report.

## Why it supersedes the designer

`agent-designer` handled one moment: a new teammate. The same fleet then needed
the other four moments as it aged: an audit, a profile or skill change, a note
that drifted, and a retirement. Splitting those across ad-hoc prompts is how a
fleet grows two versions of one rule.

So this skill keeps the create flow and adds the rest. The old skill stays in the
library, marked deprecated, until one real create run has passed through this
one. Two skills that both claim "create an agent" must never be installed for the
same agent at the same time: the description is what the model matches on, and a
tie there is a wrong pick, not a coin toss.

## The three layers, and why the split holds

| Layer | Question it answers | Fails when |
| --- | --- | --- |
| Skill default | how is a teammate built and checked | it carries host text or a host path |
| Host | which folder, which rules, which header | the block lives inside the skill |
| Agent | how does this one work | a second agent's name appears in its files |

- The rules block is policy. It is written by the owner with the installing
  agent, once, into the directives file. It is never committed, and never copied
  from another machine unless the owner asks.
- A host value is found by a probe, asked once, and then read from the config on
  every run. Nothing guesses a path.
- An agent value stays in that agent's workspace. The audit compares agents; it
  never copies one agent's role section into another.

## What the scripts prove

| Script | Proves | Exit codes |
| --- | --- | --- |
| `setup.py` | the host values were probed or asked, and the config sits outside the skill | 0, 1 error or bad usage, 2 answer needed |
| `apply_directives.py` | the block is current, the role stub exists, no character sheet survived | 0, 1 error or bad usage, 2 setup required (missing config or directives file, or a name answer needed), 3 character sheet, 5 stale with `--check` |
| `refresh_directives.py` | every workspace carries the same block bytes | 0, 1 error or bad usage, 2 setup required (missing config or directives file), 3 drift with `--check` |
| `notes.py check` | the note shape, plus no line shared with `AGENTS.md` or another agent | 0, 1 error or bad usage, 2 setup required, 3 findings |
| `notes.py create` | a note exists from the template | 0, 1 error or bad usage, 2 setup or a name answer needed |
| `notes.py promote` | the rule was written first, so the habit can leave the note | 0, 1 error or bad usage, 2 setup required, 3 blocked |
| `audit.py` | one table for the fleet, and one block hash across it | 0, 1 error or bad usage, 2 setup required, 3 drift with `--check` |
| `fleet_window.py` | one read-only, time-boxed transcript window across every local agent | 0, 1 bad argument or unknown agent, 2 store missing or not configured, 3 no messages |
| `notes_gate.py` | whether a notes pass has a file to read this week | 0 (decision only) |
| `fleet_audit_gate.py` | the same, plus installed skill names and a 14-day age limit | 0 (decision only) |
| `directives_gate.py` | which shape the fleet is in: `in-sync`, `all-follow-older`, `split`, `missing-block` | 0 (decision only) |
| `transcript_gate.py` | whether the chat store has changed since the last transcript pass | 0 (decision only) |
| `routine_spec.py` | the spec rendered, installed gate or live answer check | 0, 1 error or bad usage (including an unknown spec), 2 setup required, 3 drift or missing routine |

The gates exist because a standing routine is only cheap when it can decide, with
no model turn, that there is nothing to read. `--status` on the directives gate is
the same information without the wake line, so a run can quote the verdict instead
of guessing it from `refresh_directives.py --check` output.
`gates_selftest.py` proves every branch on a temporary two-workspace fleet, so a
gate that only worked on one machine fails before it is published.

Shared exit code convention for these scripts: `0` success, `1` error or bad
usage, `2` setup required (missing or incomplete config, an `ASK:` answer needed,
or chat store not configured), `3` and above only where the table above documents
a non-error result such as drift or findings found by a check.

## Verification habits

- Read the live profile back after every create and every change. A create
  result is a claim, not evidence.
- Open the file you were told was written. A teammate's "done" is also a claim.
- Check the shape mechanically first, then judge the content. The scripts cover
  order, budgets, duplicates and boundaries; they cannot tell whether the job is
  the right job.
- Report drift as findings with the fix, not as a quiet rewrite of six files.
- A deletion, a skill change or a send to a person is the owner's call. Prepare
  it, show it, wait.

## Budgets that keep this readable

- `SKILL.md` stays readable in one sitting; long tables belong in `references/`.
- The directives block stays under 5 KB, or it stops being read every turn.
- A profile stays under 2,000 characters. Over that, it is cut, not argued.
