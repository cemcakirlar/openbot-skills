#!/usr/bin/env python3
"""Apply the owner's standing directives to one agent workspace.

The block is read from the host's directives file, never from this repository.
Deterministic by construction: the same directives file and the same starting
workspace always produce the same bytes, so a second run changes nothing.

    python3 scripts/apply_directives.py <workspace> [Name] [--check]

Exit codes: 0 applied or already current, 1 error or bad usage, 2 setup required
(missing config, missing directives file, or a name answer needed), 3 a
character sheet is present, 5 out of date (with --check, writes nothing).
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


def role_stub(name, text, role_heading):
    """Every AGENTS.md ends with a role section, so refresh can always split."""
    if role_heading in text:
        return text
    return text.rstrip("\n") + f"\n\n{role_heading}: {name}\n"


def render_new(name, cfg, block, role_heading):
    header = f"# Standing Directives ({name})\n\n{cfg['header_note']}\n\n"
    return role_stub(name, header + block + "\n", role_heading)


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

    block, block_path = fleet.block_text(cfg)
    if block is None:
        print(f"ASK: write the standing directives first at {block_path}, "
              "together with the owner, then run this again.")
        return 2

    marker_text = fleet.marker(block)
    if marker_text.startswith("# Standing Directives"):
        print("error: the first heading cannot start with '# Standing Directives'; "
              "the file header uses that text. Rename the section.")
        return 1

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
    expected = block.split(marker_text, 1)[1].strip("\n")

    if target.is_file():
        text = target.read_text(encoding="utf-8")
        if marker_text in text:
            parts = fleet.split_agents_md(text, marker_text, role_heading)
            if parts is None:
                print(f"error: {target} has the block or the role section more "
                      "than once; fix it by hand first")
                return 1
            current = parts[1].split(marker_text, 1)[1].strip("\n")
            if current == expected:
                print(f"ok: directives already current in {target}")
            else:
                print(f"stale: {target} carries an older block; run "
                      "scripts/refresh_directives.py")
                return 5
        else:
            new = role_stub(name, text.rstrip("\n") + "\n\n" + block + "\n",
                            role_heading)
            if args.check:
                print(f"missing: {target} has no directives block")
                return 5
            target.write_text(new, encoding="utf-8")
            print(f"appended: directives added to existing {target}")
    else:
        if args.check:
            print(f"missing: {target} does not exist")
            return 5
        target.write_text(render_new(name, cfg, block, role_heading), encoding="utf-8")
        print(f"created: {target}")

    note = workspace / fleet.NOTES_NAME
    if not note.is_file():
        if args.check:
            print(f"missing: {note}")
            return 5
        ensure_notes(workspace, name, cfg)
        print(f"created: {note}")
    else:
        print(f"kept: {note}")
        sections = fleet.sections_of(
            fleet.template_path(cfg).read_text(encoding="utf-8"))
        for problem in fleet.notes_problems(
                note.read_text(encoding="utf-8"), name,
                target.read_text(encoding="utf-8"), sections):
            print(f"warning: {problem}")

    text = target.read_text(encoding="utf-8")
    tops = sum(1 for line in text.splitlines() if line.startswith("# "))
    print(f"check: {tops} top-level section(s) in {target}")
    print(f"check: {target} is {len(text)} characters")
    print("check: no character sheet in the workspace")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
