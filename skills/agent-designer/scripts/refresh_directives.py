#!/usr/bin/env python3
"""Replace the directives block inside installed AGENTS.md files.

`apply_directives.py` adds the block once. When the owner edits the directives
file afterwards, agents that already carry it need the new text. This script
swaps the block in place: the header above it and the `# Role Specifics` section
below it are kept untouched.

    python3 scripts/refresh_directives.py [agents-root | one-agent-workspace]
    python3 scripts/refresh_directives.py --check

Idempotent: a second run writes the same bytes. Exit 0 when every file matches
the source afterwards, 1 otherwise.
"""

import argparse
import hashlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

ROLE_START = "# Role Specifics"


def block_of(path):
    return path.read_text(encoding="utf-8").strip("\n")


def start_of(block):
    return block.splitlines()[0].strip()


def rewritten(text, block, marker):
    if text.count(marker) != 1 or text.count(ROLE_START) != 1:
        return None
    head = text.split(marker, 1)[0]
    role = ROLE_START + text.split(ROLE_START, 1)[1]
    return f"{head}{block}\n\n{role}"


def digest(text, marker):
    body = text.split(marker, 1)[1].split(ROLE_START, 1)[0]
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:8]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", help="agents root or one workspace")
    ap.add_argument("--check", action="store_true", help="report drift, write nothing")
    args = ap.parse_args(argv)

    try:
        cfg = config.load()
    except config.ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        return 1

    block_path = pathlib.Path(cfg["directives_path"])
    if not block_path.is_file():
        print(f"ASK: write the standing directives first at {block_path}.")
        return 4
    block = block_of(block_path)
    marker = start_of(block)
    if marker.startswith("# Standing Directives"):
        print("error: the first heading cannot start with '# Standing Directives'; "
              "the file header uses that text. Rename the section.")
        return 1

    root = pathlib.Path(args.root).expanduser() if args.root else pathlib.Path(cfg["agents_root"])
    if (root / "AGENTS.md").is_file():
        targets = [root / "AGENTS.md"]
    else:
        targets = sorted(root.glob("*/AGENTS.md"))
    if not targets:
        print(f"no AGENTS.md under {root}")
        return 1

    failed = 0
    digests = {}
    for target in targets:
        text = target.read_text(encoding="utf-8")
        new = rewritten(text, block, marker)
        if new is None:
            print(f"skip: {target}: no block start or role section")
            failed += 1
            continue
        if new != text:
            if args.check:
                print(f"drift: {target} would change")
                failed += 1
            else:
                target.write_text(new, encoding="utf-8")
                print(f"updated: {target} ({len(text)} -> {len(new)} chars)")
        else:
            print(f"ok: {target} ({len(new)} chars)")
        digests.setdefault(digest(new, marker), []).append(target.parent.name)

    if len(digests) > 1:
        failed += 1
        for key, owners in digests.items():
            print(f"drift: block hash {key} in {', '.join(owners)}")
    elif digests:
        key = next(iter(digests))
        print(f"check: one block across {len(next(iter(digests.values())))} file(s), hash {key}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
