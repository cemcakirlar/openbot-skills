# Routine runs

A clock or webhook wake is already a row in the run table. Read that row.
The fleet window can still show the same wake as a person, because the agent
thread stored it as a user message.

```bash
python3 scripts/routine_runs.py --since 2026-12-16T20:40
python3 scripts/routine_runs.py --since 2026-12-16T20:40 --json
python3 scripts/routine_runs.py --since 2026-12-16T20:40 --check
```

Only a scheduled run, or a webhook run, is read. A manual run and a test run
are left out. A run is marked `stored as user` when a user message arrives
within three minutes and its text is the instruction, ignoring one trailing
newline. The same message marks only one run. Empty instructions are never
matched. `--since` accepts `Z`, a space, or a numeric offset and means that
instant in UTC. The report prints the name, kind, status and time. It does
not print the instruction or the message.

`--check` exits 3 when any run in the window was stored as a person. Exit 0
means the window was reported and none were. Exit 1 is a bad `--since`. Exit
2 means the chat store is missing or not configured.

The script does not edit a routine, a message or a webhook route.
