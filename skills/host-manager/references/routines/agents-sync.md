---
name: host-manager-agents-sync
check: host-manager-agents-gate.sh
gate: agents_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "daily", "time": "08:45"}
pointer: |
  Agents sync, run from the host-manager skill.

  Read {{spec_path}} and follow it exactly: the one command this pass runs, the
  report shape and the quiet case.

  Only the agents folder in the hosts repository clone is written. When nothing
  differs, call openbot.routine_no_update and send no message.
---

# Procedure: sync the agents folder into the hosts repository

The routine's gate runs `scripts/agents_gate.py` before this turn and wakes the
agent only when this host's agents folder in the hosts repository clone differs
from the live server. Nothing else is checked or changed here.

## Where the values come from

`{{skill_dir}}` is the installed host-manager folder this file came from. The
skill's own config carries `host_name`, `hosts_repo`, `hosts_remote` and the
paths; never borrow a path or host name from another machine.

## Run

1. From `{{skill_dir}}` run:

   ```bash
   bin/hm agents sync --push
   ```

   It rewrites only hosts/<name>/agents/ and commits that folder. `--push`
   opens or updates one pull request on `<host>/agents`. It does not push main
   and it does not merge. On a real sync it exits 0 and prints the commit
   message, the branch, and a `request` line with the pull request URL.

2. If it exits 0 and printed `in sync: nothing to write or remove`, call
   `openbot.routine_no_update` and send no message.

3. If it exits 0 after syncing, call `openbot.routine_no_update` and send one
   short Turkish line: how many agent folders were written, and the pull
   request URL from the `request` line. Do not merge.

4. On a nonzero exit, send one short Turkish sentence with the error line the
   command printed (a missing config, a secret refusal, a red doctor, or a
   failed publish) and stop. Do not edit files, do not retry with another
   path, and never write to host.json or docker.
