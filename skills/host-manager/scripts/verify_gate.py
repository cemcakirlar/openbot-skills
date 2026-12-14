#!/usr/bin/env python3
"""Decide whether the weekly host verify routine has anything to report.

OpenBot runs this before each scheduled run of the host verify routine and skips
the turn when the last printed line is {"wakeAgent": false}. The run appends one
history record like `hm verify` does, so the freshness check stays truthful even
when the machine is clean.

    python3 scripts/verify_gate.py          # wake only on drift
    python3 scripts/verify_gate.py --force  # wake now

Exit codes: 0 reached a decision, even when the decision is to stay asleep. A
missing config wakes the agent, so the gap is reported instead of hidden.
"""

import argparse
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check  # noqa: E402
import config  # noqa: E402
import journal  # noqa: E402
import report  # noqa: E402


def wake(reason):
    if reason:
        print(f"verify gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def main(argv):
    ap = config.Parser()
    ap.add_argument("--force", action="store_true", help="wake now")
    args = ap.parse_args(argv)

    try:
        context = check.collect()
    except config.ConfigMissing as exc:
        return wake(f"no config at {exc}; run scripts/setup.py once on this machine")
    except Exception as exc:  # a broken probe wakes the agent to report it
        return wake(f"cannot read the host: {exc}")

    payload = report.as_json(
        context.lines, context.unexpected, context.exit_code,
        context.declared_version, context.accepted_version,
    )
    try:
        journal.append(payload)
    except OSError:
        pass
    if args.force:
        return wake("forced")
    if context.exit_code == 0:
        print(f"verify gate: {len(context.lines)} declared item(s) ok, "
              "no drift since the last check")
        print('{"wakeAgent": false}')
        return 0
    return wake(f"verify exited {context.exit_code} with {len(context.drift)} drift "
                f"line(s) and {len(context.unexpected)} unexpected line(s)")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
