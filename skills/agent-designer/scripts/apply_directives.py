#!/usr/bin/env python3
"""Apply the owner's standing directives to one agent workspace.

The block is read from the host's directives file, never from this repository.
Deterministic by construction: the same directives file and the same starting
workspace always produce the same bytes. A second run changes nothing.

    python3 scripts/apply_directives.py <workspace-dir> <Name> [--check]

Exit 0 applied or already correct, 1 error, 3 a character sheet is present,
4 the directives file is missing, 5 out of date (--check only).
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
NOTES_TEMPLATE = SKILL_DIR / "references" / "notes-template.md"
NOTES_NAME = "_my_agent_notes.md"
NOTES_SECTIONS = ["Working habits", "Lessons", "Open threads", "Local facts"]
ROLE_START = "# Role Specifics"
STRAY_WORDS = ("character", "persona", "karakter")


def load_block(cfg):
    path = pathlib.Path(cfg["directives_path"])
    if not path.is_file():
        return None, path
    text = path.read_text(encoding="utf-8").strip("\n")
    if not text.startswith("# "):
        return None, path
    return text, path


def block_start(block):
    return block.splitlines()[0].strip()


def stray_sheets(workspace):
    hits = []
    for path in sorted(workspace.glob("*.md")):
        lowered = path.name.lower()
        if any(word in lowered for word in STRAY_WORDS):
            hits.append(path)
    return hits


def role_stub(name, text=""):
    """Every AGENTS.md ends with a role section, so refresh can always split."""
    if ROLE_START in text:
        return text
    return text.rstrip("\n") + f"\n\n{ROLE_START}: {name}\n"


def render_new(name, cfg, block):
    header = f"# Standing Directives ({name})\n\n{cfg['header_note']}\n\n"
    return role_stub(name, header + block + "\n")


def ensure_notes(workspace, name):
    notes = workspace / NOTES_NAME
    if notes.is_file():
        return notes, False
    template = NOTES_TEMPLATE.read_text(encoding="utf-8").replace("<Name>", name)
    notes.write_text(template, encoding="utf-8")
    return notes, True


def check_notes(notes, name):
    problems = []
    text = notes.read_text(encoding="utf-8")
    if f"# Agent Notes: {name}" not in text:
        problems.append(f"title should read '# Agent Notes: {name}'")
    found = [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]
    if found != NOTES_SECTIONS:
        problems.append(f"sections are {found}, expected {NOTES_SECTIONS}")
    return problems


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("workspace")
    ap.add_argument("name")
    ap.add_argument("--check", action="store_true",
                    help="report drift, change nothing")
    args = ap.parse_args(argv)

    try:
        cfg = config.load()
    except config.ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        return 1

    block, block_path = load_block(cfg)
    if block is None:
        print(f"ASK: write the standing directives first at {block_path}, "
              "together with the owner, then run this again.")
        return 4

    workspace = pathlib.Path(args.workspace).expanduser()
    if not workspace.is_dir():
        print(f"error: workspace not found: {workspace}")
        return 1

    strays = stray_sheets(workspace)
    if strays:
        print(f"error: character sheet found in {workspace}")
        for path in strays:
            print(f"  {path.name}")
        print("error: the person belongs in the profile description only.")
        print("error: move what the profile lacks into it, then delete the sheet.")
        return 3

    marker = block_start(block)
    if marker.startswith("# Standing Directives"):
        print("error: the first heading cannot start with '# Standing Directives'; "
              "the file header uses that text. Rename the section.")
        return 1
    target = workspace / "AGENTS.md"
    notes, notes_created = ensure_notes(workspace, args.name)
    expected = block.split(marker, 1)[1].strip("\n")

    if target.is_file():
        text = target.read_text(encoding="utf-8")
        if marker in text:
            current = text.split(marker, 1)[1].split(ROLE_START, 1)[0].strip("\n")
            if current == expected:
                print(f"ok: directives already current in {target}")
            else:
                print(f"stale: {target} carries an older block; run "
                      "scripts/refresh_directives.py")
                return 5
        else:
            new = role_stub(args.name, text.rstrip("\n") + "\n\n" + block + "\n")
            if args.check:
                print(f"missing: {target} has no directives block")
                return 5
            target.write_text(new, encoding="utf-8")
            print(f"appended: directives added to existing {target}")

    else:
        if args.check:
            print(f"missing: {target} does not exist")
            return 5
        target.write_text(render_new(args.name, cfg, block), encoding="utf-8")
        print(f"created: {target}")

    print(f"{'created' if notes_created else 'kept'}: {notes}")
    problems = check_notes(notes, args.name)
    for problem in problems:
        print(f"warning: {problem}")

    text = target.read_text(encoding="utf-8")
    tops = sum(1 for line in text.splitlines() if line.startswith("# "))
    print(f"check: {tops} top-level section(s) in {target}")
    print(f"check: {target} is {len(text)} characters")
    print("check: no character sheet in the workspace")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
