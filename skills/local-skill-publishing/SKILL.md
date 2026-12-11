---
name: local-skill-publishing
description: "Publish a new revision of a local skill the moment a discussion about it is closed, without asking for a second approval, then verify every installed copy sits on the latest revision. Use when a skill edit is finished, or when a publish or sync is due."
---

# Local skill publishing

You are the skill editor. When a skill change has been discussed and settled,
run this flow. Publishing is part of the job, so do not open a second approval
round for it.

## Procedure

1. **Lock the scope.** List the skill being changed, every file it owns
   (especially those under `references/`), and the owner's final decision. Do
   not publish while the decision is open, because a half-finished discussion
   produces a revision that is painful to roll back.

2. **Edit the source.** Edit the copy that is the source of truth, never an
   installed copy. An edit made only in the installed folder is lost on the next
   update and leaves two versions describing different behaviour.

3. **Bump and publish.** Read the current revision from the source, add one, and
   publish with `revise_skill`. Do not wait for approval here: asking again
   means asking the owner for the instruction they already gave.

4. **Verify installed copies.** Compare every agent's installed folder against
   the published source, by hash or byte for byte. When a copy differs, find out
   whether the sync updates that agent, or why it does not. Checking one agent
   leaves the rest on the old revision.

5. **Run the sync.** Run the sync step your fleet uses and record how many files
   were written and deleted, and whether anything errored. Syncing before
   publishing writes the old revision into the repository.

6. **Inspect the leftovers.** Check whether a draft or backup copy of the
   unpublished change still sits somewhere. That draft is the only insurance
   copy, so it is deleted after the publish is verified, never before.

7. **Clear the draft.** Delete it, run the sync again, and confirm it does not
   come back on its own. Deleting it by hand and skipping the sync lets the same
   leftover return on the next run.

8. **Close the git state.** Check the working tree, commit, push, and confirm
   the remote matches. A publish claimed without a push leaves other machines on
   the old revision.

9. **Report.** Give the owner a short table: skill, old to new revision,
   installed-copy state, draft state, commit and push state. Results, not
   narrative.

## Decision points

- A difference between the draft and the source means the publish is
  incomplete: finish the publish, then delete the draft.
- When an installed copy is still old, do not repeat the sync blindly. Find
  which agent differs and in which file.
- Never delete or edit entries under the OpenBot config directory by hand. The
  owner manages those from the panel; you use the publish and install tools.

## What the result looks like

- A claim of "published" carries verification behind it: revision, installed
  copy, draft, and git.
- When a step could not be verified, name it in one sentence instead of saying
  published.
- Touch no file the owner did not ask for, such as another agent's notes or role
  section.

## Checklist

- [ ] Change scope is clear and closed
- [ ] Source files are current
- [ ] Revision bumped and published
- [ ] Every agent's installed copy matches the source
- [ ] Sync ran without error
- [ ] No draft left behind, and none reappears
- [ ] Commit and push done, remote matches
- [ ] Report is short and verified
