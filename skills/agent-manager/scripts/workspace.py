#!/usr/bin/env python3
"""Prepare one agent workspace: its role section and its own notes file.

The owner's standing rules block is host policy and lives with the machine's host
checks, not here. This script writes only what belongs to the teammate: the
`# Role Specifics: <Name>` section at the end of `AGENTS.md`, and
`_my_agent_notes.md` from the template. Deterministic by construction: a second
run changes nothing.

    python3 scripts/workspace.py <workspace> [Name] [--check]

Exit codes: 0 prepared or already current, 1 error or bad usage, 2 setup required
(missing config or a name answer needed), 3 a character sheet is present, 5 out
of date (with --check, writes nothing).
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402

STRAY_WORDS = ("character", "persona", "karakter")


def stray_sheets(workspace):
    hits = []
    for path in sorted(workspace.glob("*.md")):
        if any(word in path.name.lower() for word in STRAY_WORDS):
            hits.append(path)
    return hits


OWNERSHIP_NOTE = (
    "# Agent rules for {name}\n\n"
    "Only the `{role}: {name}` section below belongs to you and may be edited by you.\n"
    "Every other section of this file is read-only for you and owned by the host or the owner.\n\n"
)


def ensure_role_stub(name, text, role_heading):
    return text.rstrip("\n") + f"\n\n{role_heading}: {name}\n"


def new_agents_text(name, role_heading):
    return OWNERSHIP_NOTE.format(name=name, role=role_heading) + f"{role_heading}: {name}\n"


def ensure_notes(workspace, name, cfg):
    notes = workspace / fleet.NOTES_NAME
    if notes.is_file():
        return notes, False
    template = fleet.template_path(cfg).read_text(encoding="utf-8")
    notes.write_text(template.replace("<Name>", name), encoding="utf-8")
    return notes, True


def main(argv):
    ap = config.Parser()
    ap.add_argument("workspace")
    ap.add_argument("name", nargs="?")
    ap.add_argument("--check", action="store_true",
                    help="report drift, change nothing")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return 2

    workspace = pathlib.Path(args.workspace).expanduser()
    if not workspace.is_dir():
        print(f"error: workspace not found: {workspace}")
        return 1

    name = args.name or fleet.workspace_name(workspace)
    if not name:
        print("ASK: which name does this workspace belong to? Pass it as the "
              "second argument.")
        return 2

    strays = stray_sheets(workspace)
    if strays:
        print(f"error: character sheet found in {workspace}")
        for path in strays:
            print(f"  {path.name}")
        print("error: the person belongs in the profile description only.")
        print("error: move what the profile lacks into it, then delete the sheet.")
        return 3

    role_heading = cfg["role_heading"]
    target = workspace / fleet.AGENTS_NAME
    if target.is_file():
        text = target.read_text(encoding="utf-8")
        count = text.count(role_heading)
        if count > 1:
            print(f"error: {target} carries {role_heading!r} {count} times; "
                  "fix it by hand first")
            return 1
        if count == 0:
            if args.check:
                print(f"missing: {target} has no {role_heading} section")
                return 5
            target.write_text(ensure_role_stub(name, text, role_heading), encoding="utf-8")
            print(f"appended: role section added to existing {target}")
        else:
            print(f"ok: role section already present in {target}")
    else:
        if args.check:
            print(f"missing: {target} does not exist")
            return 5
        target.write_text(new_agents_text(name, role_heading), encoding="utf-8")
        print(f"created: {target}")

    note = workspace / fleet.NOTES_NAME
    if not note.is_file():
        if args.check:
            print(f"missing: {note}")
            return 5
        ensure_notes(workspace, name, cfg)
        print(f"created: {note}")
    else:
        if not args.check:
            print(f"kept: {note}")
        sections = fleet.sections_of(
            fleet.template_path(cfg).read_text(encoding="utf-8"))
        for problem in fleet.notes_problems(
                note.read_text(encoding="utf-8"), name,
                target.read_text(encoding="utf-8"), sections):
            print(f"warning: {problem}")

    text = target.read_text(encoding="utf-8")
    print(f"check: role section in {target} ({len(text)} characters)")
    print("check: no character sheet in the workspace")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
