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

- The rules block is host policy. It is written by the owner with the installing
  agent, once, into the directives file, and carried into workspaces by the
  host's own apply step. This skill prepares only the teammate's role section
  and notes; it never commits the block or copies it from another machine.
- A host value is found by a probe, asked once, and then read from the config on
  every run. Nothing guesses a path.
- An agent value stays in that agent's workspace. The audit compares agents; it
  never copies one agent's role section into another.

## What the scripts prove

| Script | Proves | Exit codes |
| --- | --- | --- |
| `setup.py` | the host values were probed or asked, and the config sits outside the skill | 0, 1 error or bad usage, 2 answer needed |
| `workspace.py` | the role section exists, the notes file exists, no character sheet survived | 0, 1 error or bad usage, 2 setup required (missing config or an `ASK:` name answer needed), 3 character sheet, 5 stale with `--check` |
| `notes.py check` | the note shape, plus no line shared with `AGENTS.md` or another agent | 0, 1 error or bad usage, 2 setup required, 3 findings |
| `notes.py create` | a note exists from the template | 0, 1 error or bad usage, 2 setup or a name answer needed |
| `notes.py promote` | the rule was written first, so the habit can leave the note | 0, 1 error or bad usage, 2 setup required, 3 blocked |
| `audit.py` | one table of each agent's role section and notes, and every shape finding | 0, 1 error or bad usage, 2 setup required, 3 drift with `--check` |
| `routine_health.py` | routine frequency, long-chat, quiet-case, pause, duplicate and trigger findings from the local store | 0, 1 error or bad usage, 2 setup or store missing, 3 findings with `--check` |
| `instruction_size.py` | an active routine whose live instruction is longer than a short pointer | 0, 1 error or bad usage, 2 setup or store missing, 3 findings with `--check` |
| `routine_runs.py` | scheduled and webhook runs since a time, and a wake stored as a person | 0, 1 bad usage, 2 setup or store missing, 3 stored as a person with `--check` |
| `fleet_window.py` | one read-only, time-boxed transcript window across every local agent, including a quiet routine finish | 0, 1 bad argument or unknown agent, 2 store missing or not configured, 3 no messages |
| `notes_gate.py` | whether a notes pass has a file to read this week | 0 (decision only) |
| `fleet_audit_gate.py` | the same, plus installed skill names, routine definitions and a 14-day age limit | 0 (decision only) |
| `transcript_gate.py` | whether the chat store has changed since the last transcript pass | 0 (decision only) |
| `routine_spec.py` | the spec rendered, installed gate or live answer check | 0, 1 error or bad usage (including an unknown spec), 2 setup required, 3 drift or missing routine |

The gates exist because a standing routine is only cheap when it can decide, with
no model turn, that there is nothing to read. `routine_health.py` keeps the same
read-only discipline for routine cost: it reports concrete frequency, quiet-case,
long-chat, pause, duplicate and trigger findings, folds a flag shared by several
routines of one agent into one line, and the fleet audit translates that line. `gates_selftest.py` proves every gate and routine-health branch on a
temporary two-workspace fleet, so a check that only worked on one machine fails
before it is published.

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
- A profile stays under 2,000 characters. Over that, it is cut, not argued.
