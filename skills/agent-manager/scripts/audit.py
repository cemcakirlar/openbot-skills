#!/usr/bin/env python3
"""One table for the whole fleet: what exists and where the shape drifted.

Filesystem only, so it costs nothing and works while agents sleep. What it
cannot see (status, model, routines) is read from the live fleet with
`list_agents`, `read_agent` and `list_routines`.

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


def skill_count(workspace):
    folder = workspace / ".agents" / "skills"
    if not folder.is_dir():
        return 0
    return sum(1 for p in folder.iterdir() if p.is_dir())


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
           "agents_md": agents.stat().st_size if agents.is_file() else 0,
           "block": None, "skills": skill_count(workspace),
           "role_bullets": 0, "note_bullets": 0, "problems": []}

    if not agents.is_file():
        row["problems"].append(f"no {fleet.AGENTS_NAME}")
        return row

    text = agents.read_text(encoding="utf-8")
    block, block_path = fleet.block_text(cfg)
    marker_text = fleet.marker(block) if block else None
    if marker_text:
        row["block"] = fleet.block_digest(text, marker_text, cfg["role_heading"])
        if row["block"] is None:
            row["problems"].append("block or role boundary missing or doubled")
    row["role_bullets"] = role_bullets(text, cfg["role_heading"])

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
    blocks = sorted({row["block"] for row in rows if row["block"]})
    findings = sum(1 for row in rows if row["problems"])
    if len(blocks) > 1:
        findings += 1

    if args.json:
        print(json.dumps({"root": str(root), "agents": rows,
                          "blocks": blocks, "findings": findings}, indent=2))
    else:
        print(f"{'name':14} {'skills':>6} {'agents.md':>9} {'block':>8} "
              f"{'role':>4} {'notes':>5}  findings")
        for row in rows:
            print(f"{row['name'][:14]:14} {row['skills']:>6} {row['agents_md']:>9} "
                  f"{row['block'] or '-':>8} {row['role_bullets']:>4} "
                  f"{row['note_bullets']:>5}  {len(row['problems'])}")
        for row in rows:
            for problem in row["problems"]:
                print(f"finding: {row['name']}: {problem}")
        if len(blocks) > 1:
            print(f"finding: {len(blocks)} different directive blocks across the "
                  f"fleet: {', '.join(blocks)}")
        elif blocks:
            print(f"check: one directive block across {len(rows)} workspace(s), "
                  f"hash {blocks[0]}")
        print(f"fleet: {len(rows)} workspace(s), {findings} finding(s)")

    if findings and args.check:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
