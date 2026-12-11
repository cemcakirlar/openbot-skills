---
name: marketplace-skill-forking
description: "Fork an installed marketplace skill into an editable local copy when its behaviour must change, swap the marketplace version out cleanly, and keep one tracked copy. Use when a marketplace skill needs an edit, a routine or workflow contradicts its instructions, or an update would overwrite a needed fix."
---

# Marketplace skill forking

Turn a marketplace skill that needs changing into a local fork you own, without
leaving two versions installed or a gap between them.

A marketplace skill is read-only by design: an update replaces its folder, so an
edit made inside it is lost. Fork only when the behaviour must actually change.
If the skill works, leave it alone.

## Decide before forking

- **Behaviour must change.** Fork.
- **A routine, prompt or tool already overrides the skill's text.** Fork as
  well, because the override drifts and the skill keeps giving the wrong
  instructions to every other caller.
- **Only a preference or a one-off task differs.** Do not fork. Say the plain
  instruction instead.
- **The origin is already a local skill you own.** Do not fork. Use
  `revise_skill` on it.

## Steps

1. **Read the source.** Call `list_local_skills`, then `read_local_skill` for the
   entry, and read the installed folder under `.agents/skills/<slug>` or
   `.claude/skills/<slug>`. Note the revision, the file list, and every place the
   wrong instruction appears. Read the whole file before editing: one changed
   sentence can contradict another section.
2. **Copy, never edit in place.** Create `skills/<slug>/` in the workspace and
   copy the installed folder into it. Keep any `LICENSE.txt`, `NOTICE.txt` and
   attribution file as they are, and add one line naming the marketplace skill it
   came from. Never edit the installed copy: an update overwrites it and the fork
   then has no source.
3. **Make the edit in the copy.** Change the sentence that is wrong instead of
   adding a correction line next to it, so each rule is stated once. Remove steps
   that no longer apply rather than marking them optional.
4. **Remove the marketplace version first.** Call `read_agent` for its skill id,
   then `uninstall_skill` for that id. This frees the slug: the fork is published
   under the same name, and a leftover marketplace install blocks the folder name
   and fails the install. Keep that order, so the gap between the two installs
   lasts one call.
5. **Publish and install the fork.** Call `create_skill` with the
   workspace-relative folder path. It saves to the shared library and installs
   for you. If only the install half fails after the save, retry
   `install_local_skill` by id; never create a duplicate.
6. **Repoint the callers.** Update every routine, profile or workflow that
   relied on the old text with `update_routine` or the matching tool, and say
   which ones changed. A routine still pointing at marketplace behaviour keeps
   producing the old output.
7. **Verify.** Call `read_agent` and `list_local_skills`. Confirm one install of
   that slug, the expected revision, and no update badge for the marketplace
   version. Open the installed `SKILL.md` and check the changed sentence is
   there.

## Constraints

- One slug, one copy. Never keep the marketplace version installed beside the
  fork.
- Library revisions are additive: later edits go through `revise_skill` with the
  revision you read, never through the installed folder.
- Do not delete library folders with shell commands. The owner removes library
  entries from their panel, because the app's records and the folder must move
  together.
- Do not fork a skill to add private data, credentials, or one agent's
  preferences that other agents should not inherit.

## Done means

The fork is installed and readable, the marketplace version is gone, callers
point at the fork, and the library shows one tracked revision.
