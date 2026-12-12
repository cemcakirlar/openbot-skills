# Routine instruction template

`SKILL.md` says to create one standing routine from this file. Replace every
`<placeholder>` before handing the text to `create_routine` or `update_routine`.
Nothing here is optional: a missing path turns into a wrong window, and a missing
name turns into a second routine that reads the same chats.

## Placeholders

| Placeholder | What it must become |
| --- | --- |
| `<workspace>` | the agent workspace that holds `.agents/skills/` |
| `<window memory>` | the memory key this skill writes after each report |
| `<time>` | the schedule time the owner picked, default `07:44` |

## Instruction

```text
Run the local skill Agent Chat Healthcheck and follow it exactly.

Window: the memory "<window memory>", else the last 24 hours.

Collect by reading, never by messaging another agent. In <workspace> run:
python3 .agents/skills/agent-chat-healthcheck/scripts/fleet_window.py --since <window start, ISO UTC> --chars 200

Judge the friction yourself from that text: frustration, stop or undo, the same
instruction restated with tighter conditions, work the user had to do, a claim
that had to be corrected, a quiet failure.

Report a capsule of at most 5 bullets, then proposals tagged skill, agent or
routine, each with the quote and the approximate time that earned it. Name the
agents that had no user message in the window.

When nothing is worth proposing, call routine_no_update and send no message.

After the report, save the time with remember as "<window memory>".
```

## Check before saving

- the routine is named `transcript-healthcheck`
- its schedule is the one the owner picked, default weekdays at `<time>`
- no `<placeholder>` is left in the instruction
- `list_routines` shows exactly one routine that runs this skill
