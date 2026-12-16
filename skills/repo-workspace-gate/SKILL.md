---
name: repo-workspace-gate
description: "Keep repository work inside the agent's own developer/<repo> clone: a gate script resolves and checks the target checkout, refuses shared copies and other agents' folders with the allowed path, tests itself, and can install a pre-commit hook in an own clone."
---

# Repo workspace gate

Outcome: repository work happens in this agent's own
`<workspace>/developer/<repo>` checkout; any other target is refused before a
write with one line naming the allowed clone path.

## When to use

- Before any write to a repository clone: clone, edit, branch, commit, push or
  a script that updates tracked files.
- When setting up a fresh clone, install its pre-commit hook so commits from
  that clone pass the same gate even when run by hand.
- Not for reading files. Host-level record and mirror clones are outside this
  gate's scope; see Coverage below.

## Procedure

1. **Check the target first.** Run the gate from the installed skill, passing
   the target path and repository name (or `--repo <name>` alone before the
   clone exists):

   ```bash
   python3 scripts/check.py check <path> [--repo <name>] [--workspace <path>]
   python3 scripts/check.py check --repo <name>
   ```

   Exit 0 prints `ok: ... is this agent's checkout (<allowed>)`. Exit 3 prints
   one line `refused: <target> is <reason>; allowed clone path: <allowed>` and
   the write must stop. Exit 2 prints an `ASK:` line when the workspace or
   repository name cannot be resolved.
2. **Use the allowed clone.** The only allowed path is
   `<workspace>/developer/<repo>` (or a path inside it). If it does not exist
   yet, clone into that printed path instead of the refused target.
3. **Install the commit hook in every own clone.**

   ```bash
   python3 scripts/hook.py install <repo>
   python3 scripts/hook.py status <repo>
   python3 scripts/hook.py remove <repo>
   ```

   The hook lives only in the own clone's `.git/hooks/pre-commit`, calls
   `check.py`, and refuses a moved or shared clone. An existing hook that this
   gate did not write is left alone unless `--force` is passed.
4. **Call it from owning skills and routines.** Any skill or routine that
   writes a repository runs `check.py` (or the hook) before its first write and
   aborts on exit 3. The `check.py` path is the gate's own location under the
   installed skill; pass the same `--workspace` the routine runs from when it
   cannot be derived from the script path. `--json` returns the same result as
   fields (`ok`, `repo`, `workspace`, `target`, `allowed`, `reason`).

## Enforcement layers and coverage

| Layer | What installs it | What it catches | Where it stops |
| --- | --- | --- | --- |
| Gate script | every owning skill, routine or agent calls `check.py` before a repository write | any caller that runs the gate with a target outside `<workspace>/developer/<repo>` | direct shell commands or editors that never call the gate |
| Pre-commit hook | `hook.py install <repo>` in each own clone | commits made from that clone, including by hand | edits outside git commits, `--no-verify`, or a hook deleted or bypassed |
| No workspace config | none; the workspace comes from `OPENBOT_AGENT_WORKSPACE`, the installed skill path, or `--workspace` | a moved or misinstalled skill fails with `ASK:` rather than guessing | a caller running from another workspace without `--workspace` |

What the gate does not cover, deliberately visible:

- It does not intercept file writes by itself; a caller that skips the check and
  the hook is not stopped.
- Host-level inventory and mirror clones configured by host manager or sync
  routines are machine records, not an agent's `developer/<repo>` checkout, so
  this gate refuses them as shared copies; those owners write their configured
  clone directly and are not governed by this skill.
- It never moves, copies or deletes a clone. When a target is refused, the
  caller clones or works in the allowed path instead.

## Failure paths

- Workspace not found or repository name missing: print an `ASK:` line and
  exit 2; pass `--workspace <path>` or `--repo <name>`.
- Repository name with path separators or `..`: exit 1 as bad usage.
- Shared copy, another agent's folder, another repository or any path outside
  the own checkout: exit 3 with one refused line naming the allowed path.
- Hook install on a missing own clone: exit 2; install never creates a clone.

## Done means

- `python3 scripts/check.py check <own-clone> --repo <repo>` exits 0 and names
  the allowed checkout.
- A shared copy and another agent's clone each exit 3 with `allowed clone path:`
  and the own checkout path.
- `python3 scripts/hook.py install <repo>` writes a managed hook in the own
  clone; status reports it and remove deletes only a managed hook.
- `python3 scripts/selftest.py` passes its own-clone, shared-copy, other-agent,
  JSON-output and hook cases.
