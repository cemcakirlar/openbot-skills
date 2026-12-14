#!/usr/bin/env python3
"""Replace the directives block inside installed AGENTS.md files.

`apply_directives.py` adds the block once. When the owner edits the directives
file afterwards, agents that already carry it need the new text. This script
swaps the block in place: the header above it and the role section below it stay
untouched.

    python3 scripts/refresh_directives.py [agents-root | one workspace]
    python3 scripts/refresh_directives.py --check

Idempotent: a second run writes the same bytes. Exit codes: 0 when every file
matches the source afterwards, 1 error or bad usage, 2 setup required (missing
config or directives file; run scripts/setup.py), 3 drift found with --check.
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402


def rewritten(text, block, marker_text, role_heading):
    parts = fleet.split_agents_md(text, marker_text, role_heading)
    if parts is None:
        return None
    head, _body, role = parts
    return f"{head}{block}\n\n{role}"


def main(argv):
    ap = config.Parser()
    ap.add_argument("root", nargs="?", help="agents root or one workspace")
    ap.add_argument("--check", action="store_true", help="report drift, write nothing")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return 2

    block, block_path = fleet.block_text(cfg)
    if block is None:
        print(f"ASK: write the standing directives first at {block_path}.")
        return 2

    marker_text = fleet.marker(block)
    role_heading = cfg["role_heading"]
    if marker_text.startswith("# Standing Directives"):
        print("error: the first heading cannot start with '# Standing Directives'; "
              "the file header uses that text. Rename the section.")
        return 1

    root = pathlib.Path(args.root).expanduser() if args.root else pathlib.Path(cfg["agents_root"])
    if (root / fleet.AGENTS_NAME).is_file():
        targets = [root / fleet.AGENTS_NAME]
    else:
        # Only agent workspaces: a sibling folder that merely holds an AGENTS.md
        # is not one, and skipping it every run would keep the check red.
        targets = [workspace / fleet.AGENTS_NAME
                   for workspace in fleet.agent_dirs(
                       root, cfg.get("agent_prefix", "agent-"))
                   if (workspace / fleet.AGENTS_NAME).is_file()]
    if not targets:
        print(f"no {fleet.AGENTS_NAME} under {root}")
        return 1

    failed = 0
    drift = 0
    digests = {}
    for target in targets:
        text = target.read_text(encoding="utf-8")
        new = rewritten(text, block, marker_text, role_heading)
        if new is None:
            print(f"skip: {target}: no block start or role section")
            failed += 1
            continue
        if new != text:
            if args.check:
                print(f"drift: {target} would change")
                drift += 1
            else:
                target.write_text(new, encoding="utf-8")
                print(f"updated: {target} ({len(text)} -> {len(new)} characters)")
        else:
            print(f"ok: {target} ({len(new)} characters)")
        digests.setdefault(
            fleet.block_digest(new, marker_text, role_heading), []).append(
                target.parent.name)

    if len(digests) > 1:
        if args.check:
            drift += 1
        else:
            failed += 1
        for key, owners in digests.items():
            print(f"drift: block hash {key} in {', '.join(owners)}")
    elif digests:
        key = next(iter(digests))
        owners = next(iter(digests.values()))
        print(f"check: one block across {len(owners)} file(s), hash {key}")

    if failed:
        return 1
    if drift:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
