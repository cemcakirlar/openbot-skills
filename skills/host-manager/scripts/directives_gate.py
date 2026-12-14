#!/usr/bin/env python3
"""Decide whether a directives sync has anything to do, without a model turn.

OpenBot runs this before each scheduled run of the directives routine and skips
the turn when the last printed line is {"wakeAgent": false}. It compares the
owner's directives file with the block inside every installed `AGENTS.md`:

- every block matches the file and the file did not change: stay asleep;
- a workspace carries no block or every workspace follows one older block: wake,
  because `hm apply --only directives` can carry the owner's text safely;
- the fleet is split or a workspace boundary is broken: wake, because that is
  owner work the routine reports and never rewrites;
- the directives file changed: wake once, so the new text reaches the fleet.

    python3 scripts/directives_gate.py            # wake only on a change or drift
    python3 scripts/directives_gate.py --force    # wake now, store the state
    python3 scripts/directives_gate.py --status   # say the shape in words, no state

Exit codes: 0 reached a decision, even when the decision is to stay asleep. A
missing directives file wakes the agent, so the gap is reported instead of hidden.
With --status, a missing config returns 2 like any other setup-required script.
"""

import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import directives  # noqa: E402
import journal  # noqa: E402


def wake(reason):
    if reason:
        print(f"directives gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def state_path():
    return journal.state_dir() / "directives-gate.json"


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
    ap.add_argument("--status", action="store_true",
                    help="print the shape of the fleet and the verdict, in words")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return 2 if args.status else wake(
            "no config; run scripts/setup.py once on this machine")
    try:
        paths = config.resolve_paths(cfg)
        result = directives.survey(cfg, paths)
    except (OSError, ValueError) as exc:
        if args.status:
            print(f"error: {exc}")
            return 1
        return wake(f"cannot read the directives: {exc}")

    shape = result["shape"]

    if args.status:
        print(f"source: {result['source'] or 'none'}")
        for row in result["workspaces"]:
            value = row["digest"] or row["state"]
            print(f"block:  {row['folder']} {value}")
        print(f"verdict: {shape} ({result['detail']})")
        return 0

    path = state_path()
    previous = read_state(path)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    fresh = {
        "source": result["source"],
        "shape": shape,
        "blocks": {row["folder"]: row["digest"] or row["state"]
                   for row in result["workspaces"]},
        "at": stamp,
    }

    def store():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")

    if args.force:
        store()
        return wake("forced")

    if shape in ("in-sync", "no-workspace"):
        if previous.get("source") != result["source"]:
            store()
            if previous.get("source"):
                return wake(f"directives file changed ({previous['source']} -> "
                            f"{result['source']})")
            return wake(f"first pass, directives hash {result['source']}")
        print(f"directives gate: {result['detail']}, unchanged since "
              f"{previous.get('at', '?')}")
        print('{"wakeAgent": false}')
        return 0

    store()
    return wake(f"{shape}: {result['detail']}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
