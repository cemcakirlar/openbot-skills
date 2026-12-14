#!/usr/bin/env python3
"""Decide whether a directives sync has anything to do, without a model turn.

OpenBot runs this before each scheduled run of the directives routine and skips
the turn when the last printed line is {"wakeAgent": false}. It compares the
owner's directives file with the block inside every installed `AGENTS.md`:

- every block matches the file and the file did not change: stay asleep;
- any workspace carries a different block: wake, because that is drift the
  routine can report or repair;
- the directives file changed: wake once, so the new text reaches the fleet.

    python3 scripts/directives_gate.py            # wake only on a change or drift
    python3 scripts/directives_gate.py --force    # wake now, store the state
    python3 scripts/directives_gate.py --status   # say the shape in words, no state

Exit codes: 0 reached a decision, even when the decision is to stay asleep. A
missing directives file wakes the agent, so the gap is reported instead of hidden.
With --status, a missing config returns 2 like any other setup-required script.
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
        print(f"directives gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def state_path():
    return config.state_path("directives-gate.json")


def read_state(path):
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def survey(cfg):
    """The source digest plus one digest per workspace block."""
    block, block_path = fleet.block_text(cfg)
    if block is None:
        raise FileNotFoundError(f"no directives text at {block_path}")
    marker_text = fleet.marker(block)
    role_heading = cfg["role_heading"]
    source = hashlib.sha256(block.encode("utf-8")).hexdigest()[:8]

    rows = []
    root = pathlib.Path(cfg["agents_root"])
    if not root.is_dir():
        raise FileNotFoundError(f"agent folder not found: {root}")
    for workspace in fleet.agent_dirs(root, cfg.get("agent_prefix", "agent-")):
        name = fleet.workspace_name(workspace) or workspace.name
        agents = workspace / fleet.AGENTS_NAME
        if not agents.is_file():
            rows.append((name, None))
            continue
        rows.append((name,
                     fleet.block_digest(agents.read_text(encoding="utf-8"),
                                        marker_text, role_heading)))
    return source, rows


def verdict(rows, source):
    """One word for the shape of the fleet, so no run has to guess it.

    `all-follow-older` is the only shape a routine may repair on its own: every
    workspace agrees with every other, and only the owner's newer file differs.
    """
    missing = [name for name, block in rows if block is None]
    if missing:
        return "missing-block", missing
    blocks = {block for _name, block in rows}
    if not rows:
        return "no-workspace", []
    if blocks == {source}:
        return "in-sync", []
    if len(blocks) == 1:
        return "all-follow-older", sorted(blocks)
    return "split", sorted(blocks)


def main(argv):
    ap = config.Parser()
    ap.add_argument("--force", action="store_true",
                    help="wake now and replace the stored state")
    ap.add_argument("--status", action="store_true",
                    help="print the shape of the fleet and the verdict, in words")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return 2 if args.status else wake(
            "no config; run scripts/setup.py once on this machine")
    try:
        source, rows = survey(cfg)
    except (OSError, ValueError) as exc:
        if args.status:
            print(f"error: {exc}")
            return 1
        return wake(f"cannot read the directives: {exc}")

    shape, detail = verdict(rows, source)

    if args.status:
        print(f"source: {source}")
        for name, block in rows:
            print(f"block:  {name} {block or 'none'}")
        if shape == "split":
            print(f"verdict: split across {len(detail)} different blocks: "
                  f"{', '.join(detail)}")
        elif shape == "all-follow-older":
            print(f"verdict: all-follow-older {detail[0]}")
        elif shape == "missing-block":
            print(f"verdict: missing-block {', '.join(detail)}")
        else:
            print(f"verdict: {shape}")
        return 0

    path = state_path()
    previous = read_state(path)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    fresh = {"source": source,
             "blocks": {name: block for name, block in rows},
             "at": stamp}

    def store():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")

    if args.force:
        store()
        return wake("forced")

    if shape == "missing-block":
        store()
        return wake(f"{len(detail)} workspace(s) carry no directives block: "
                    f"{', '.join(detail[:5])}")
    if shape == "all-follow-older":
        store()
        return wake(f"every workspace carries {detail[0]}, the directives file "
                    f"is {source}")
    if shape == "split":
        store()
        return wake(f"workspaces disagree: {', '.join(detail)}")
    if previous.get("source") != source:
        store()
        if previous.get("source"):
            return wake(f"directives file changed ({previous['source']} -> {source})")
        return wake(f"first pass, directives hash {source}")

    print(f"directives gate: one block {source} across {len(rows)} workspace(s), "
          f"unchanged since {previous.get('at', '?')}")
    print('{"wakeAgent": false}')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
