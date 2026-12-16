#!/usr/bin/env python3
"""Decide whether the daily agents sync routine has work to do.

OpenBot runs this before each scheduled run of host-manager-agents-sync and
skips the turn when the last printed line is {"wakeAgent": false}. It compares
only this host's agents folder in the hosts repository clone, writing nothing.

    python3 scripts/agents_gate.py           # wake only on drift
    python3 scripts/agents_gate.py --status  # print the drift summary, always wake
"""

import argparse
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "verbs"))
import agents  # noqa: E402
import config  # noqa: E402


def wake(reason):
    if reason:
        print(f"agents gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def main(argv):
    ap = config.Parser()
    ap.add_argument("--status", action="store_true", help="print the drift summary, wake")
    args = ap.parse_args(argv)
    try:
        data = config.load()
    except config.ConfigMissing as exc:
        return wake(f"no config at {exc}; run scripts/setup.py once on this machine")
    try:
        host, repo, relative, desired, writes, deletes = agents.drift(data)
    except agents.AgentsError as exc:
        return wake(str(exc))
    except Exception as exc:  # a broken probe wakes the agent to report it
        return wake(f"cannot read the agents folder: {exc}")
    label = f"hosts/{host}/agents/"
    if not writes and not deletes:
        if args.status:
            print(f"agents gate: {label} in sync, {len(desired)} file(s), nothing to change")
        print('{"wakeAgent": false}')
        return 0
    summary = f"{label} {len(writes)} to write, {len(deletes)} to remove at {repo}"
    if args.status:
        print(f"agents gate: drift, {summary}")
        return wake("")
    return wake(f"drift: {summary}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
