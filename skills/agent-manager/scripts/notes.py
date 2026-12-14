#!/usr/bin/env python3
"""Create, check and promote an agent's own notes file.

The template is a promise: one title that carries the name, then the same four
sections in the same order, ten bullets at most each, and no line twice. A note
also holds only what is local to that agent, so a line that already sits in
`AGENTS.md`, or that a second agent wrote too, is a finding.

    python3 scripts/notes.py check [agents-root | workspace] [--quiet] [--json]
    python3 scripts/notes.py create <workspace> [Name]
    python3 scripts/notes.py promote <workspace> "<habit line>" [--rule "<rule>"]

Exit codes: 0 clean or written, 1 error or bad usage, 2 setup required
(missing config or an answer needed), 3 findings from check or a blocked
promote because the rule is not in AGENTS.md yet.
"""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402


def check_one(workspace, cfg, sections):
    """Problems for one workspace, plus its name and bullet count."""
    notes = workspace / fleet.NOTES_NAME
    agents = workspace / fleet.AGENTS_NAME
    name = fleet.workspace_name(workspace)
    if name is None:
        return None, 0, [f"no name in {fleet.AGENTS_NAME} or in the note title"]
    if not notes.is_file():
        return name, 0, [f"no {fleet.NOTES_NAME}"]
    notes_text = notes.read_text(encoding="utf-8")
    agents_text = agents.read_text(encoding="utf-8") if agents.is_file() else ""
    problems = fleet.notes_problems(notes_text, name, agents_text, sections)
    return name, len(fleet.bullet_lines(notes_text)), problems


def command_check(args, cfg):
    root = pathlib.Path(args.target).expanduser() if args.target else pathlib.Path(cfg["agents_root"])
    if not root.is_dir():
        print(f"error: not a directory: {root}")
        return 1
    workspaces = [root] if (root / fleet.AGENTS_NAME).is_file() else fleet.agent_dirs(
        root, cfg.get("agent_prefix", "agent-"))
    if not workspaces:
        print(f"no agent workspace under {root}")
        return 1

    sections = fleet.sections_of(
        fleet.template_path(cfg).read_text(encoding="utf-8"))
    failed = 0
    rows = []
    for workspace in workspaces:
        name, bullets, problems = check_one(workspace, cfg, sections)
        rows.append({"workspace": str(workspace), "name": name,
                     "bullets": bullets, "problems": problems})
        if problems:
            failed += 1
            if not args.quiet and not args.json:
                for problem in problems:
                    print(f"notes: {name or workspace.name}: {problem}")
        elif not args.quiet and not args.json:
            print(f"notes ok: {name}")

    shared = []
    owners = fleet.note_owners(root, sections, cfg.get("agent_prefix", "agent-"))
    for key, names in sorted(owners.items()):
        if len(set(names)) > 1:
            failed += 1
            shared.append({"line": key, "owners": sorted(set(names))})
            if not args.quiet and not args.json:
                print(f"notes: {' and '.join(sorted(set(names)))}: same line in "
                      f"both: {key[:60]}")

    if args.json:
        print(json.dumps({"root": str(root), "agents": rows, "shared": shared,
                          "failed": failed}, indent=2))
    elif failed and not args.quiet:
        print(f"notes shape: {failed} finding(s)")
    return 3 if failed else 0


def command_create(args, cfg):
    workspace = pathlib.Path(args.target).expanduser()
    if not workspace.is_dir():
        print(f"error: workspace not found: {workspace}")
        return 1
    name = args.name or fleet.workspace_name(workspace)
    if not name:
        print("ASK: which name does this workspace belong to? Pass it as the "
              "second argument.")
        return 2
    notes = workspace / fleet.NOTES_NAME
    if notes.is_file():
        print(f"kept: {notes}")
        return 0
    template = fleet.template_path(cfg)
    if not template.is_file():
        print(f"error: template not found: {template}")
        return 1
    notes.write_text(template.read_text(encoding="utf-8").replace("<Name>", name),
                     encoding="utf-8")
    print(f"created: {notes}")
    return 0


def command_promote(args, cfg):
    """Move one habit out of the note once its rule is already in AGENTS.md.

    The order matters: the rule is written first, so the fleet never carries the
    same rule twice, even for a moment.
    """
    workspace = pathlib.Path(args.target).expanduser()
    notes = workspace / fleet.NOTES_NAME
    agents = workspace / fleet.AGENTS_NAME
    if not notes.is_file() or not agents.is_file():
        print(f"error: {workspace} needs both {fleet.AGENTS_NAME} and "
              f"{fleet.NOTES_NAME}")
        return 1

    habit = fleet.text_key(args.habit)
    rule = fleet.text_key(args.rule or args.habit)
    agents_text = agents.read_text(encoding="utf-8")
    rules = {fleet.text_key(line) for line in fleet.bullet_lines(agents_text)}
    # A rule usually gains a bold label when it is written up, so the habit may
    # sit inside a longer bullet. A short habit is never accepted by containment.
    matched = [key for key in rules
               if key == rule or (len(rule) >= 40 and rule in key)]
    if not matched:
        print("blocked: the rule is not in AGENTS.md yet")
        print(f"  add it under {cfg['role_heading']} first, then run promote again")
        print("  if the wording changed, pass the new rule with --rule")
        return 3

    lines = notes.read_text(encoding="utf-8").splitlines()
    section = None
    kept = []
    removed = 0
    for line in lines:
        if line.startswith("## "):
            section = line[3:].strip()
        if (section == "Working habits" and line.strip().startswith("- ")
                and fleet.text_key(line) == habit and not removed):
            removed = 1
            continue
        kept.append(line)

    if not removed:
        print("blocked: that line is not in 'Working habits'")
        print("  a habit is promoted from that section only; check the wording")
        return 3

    notes.write_text("\n".join(kept).rstrip("\n") + "\n", encoding="utf-8")
    print(f"moved: one line out of {notes}")
    print(f"check: rule already present in {agents}")
    return 0


def main(argv):
    ap = config.Parser()
    sub = ap.add_subparsers(dest="command", required=True,
                                   parser_class=config.Parser)

    check = sub.add_parser("check", help="check the shape of every note")
    check.add_argument("target", nargs="?")
    check.add_argument("--quiet", action="store_true")
    check.add_argument("--json", action="store_true")

    create = sub.add_parser("create", help="write a notes file from the template")
    create.add_argument("target")
    create.add_argument("name", nargs="?")

    promote = sub.add_parser("promote", help="remove a habit once its rule exists")
    promote.add_argument("target")
    promote.add_argument("habit")
    promote.add_argument("--rule")

    args = ap.parse_args(argv)
    cfg = config.require()
    if cfg is None:
        return 2

    if args.command == "check":
        return command_check(args, cfg)
    if args.command == "create":
        return command_create(args, cfg)
    return command_promote(args, cfg)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
