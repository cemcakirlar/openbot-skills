---
name: agent-chat-healthcheck
description: "Audit the recent chats of local OpenBot agents for user friction and propose a new skill, agent or routine only where corrections repeat. Use for a fleet checkup, a weekly transcript review, or when the owner asks what to automate next."
---

# Agent Chat Healthcheck

Find user friction in the chats of local agents in a time window. Propose
something only when evidence supports it. Create nothing until the owner picks
a proposal.

## Setup

Run once after install. The skill needs the local chat store and nothing else.

```bash
python3 .agents/skills/agent-chat-healthcheck/scripts/setup.py
```

- The script probes the usual store locations, opens one read-only, checks that
  the chat tables exist, and writes `~/.config/openbot-skills/<slug>.json`.
- If it prints an `ASK:` line, put exactly that question to the owner, then run
  it again with `--db <path>`. Do not search the disk for a database on your own
  and do not guess a path.
- The config lives outside the skill folder, so a new revision never erases it.
- Re-run with `--force` only when the owner moves the store.

## When to run

- the standing healthcheck routine runs
- the owner asks for a fleet checkup, a friction audit, or "what should we
  automate next"
- the first run after install, when a cadence can be offered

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
agent's closing line all stay visible to the owner. Read the chats instead:

```bash
python3 .agents/skills/agent-chat-healthcheck/scripts/fleet_window.py \
  --since 2026-12-09T04:44 --chars 200
```

- Output: one block per agent with `[user]`, `[routine]` and `[agent]` lines,
  each with a UTC timestamp.
- Every known agent is listed, including one that wrote nothing: the text ends
  with a `silent (n with no messages in window): ...` line, and `--format json`
  keeps that agent with an empty `items` list and `"silent": true`. A quiet agent
  is a finding, not a skip. Agents that share a name carry their id in that line
  and in their block.
- A message whose thread row is gone is not silence: the text ends with a
  `warning: ... no thread row ...` line (JSON prints it to stderr), so a silent
  name in that window may be incomplete.
- `--until` closes the window (default: now). `--agent <id>` narrows to one
  agent. `--chars` sets truncation per message, minimum 1. `--format json` gives
  the same data as JSON.
- `--since` and `--until` take an ISO time (`2026-12-09T04:44`); a typo is an
  error, not an empty window.
- Exit 2 means a bad argument, an unknown `--agent` id, or a store missing or not
  configured: run Setup. Exit 3 means no agent wrote at all in the window: report
  that (the silent line still prints) and stop.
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

## Report

1. A capsule of at most five bullets.
2. Proposals, each tagged `skill`, `agent` or `routine`, with the quote and the
   approximate time that earned it.
3. One line naming the agents with no user message in the window: start from the
   script's `silent` list, add any agent that wrote only as a routine, and say in
   a sentence what the silence means (a quiet day, a broken routine, or a chat
   the owner left).

On a routine run with nothing to propose, report nothing and stay silent.

After the report, save the time with `remember` as "agent chat healthcheck:
last reply at <time>" and replace the earlier value.

Offer to implement only after the owner picks. Do not create agents, skills or
routines from the report alone.

## Routine setup

One standing routine, created once at install and changed only when the cadence
changes. Never a second one.

1. Call `list_routines`.
2. A routine that already runs this skill keeps its id: call `update_routine`
   with the schedule the owner picked, whatever it is named. Otherwise call
   `create_routine` with the name `transcript-healthcheck`.
3. Fill `references/routine.md`: replace every `<placeholder>` with this host's
   value, pass the result as the instruction, and never save one with a
   placeholder still in it.
4. Default schedule: weekdays at 07:44 local time. Ask once, then stop asking.

A second routine is a bug, not a backup: it reads the same chats twice, spends
the same tokens twice, and both copies rewrite the same memory key.

## Maintaining this skill

- Edit the copy in the skills repository, then install the new revision. Never
  edit an installed copy: the next update replaces it.
- When two hosts need a different value, that is a config key, not a fork.
