---
name: skill-deprecation-handoff
description: "Retire a skill that a successor replaces without breaking the gate or leaving a live reference behind: a one-line deprecation marker in three places, removal tied to the first real run of the successor, live pointers repointed, and a dated fallback that asks the owner instead of deleting alone. Use when one skill takes over another skill's job."
---

# Skill deprecation handoff

Outcome: the old skill stays readable and findable until the successor has
proven itself on a real run, then it leaves in one change that breaks no gate,
no routine and no profile.

## When to use

- A skill is replaced: the new one does the same job, or a wider one, under a
  new name.
- Not for a wording fix or a new section in the same skill. That is an edit,
  and the successor keeps its name.
- Not for removing a skill nobody replaced. That is a plain deletion, and the
  owner decides it.

## Procedure

1. **Fix the successor's name once.** Use the same name everywhere: folder,
   frontmatter `name:`, config file, command paths, README catalog, CHANGELOG.
   Do not invent a second name for the transition; two names split every
   reference that follows.
2. **Keep the old folder in the same change.** Do not delete it while the
   handoff is open. Two versions are a deliberate exception with an end
   condition, and the exception is written down with it, otherwise it becomes
   permanent double maintenance.
3. **Write the marker as one line in three places.** In the old `SKILL.md`
   directly under the title, as a blockquote:
   `> Deprecated: superseded by <new-name>. Kept until the first successful run, then removed.`
   In the README catalog row, as a suffix: `(deprecated, use <new-name>)`.
   In `CHANGELOG.md` under `Unreleased` as a `### Deprecated` entry. One line per
   place; the same sentence retold at length in three places drifts apart.
4. **Leave the frontmatter alone.** Do not add `deprecated: true` or another
   custom key. OpenBot's skill frontmatter contract allows only `name`,
   `description` and optional `example-prompt`; other keys are unsupported when
   the skill is installed or shared, and the repository gate rejects them so
   every skill stays OpenBot-compatible. The marker lives in the body blockquote
   where people and the fleet audit read it.
5. **Tie removal to the successor's first real run.** Create or update a real
   agent with the successor, read it back, and check what landed. Set a dated
   fallback: when that date arrives and the successor still has not run, ask the
   owner. Never delete the old folder on a date alone.
6. **Repoint every live reference.** Routines, the directives file, note files,
   agent profiles, `AGENTS.md`. A routine whose target sits in the removed
   folder keeps running against an empty path, and it reports success.
7. **Rehearse before writing real files.** Make the per-run folder with
   `python3 scripts/scratch.py new` from this skill's folder; it creates
   `<Shared>/openbot-config/skills/skill-deprecation-handoff/temp/<run>/` and
   prints the path, and `python3 scripts/scratch.py clean <run-dir>` removes it
   in a `finally` step. Never use the operating system temp folder or a user
   cache folder; if the root is missing or ambiguous, answer with
   `--shared-root <Shared path>`. Run the successor's scripts against that
   folder with an isolated `OPENBOT_SKILLS_HOME` inside the run folder, and use
   the check mode of the write step so it reports drift without writing. Real
   writes happen only with the owner's approval.
8. **Run the gate, do not adjust it.** `python3 scripts/doctor.py` must be
   green. Fixture cases must accept the new commands and still reject the
   forbidden paths; a gate with only one direction rots quietly.
9. **One wave, one merge.** Keep the marker, the repointing and any config change
   in one change. A version tag is the owner's decision unless the repository
   says otherwise.

## Failure paths

- **Gate red:** take back the unsupported frontmatter key or the placeholder
  that broke it and fix the rule. Never relax the gate to let a deprecation
  through.
- **Old name still referenced:** report the remaining matches with their paths
  instead of declaring the handoff done.
- **Successor has not run yet:** keep the old folder, and say in one line what
  is waiting and what triggers the removal.

## Done means

- A table of what was added, what stayed, what was removed and what is installed
  where.
- A search for the old name, with the remaining matches listed, or a clean zero.
- The audit numbers and the gate line quoted as printed.
- The deliberate no-ops named: no deletion, no tag, no owner decision taken
  silently.
