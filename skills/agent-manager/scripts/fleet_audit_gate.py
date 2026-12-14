#!/usr/bin/env python3
"""Decide whether a fleet audit pass has anything to look at, without a model turn.

OpenBot runs this before each scheduled run of the fleet audit and skips the turn
when the last printed line is {"wakeAgent": false}. Three things wake it:

- a file changed since the last pass: any `_my_agent_notes.md`, any `AGENTS.md`,
  or the list of skills installed in a workspace;
- a routine definition changed in the local OpenBot store: name, instruction,
  active state, schedule or webhook;
- the last pass is older than the age limit, because a profile or a model changes
  in the app and leaves every file on disk untouched.

    python3 scripts/fleet_audit_gate.py             # wake only on a change
    python3 scripts/fleet_audit_gate.py --force     # wake now, store the state
    python3 scripts/fleet_audit_gate.py --max-age 0 # never wake on age

Exit codes: 0 reached a decision, even when the decision is to stay asleep. A
missing config, unreadable folder or unreadable routine store wakes the agent,
so a broken install is reported instead of hidden.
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
import routine_health  # noqa: E402

DEFAULT_MAX_AGE = 14
SKILL_ROOTS = (".agents", ".claude")


def wake(reason):
    if reason:
        print(f"fleet gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def state_path():
    return config.state_path("fleet-audit-gate.json")


def installed_skills(cfg):
    """Skill names per workspace, because a skill can be added in the app."""
    names = []
    root = pathlib.Path(cfg["agents_root"])
    for workspace in fleet.agent_dirs(root, cfg.get("agent_prefix", "agent-")):
        for folder in SKILL_ROOTS:
            base = workspace / folder / "skills"
            if base.is_dir():
                names += [f"{workspace.name}/{folder}/{child.name}"
                          for child in sorted(base.iterdir()) if child.is_dir()]
    return names


def routine_state(cfg):
    """Routine definitions as the fleet audit sees them, without chat counts."""
    _, routines, triggers, webhooks = routine_health.load_snapshot(
        cfg, with_chat_counts=False)
    rows = []
    for routine in routines:
        rows.append({
            "routine_id": routine["routine_id"],
            "agent_id": routine["agent_id"],
            "name": routine["name"],
            "instruction": routine["instruction"],
            "active": routine["active"],
            "updated_at": routine["updated_at"],
            "check_script": routine["check_script"],
            "schedules": sorted(
                json.dumps(item.get("schedule"), sort_keys=True)
                for item in triggers.get(routine["routine_id"], [])
            ),
            "webhooks": sorted(webhooks.get(routine["routine_id"], [])),
        })
    return rows


def fingerprint(cfg):
    """Hash agent files, skills and routine definitions in one state."""
    root = pathlib.Path(cfg["agents_root"])
    if not root.is_dir():
        raise FileNotFoundError(f"agent folder not found: {root}")
    files = []
    for workspace in fleet.agent_dirs(root, cfg.get("agent_prefix", "agent-")):
        for name in (fleet.NOTES_NAME, fleet.AGENTS_NAME):
            path = workspace / name
            if path.is_file():
                files.append(path)
    parts = {}
    for path in sorted(files):
        parts[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    parts["skills"] = installed_skills(cfg)
    try:
        parts["routines"] = routine_state(cfg)
    except (OSError, ValueError, routine_health.StoreError) as exc:
        raise ValueError(f"routine store unreadable: {exc}") from None
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True).encode("utf-8")).hexdigest()
    return digest, len(files)


def read_state(path):
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def main(argv):
    ap = config.Parser()
    ap.add_argument("--force", action="store_true",
                    help="wake now and replace the stored state")
    ap.add_argument("--max-age", type=int, default=DEFAULT_MAX_AGE,
                    help=f"wake when the last pass is this many days old "
                         f"(default {DEFAULT_MAX_AGE}, 0 disables)")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return wake("no config; run scripts/setup.py once on this machine")
    try:
        digest, count = fingerprint(cfg)
    except (OSError, ValueError) as exc:
        return wake(f"cannot read the fleet: {exc}")

    path = state_path()
    previous = read_state(path)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    fresh = {"digest": digest, "files": count, "at": stamp, "epoch": time.time()}

    if args.force:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fresh, indent=2) + "\n", encoding="utf-8")
        return wake("forced")

    if args.max_age > 0:
        last = previous.get("epoch")
        if isinstance(last, (int, float)):
            days = (time.time() - last) / 86400
            if days >= args.max_age:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(fresh, indent=2) + "\n", encoding="utf-8")
                return wake(f"last pass was {days:.0f} day(s) ago, "
                            f"limit is {args.max_age}")

    if previous.get("digest") == digest:
        print(f"fleet gate: {count} file(s) unchanged since {previous.get('at', '?')}")
        print('{"wakeAgent": false}')
        return 0

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fresh, indent=2) + "\n", encoding="utf-8")
    if previous.get("digest"):
        return wake(f"fleet state changed since {previous.get('at', '?')}")
    return wake(f"first pass over {count} file(s)")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
