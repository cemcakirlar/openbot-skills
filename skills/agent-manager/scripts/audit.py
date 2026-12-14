#!/usr/bin/env python3
"""One table for the fleet's agent files: who exists and where their shape drifted.

Filesystem only, so it costs nothing and works while agents sleep. It reads each
agent's `AGENTS.md` role section and `_my_agent_notes.md`; machine-wide inventory
such as installed skill copies, workspace folders and standing-directive blocks
belongs to the host's own checks and is not repeated here. What this script
cannot see (profiles, models, routines, skills in the app) is read from the live
fleet with `list_agents`, `read_agent` and `list_routines`.

    python3 scripts/audit.py [agents-root] [--json] [--check]

Exit codes: 0 reported, 1 error or bad usage, 2 missing config (run
scripts/setup.py), 3 drift found with --check.
"""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402


def role_bullets(text, role_heading):
    if role_heading not in text:
        return 0
    tail = text.split(role_heading, 1)[1]
    return sum(1 for line in tail.splitlines() if line.startswith("- "))


def inspect(workspace, cfg, sections):
    agents = workspace / fleet.AGENTS_NAME
    notes = workspace / fleet.NOTES_NAME
    name = fleet.workspace_name(workspace) or workspace.name
    row = {"workspace": workspace.name, "name": name,
           "role_bullets": 0, "note_bullets": 0, "problems": []}

    if not agents.is_file():
        row["problems"].append(f"no {fleet.AGENTS_NAME}")
        return row

    text = agents.read_text(encoding="utf-8")
    role_heading = cfg["role_heading"]
    count = text.count(role_heading)
    if count > 1:
        row["problems"].append(f"role heading appears {count} times")
    elif count == 0:
        row["problems"].append(f"no {role_heading} section")
    row["role_bullets"] = role_bullets(text, role_heading)

    if not notes.is_file():
        row["problems"].append(f"no {fleet.NOTES_NAME}")
        return row

    notes_text = notes.read_text(encoding="utf-8")
    row["note_bullets"] = len(fleet.bullet_lines(notes_text))
    row["problems"] += fleet.notes_problems(notes_text, name, text, sections)
    return row


def main(argv):
    ap = config.Parser()
    ap.add_argument("root", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true", help="exit 3 on drift")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return 2

    root = pathlib.Path(args.root).expanduser() if args.root else pathlib.Path(
        cfg["agents_root"])
    if not root.is_dir():
        print(f"error: not a directory: {root}")
        return 1

    sections = fleet.sections_of(
        fleet.template_path(cfg).read_text(encoding="utf-8"))
    workspaces = fleet.agent_dirs(root, cfg.get("agent_prefix", "agent-"))
    if not workspaces:
        print(f"no agent workspace under {root}")
        return 1

    rows = [inspect(workspace, cfg, sections) for workspace in workspaces]
    findings = sum(1 for row in rows if row["problems"])

    if args.json:
        print(json.dumps({"root": str(root), "agents": rows,
                          "findings": findings}, indent=2))
    else:
        print(f"{'name':14} {'role':>4} {'notes':>5}  findings")
        for row in rows:
            print(f"{row['name'][:14]:14} {row['role_bullets']:>4} "
                  f"{row['note_bullets']:>5}  {len(row['problems'])}")
        for row in rows:
            for problem in row["problems"]:
                print(f"finding: {row['name']}: {problem}")
        print(f"fleet: {len(rows)} workspace(s), {findings} finding(s)")

    if findings and args.check:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
