# Routine health

`scripts/routine_health.py` reads the local OpenBot store read-only and reports
what to change without touching a routine. The weekly fleet audit runs it, and
the owner can ask for it on demand.

```bash
python3 scripts/routine_health.py --check
python3 scripts/routine_health.py --json
```

Findings:

- Too frequent: an active schedule that runs more often than hourly (more than 24
  runs a day).
- Long chat: an agent's main chat has 500 or more messages (`--long-chat`
  changes the count). One finding names every active routine that shares that
  chat.
- No quiet case: an active instruction never says to stay quiet when nothing
  changed.
- Dead or duplicate: a routine paused 30 days or more, two active routines with
  the same name or instruction, or an active routine with no schedule or webhook.

When several routines of one agent share a flag, the script reports that flag
once, with the count and the names. Two findings for the same routine stay
separate. Exit 0 means clean (or reported without `--check`), 2 means the chat
store is missing or not configured, 3 means findings with `--check`. The owner
picks fixes and applies them with `update_routine` or `delete_routine`.
