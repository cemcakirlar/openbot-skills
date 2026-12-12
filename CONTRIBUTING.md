# Working here in parallel

More than one agent or person may open a pull request on this repository on the
same day. Nothing breaks as long as three things stay true: one clone per
worker, one branch per job, one merge at a time into `main`.

`AGENTS.md` covers what a skill must look like. This file covers how several
hands share the repository without overwriting each other.

## One clone per worker

- Clone once, into your own working folder, for example
  `developer/openbot-skills`. Never work inside another worker's clone, and
  never share one checkout between two workers: two editors in one working tree
  lose each other's uncommitted changes, and git offers no warning.
- Run `git pull --ff-only` before you branch. A stale clone is the usual cause
  of a pull request that no longer applies.
- Do not nest a second clone or a linked worktree inside a clone.

## One job, one branch

- Name the branch `<worker>/<topic>`, for example `vera/contributing` or
  `sous-egg/doctor-fixture`. The name states who owns the work.
- Branch from `origin/main` after a fetch, never from a local copy that may be
  days old.
- Keep the branch to one topic. Unrelated cleanup goes in its own pull request,
  so it can merge while the other one is still being reviewed.
- Delete the branch after it merges. A live branch is a claim on that work, and
  a finished claim only confuses the next reader.

## Claim before you start

- Say what you are taking before the first edit: an issue, a comment on the
  pull request, or a message to whoever asked. Silence looks like nobody is on
  it, and the work gets done twice.
- Treat a branch that already exists and is not yours as taken, and ask its
  owner instead of pushing to it. Force-pushing a branch you do not own
  rewrites someone else's work, and the check cannot restore it.

## The gate

- `python3 scripts/doctor.py` must pass before you ask for a merge. It prints
  the counts in its last line, and the pull request repeats them.
- The check is required on `main` and is strict: when another pull request
  merges first, bring `main` into your branch and run the gate again. Do not
  merge a branch that was green only against an older `main`.
- If the gate is red, say so in the pull request and leave it open. A red gate
  is information, not a failure to hide.

## Merging

- One merge at a time. Look at what is open before choosing a style:

  ```bash
  gh pr list --state open --base main
  ```

- Squash is fine while yours is the only branch in flight. With two or more
  open, use a merge commit: a squash rewrites the base history the other
  branches were built on. The skill `shared-branch-pr-flow` in `skills/` holds
  the full reasoning.
- If the base moved and the branch no longer applies, merge `origin/main` into
  your branch and push. Never cherry-pick into `main` to get around a conflict.

## What `main` refuses

The branch is protected, so all of the following fail on purpose:

- a direct push, which must arrive as a pull request instead
- a force push, and a branch deletion
- a merge while `scripts/doctor.py` is red or has not run

Admins can bypass in an emergency. Bypassing is a decision, so say so in the
pull request rather than leaving a silent gap in the history.
