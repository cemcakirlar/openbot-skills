# Transcript healthcheck

Find user friction in the chats of local agents in a time window. Propose
something only when evidence supports it. Create nothing until the owner picks
a proposal.

This pass is read-only on the fleet: edit no profile, skill, routine or other
agent's file. The only write it may make is its own proposal ledger in the
auditing agent's workspace.

## Window and agents

Default window: since the last successful run, else the last 24 hours. If a
routine or the owner names another window, use it.

1. Call `list_agents`.
2. Keep agents whose `lastActivityAt` falls inside the window. An agent with no
   activity is a finding, not a skip.
3. `lastActivityAt` also counts the last healthcheck delivery. Use
   `search_memories` for "agent chat healthcheck: last reply at <time>" and skip
   an agent whose activity is not later than that.
4. Include your own chat.

State the window and the number of agents back before you start.

## Collect by reading, never by asking

Never send a message to another agent for this audit. That request is delivered
into the agent's main chat, so the request, the delivered result block and the
agent's closing line all stay visible to the owner. Read the chats instead; run
this from the skill folder:

```bash
python3 scripts/fleet_window.py --since 2026-12-09T04:44 --chars 200
```

- Output: one block per agent with `[user]`, `[routine]`, `[agent]`,
  `[quiet]`, `[done]` and `[reset]` lines, each with a UTC timestamp. A
  `[quiet]` line is an assistant `routine_quiet_answer`. A `[done]` line is a
  `routine-run-event:succeeded` row: the run ended. A `[reset]` line is a
  system `context-reset`: the chat was cleared and later lines are a new
  context. The header counts those as `N quiet reply` or `N quiet replies`,
  `N done`, and `N context reset` or `N context resets`. They are not agent
  answers, and they are not silence.
- Every known agent is listed, including one that wrote nothing: the text ends
  with a `silent (n with no messages in window): ...` line, and `--format json`
  keeps that agent with an empty `items` list and `"silent": true`. An agent
  with no lines is a finding, not a skip. An agent whose only lines are quiet
  replies, done events or context resets is not on that list. Agents that share a name carry
  their id in that line and in their block.
- A message whose thread row is gone is not silence: the text ends with a
  `warning: ... no thread row ...` line (JSON prints it to stderr), so a silent
  name in that window may be incomplete.
- `--until` closes the window (default: now). `--agent <id>` narrows to one
  agent. `--chars` sets truncation per message, minimum 1. `--format json` gives
  the same data as JSON. `--db` overrides the configured chat store for one run.
- `--since` and `--until` take an ISO time (`2026-12-09T04:44`); a typo is an
  error, not an empty window.
- Exit 1 means a bad argument or an unknown `--agent` id. Exit 2 means the chat
  store is missing or not configured: run `scripts/setup.py --db <path>` once.
  Exit 3 means no agent wrote at all in the window: report that (the silent line
  still prints) and stop.
- The agents table has no creation time, so an agent created after the window
  reads as silent for that window. Say so when it applies.
- If the script fails, report the error. Do not fall back to messaging agents.

Then judge the friction yourself, from that text:

- frustration, sarcasm, "stop", "wrong", "i said", "undo", "not what i meant"
- the same instruction restated, each time with tighter conditions
- the owner doing work the agent should own
- the agent asking preference questions an experiment could settle
- a claim the owner had to correct, such as a clock time or a number the agent
  never read
- quiet failure: the owner leaves a thread and does not come back to it

Read the agent's own answer after each user message. Friction often sits in what
the agent said, not only in what the owner replied. A self-report hides both
kinds, which is the second reason to read instead of ask.

## Close the loop on earlier proposals

A correction seen in the window may already be fixed by the time this pass runs.
Check the live artifact before proposing anything, and carry earlier proposals
forward in a ledger kept in the auditing agent's workspace at
`reports/transcript-healthcheck-ledger.md`. The ledger is agent data, not part
of this skill.

The ledger is one table with one row per proposal, numbered from 1. The number
is the row's stable id: append new rows with the next number, never renumber or
reuse one, because reports and later passes refer to rows by that number.

    | # | Opened | Tag | Proposal | How to fix | State | Proof |

`Opened` is the date the proposal first appeared. `Tag` is `skill`, `agent` or
`routine`. `Proposal` states the finding for the class of problem, not only the
single quoted line. `How to fix` is the generalized recommendation described
below. `State` is `open`, `partial` or `closed`. `Proof` names the live file,
script, note, setting or routine list and what it shows.

Write `How to fix` for the class of friction, not for the one incident that
earned the row. Name the reusable rule or mechanism, where it lands (skill, agent
note, routine) and what behaviour changes, so the same correction also prevents
the next instance in another task or skill. If someone could apply it only to
the exact quoted line, it is still topic-specific and must be generalized. If it
names no artefact and no observable behaviour, it is too vague and must be made
concrete.

1. Read the ledger before judging the window. If it is missing, rebuild it from
   the earlier transcript healthcheck reports. One row per proposal: number,
   date opened, tag, proposal, generalized how-to-fix, state (`open`, `partial`
   or `closed`), and proof.
2. Check every `open` or `partial` row against the live thing it names: open the
   skill file, script, note, agent setting or `list_routines` answer. Never mark
   a row closed from a chat claim or a commit title alone. If the fix is there,
   mark it `closed`; if only part landed, mark it `partial` and name what
   remains.
3. Before writing a new proposal, open the artifact it would change. If the fix
   is already present, do not propose it: record it as `closed` with the proof.
4. Report every row whose state changed since the previous report as
   `old -> new`, with one line of proof. Untouched open rows need no repeat
   unless the owner asks.
5. Append new proposals as `open`, update changed rows, and keep closed rows so
   the next pass can still show their proof. Never delete a row.

## Report

1. A capsule of at most five bullets.
2. One Markdown table of earlier rows whose state changed and new proposals,
   with these columns in order: `# | Opened | Tag | Proposal | How to fix |
   State | Proof`. Every row starts with its ledger number and then the date it
   was opened. `How to fix` is the generalized recommendation: the reusable
   rule or mechanism and where it lands, never a patch aimed only at the quoted
   incident. For a new proposal, `State` is `open`; for an earlier row it is
   `old -> new`, with the file or live value that proves it in `Proof`. Say that
   no earlier proposal changed state when the ledger has rows and none moved.
3. Each new proposal also carries the quote and approximate time that earned it,
   either in the capsule or a short line under the table.
4. One line naming the agents with no user message in the window: start from the
   script's `silent` list, add any agent that wrote only as a routine, and say in
   a sentence what the silence means (a quiet day, a broken routine, or a chat
   the owner left).

When the owner asks for the full status of the ledger, report every row in the
same table shape, including untouched open and closed rows, with the same
numbers and dates.

On a routine run with nothing to propose and no earlier proposal changed state,
call `openbot.routine_no_update`, report nothing and stay silent. A closure
alone is worth a short report, since the owner asked to see closed items.

After the report, save the time with `remember` as "agent chat healthcheck:
last reply at <time>" and replace the earlier value.

Offer to implement only after the owner picks. Do not create agents, skills or
routines from the report alone.
