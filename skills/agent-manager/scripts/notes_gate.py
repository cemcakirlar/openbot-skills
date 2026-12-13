#!/usr/bin/env python3
"""Decide whether a fleet notes pass has anything to read, without a model turn.

OpenBot runs this before each scheduled run of the notes routine and skips the
turn when the last printed line is {"wakeAgent": false}. The fingerprint covers
every agent's notes file, every `AGENTS.md` and the shared directives file, so a
pass costs a model turn only when one of those files changed since the last one.

    python3 scripts/notes_gate.py           # wake only on a change
    python3 scripts/notes_gate.py --force   # wake now, and store the fingerprint

Exit codes: 0 reached a decision, even when the decision is to stay asleep. A
missing config or an unreadable folder wakes the agent, so a broken install is
reported instead of hidden.
"""

import argparse
import hashlib
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402


def wake(reason):
    if reason:
        print(f"notes gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def state_path():
    return config.config_root() / config.SLUG / "state" / "notes-gate.json"


def fingerprint(cfg):
    """One hash per file that a notes pass would read, then a hash of those."""
    root = pathlib.Path(cfg["agents_root"])
    if not root.is_dir():
        raise FileNotFoundError(f"agent folder not found: {root}")
    files = []
    for workspace in fleet.agent_dirs(root, cfg.get("agent_prefix", "agent-")):
        for name in (fleet.NOTES_NAME, fleet.AGENTS_NAME):
            path = workspace / name
            if path.is_file():
                files.append(path)
    directives = pathlib.Path(cfg["directives_path"])
    if directives.is_file():
        files.append(directives)

    parts = {}
    for path in sorted(files):
        data = path.read_bytes()
        parts[str(path)] = hashlib.sha256(data).hexdigest()
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True).encode("utf-8")).hexdigest()
    return digest, len(parts)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true",
                    help="wake now and replace the stored fingerprint")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return wake("no config; run scripts/setup.py once on this machine")
    try:
        digest, count = fingerprint(cfg)
    except (OSError, ValueError) as exc:
        return wake(f"cannot read the fleet: {exc}")

    path = state_path()
    previous = {}
    if path.is_file():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            previous = {}

    if not args.force and previous.get("digest") == digest:
        print(f"notes gate: {count} file(s) unchanged since {previous.get('at', '?')}")
        print('{"wakeAgent": false}')
        return 0

    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    path.write_text(json.dumps({"digest": digest, "files": count, "at": stamp},
                               indent=2) + "\n", encoding="utf-8")
    if args.force:
        return wake("forced")
    if previous.get("digest"):
        return wake(f"{count} file(s) changed since {previous.get('at', '?')}")
    return wake(f"first pass over {count} file(s)")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
