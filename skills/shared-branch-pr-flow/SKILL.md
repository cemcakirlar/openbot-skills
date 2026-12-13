---
name: shared-branch-pr-flow
description: "Keep several agents and people working on one repository without losing commits: check open pull requests before opening one, choose the merge style from how many are in flight, protect the base with a ruleset, repair a moved base by merging it into the branch, and use cherry-pick only as a declared rescue. Use whenever a pull request targets a base branch that someone else is also merging into."
---

# Shared branch PR flow

More than one pair of hands on one base branch turns merge style into a
data-loss decision. Pick it per situation, from the open pull request list, not
from habit.

## Why this flow exists

A contributor opened a pull request. It was squash-merged into the base, and
the next pull request from the same branch no longer applied: squash replaced
the contributor's commits with one new commit, so the branch's base history had
vanished. The work was rescued by a cherry-pick into the base by someone else,
and the pull request was closed. Nothing was lost, but the contributor learned
about the outcome from a summary instead of from her own merge.

## Before opening a PR

1. **List what is open.**

   ```bash
   gh pr list --state open --base <branch>
   gh pr list --state open --author @me
   ```

   Two open pull requests on one base is exactly the situation this skill is
   about, so know it before you add a third.

2. **Fetch and branch from the current base.** Branch from `origin/<base>`
   after a fetch, not from a stale local copy.
3. **Keep scope to one topic.** Unrelated cleanup rides in its own pull
   request; a mixed one cannot be merged early when the base is busy.
4. **One clone per worker.** Each worker keeps its own clone and a branch named
   `<worker>/<topic>`; never share a working copy and never write into another
   worker's clone. Two editors in one working tree lose each other's
   uncommitted changes, and git gives no warning.

## Choosing the merge style

| Open PRs on the base | Merge style | Reason |
| --- | --- | --- |
| One, and no other branch in flight | squash is fine | history stays linear, nothing depends on those commits |
| Two or more | merge commit, never squash | squash rewrites the other branches' base history |
| A contributor keeps working on the branch | merge commit | their next commit must keep applying |

Record the choice in the pull request before merging, so the next person does
not have to guess.

**Squash names the merger as author.** Squash always authors the new commit with
the merging account and keeps the branch author only as a `Co-authored-by:`
trailer. That trailer is an accurate record, not an error, so never rewrite the
base history to drop it: the force push it needs breaks every clone and retires
the recorded SHA for a cosmetic gain.

**Rebase only when nobody built on the branch.** Rebase changes every SHA on the
branch, so allow it only for a branch no one else has based work on; while
several branches are in flight, keep it out of the allowed merge methods.

## Protecting the base

Before a second worker starts, protect the base with a repository ruleset:

1. Require a pull request (an approval count of 0 is fine for a solo owner) and
   allow only `squash` and `merge` as merge methods.
2. Require the real status check, such as the repository's gate, and set it
   strict, so a queued pull request must merge the base into itself and rerun
   the gate.
3. Enable `non_fast_forward` and `deletion`; never enable
   `required_linear_history` while merge commits are allowed, because it makes
   that method impossible.
4. Leave the bypass list empty so the direct-push rejection is real. For an
   emergency, disable the rule in the repository settings and re-enable it
   afterwards.
5. Apply it with the provider's API, for example
   `gh api -X POST repos/<owner>/<repo>/rulesets --input ruleset.json`, and read
   the ruleset back to confirm the merge methods and the check name.

Verify the protection with one direct push to the base: it must fail with a
repository-rule violation and leave the base SHA unchanged.

## Repairing a moved base

1. Merge `origin/<base>` into the pull request branch, resolve conflicts in the
   branch, push, wait for checks.
2. If the diff is now empty, close the pull request with a note naming the
   commit that carries the work.
3. Never cherry-pick into the base to get around a conflict: it leaves the pull
   request open and its branch unreconciled, and the next push reintroduces the
   same problem.

## Cherry-pick rules

- A rescue, not a route. Use it only when the author is unavailable and the
  work must ship now.
- Tell the author in the same turn: which commits, which target, and that the
  pull request will be closed.
- Close it with a comment naming the cherry-picked hash, and verify the files on
  the base match the branch.
- Never cherry-pick onto a base where the same files have diverged since; you
  will silently drop the other side.

## Release-owned files

Version files, the changelog, the service worker and the deploy config belong
to whoever publishes. A feature pull request leaves them untouched and says so;
the publisher bumps the version in its own commit after the merge. This keeps
two pull requests from editing the same release lines.

## Done means

The author's work is on the base through a merge they were told about, the pull
request is closed or merged with a comment explaining which path was used, the
base is protected and a direct push was actually rejected, the base builds and
its live version was read back after deploy, and no other open pull request lost
its base.
