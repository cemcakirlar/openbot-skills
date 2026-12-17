# Instruction size

`scripts/instruction_size.py` reads the local OpenBot store read-only and
reports an active routine whose live instruction is longer than a short
pointer. The default line is 1000 characters (`--max` changes it). The
routines this skill owns stay under that by naming a spec file. A channel
routine in the same store is measured too, when that table exists.

```bash
python3 scripts/instruction_size.py --check
python3 scripts/instruction_size.py --json
python3 scripts/instruction_size.py --selftest
```

The report prints the owner, the routine name, the character count and the
line count. It does not print the instruction, and it does not edit a
routine. A paused routine is skipped.

Exit 0 means clean (or reported without `--check`), 2 means the chat store
is missing or not configured, 3 means at least one wide instruction with
`--check`. The fix on every line is the same: keep the live instruction a
short pointer to a spec file.
