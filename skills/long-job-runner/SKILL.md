---
name: long-job-runner
description: "Own waiting and progress for any job that can outlive a turn: detach it, return a stable handle with log path and step counter, report step k/n, heartbeat after configurable silence, and stay quiet on success."
---

# Long job runner

Outcome: a job that outlives a turn has a stable handle, a growing log and a
step counter, and the owner hears progress without having to ask whether work
is still running.

## When to use

- A build, deploy, migration, render batch or other command may take longer than
  one turn, or may go quiet long enough that someone asks what happened.
- You want a log path, milestone count and exit code you can read back later.
- Not for a short command whose result fits in one turn: run it directly.

## Procedure

1. **Start detached.** Pass the command after `--`, the total milestones and a
   heartbeat threshold:

   ```bash
   python3 scripts/job.py start --name deploy --steps 4 --heartbeat 60 -- <command...>
   ```

   The command prints one line like `STEP 2/4 migrating data` at each milestone.
   The runner returns at once with a job id, `step: 0/4` and the log path.
   `start --json` prints that handle as one object, the same fields `status
   --json` reads back, so the next step does not split three lines.
2. **Keep the handle.** Tell the owner the job id and log path when the job
   outlives the turn. Do not poll in a tight loop.
3. **Follow or wait.** `watch` prints `step k/n, log at <path>` for every
   milestone and `heartbeat: no new output for <seconds>s, step k/n, log at
   <path>` whenever the job is silent past the threshold. `wait` is for a caller
   that only needs the result: it stays silent on success and exits with the
   job's own exit code.
4. **Read back.** `status` prints the latest `step k/n` or `done exit=<code>`
   with the log path; `status --json` returns the saved progress object.

## Setup

Run once per machine (or on a new skill install):

```bash
python3 scripts/setup.py
python3 scripts/setup.py --set heartbeat_seconds=90
```

The default heartbeat threshold is 60 seconds. Config lives at
`<Shared>/openbot-config/skills/long-job-runner/config.json`, never inside this
folder; state (`state/jobs/<id>/` with `meta.json`, `progress.json`,
`events.jsonl` and `log.txt`) and scratch work live beside it. Exit codes: 0
configured, 2 one answer needed, 1 error.

## Commands

```bash
python3 scripts/job.py start --name <label> --steps <n> [--heartbeat <seconds>] [--json] -- <command...>
python3 scripts/job.py watch <job-id> [--quiet]
python3 scripts/job.py wait <job-id>
python3 scripts/job.py status <job-id> [--json]
```

- `start --json` prints the saved progress object and nothing else. Without
  it, start still prints the three lines `job:`, `step:` and `log:`.
- `--heartbeat` overrides the configured threshold for one job. When no output
  arrives for that many seconds the worker records a heartbeat event and `watch`
  prints it.
- A milestone is any output line matching `STEP k/n` (case-insensitive, optional
  trailing label). The line still goes to the log unchanged.
- `watch` exits with the job's exit code when the job finishes. `--quiet`
  suppresses milestone and heartbeat lines.
- `wait` prints nothing on success, prints one `job failed exit=<code>, log at
  <path>` line on failure, and exits with the job's own code.

## Failure paths

- No setup config: print the setup command and exit 2.
- Unknown job id, bad step count or non-positive heartbeat: exit 1 with one line.
- The command cannot start: the job is marked failed with exit 127 and the log
  says why.
- A failing command keeps its own exit code in `progress.json`; `wait` and
  `watch` return that code after the log holds all output.

## Done means

- A detached sample job was started with `scripts/job.py start`.
- Its log exists at the printed path and holds the command's output.
- `status --json` shows the final step count, `status` and exit code matching
  the command.
- During a silent gap past the threshold, `watch` printed a heartbeat line with
  the current `step k/n` and log path.
- `python3 scripts/selftest.py` passes its detached run cases.
