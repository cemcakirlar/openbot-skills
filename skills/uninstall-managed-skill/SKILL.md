---
name: uninstall-managed-skill
description: "Reads the per-skill ownership manifests under openbot-config/skills/, lists registered, orphaned and unregistered skill data, and removes one managed skill folder after a dry run with --yes."
---

# Uninstall Managed Skill

Outcome: one managed skill's host data under `<Shared>/openbot-config/skills/<slug>/`
is removed as a whole, or listed first without changing anything, even when the
skill's own folder is already gone. Host-wide data under `openbot-config/host/`
is never touched.

## When to use

- A skill with a setup step needs to be removed from this host together with
  its config, state and scratch data.
- A skill was uninstalled earlier and its data folder may still be left behind.
- The owner asks what managed skill data exists on this host or what is orphaned.

Not for removing the installed skill itself from an agent: that is OpenBot's
Skills panel. Not for deleting routines: this script only reports them, and the
agent removes them through OpenBot's routine tools.

## Layout this skill manages

```text
<Shared>/openbot-config/
├── host/                       # host-wide data, never owned by a skill
│   └── directives.md
└── skills/
    └── <slug>/
        ├── manifest.json       # ownership record written by setup
        ├── config.json
        ├── state/
        └── temp/
```

A valid manifest carries `schema_version: 1`, `slug`, `registered_at`, `owned`
(paths relative to `skills/<slug>/`), `shared_refs` (host files read but never
deleted) and `routine_patterns`.

## Commands

```bash
python3 scripts/uninstall.py list
python3 scripts/uninstall.py inspect <slug>
python3 scripts/uninstall.py uninstall <slug>          # dry run: lists only
python3 scripts/uninstall.py uninstall <slug> --yes    # deletes skills/<slug>/
python3 scripts/uninstall.py --shared-root <Shared path> list
```

All commands accept `--json`. `--agents-root <path>` overrides where installed
agents are looked up when the agents folder is not beside `Shared`.

Exit codes: `0` success, including a dry run; `1` error, bad usage or unknown
slug; `2` the shared config root is missing or ambiguous.

## Procedure

1. Run `list` first. It compares `skills/*/` with the skills installed in the
   agents folders and labels each entry:
   - `registered`: installed on an agent and carrying a valid manifest.
   - `orphan`: data folder exists but no agent has that skill installed.
   - `unregistered`: installed, data folder exists, but `manifest.json` is
     missing or invalid.
   - `invalid-manifest`: the manifest exists but fails validation.
2. Run `inspect <slug>` or `uninstall <slug>` without `--yes`. Show the owner
   the files, count, size and routine candidates that will be removed.
3. Run `uninstall <slug> --yes` only after the owner agrees to delete that
   skill's data. It removes `<shared>/openbot-config/skills/<slug>/` only, after
   checking the slug, the manifest and that no path escapes through `..` or a
   symlink. `host/`, other skill folders and the installed skill copy are never
   touched.
4. Delete routines that reference the removed skill through OpenBot's routine
   tools. The script prints candidate routine launchers found in agent
   `scripts/` folders; routines themselves live in OpenBot's own store, which
   this script never edits.

## Failure paths

- No shared root, or more than one candidate: print `ASK:` and exit `2`; ask for
  `--shared-root <Shared path>`.
- Unknown slug, path traversal attempt, symlinked folder or invalid manifest:
  print the reason and exit `1`; delete nothing.
- Already missing folder: report `nothing to remove` and exit `1`.
- Routine launchers still present after deletion: the data removal succeeded;
  report them by name and remove the routines with OpenBot's routine tools.

## Done means

`list` no longer shows `<slug>`, `skills/<slug>/` is absent, `host/` is
unchanged, and any routines that referenced the skill are deleted or named to
the owner.
