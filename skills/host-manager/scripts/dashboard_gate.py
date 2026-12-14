#!/usr/bin/env python3
"""Decide whether the Host verify report page needs a fresh write.

OpenBot runs this before each scheduled run of the dashboard refresh routine and
skips the turn when the last printed line is {"wakeAgent": false}. The gate
renders nothing into OpenBot's store: it compares the last verify result with
the fingerprint marker in the stored page markdown and keeps the latest checked
fingerprint in `dashboard-gate.json` under the skill state folder.

    python3 scripts/dashboard_gate.py            # wake only when the page is stale
    python3 scripts/dashboard_gate.py --force    # wake now and store the state
    python3 scripts/dashboard_gate.py --status   # print the verdict, write nothing

Exit codes: 0 reached a decision, even when the decision is to stay asleep. A
missing config wakes the agent, so the gap is reported instead of hidden. With
--status, a missing config returns 2 like any other setup-required script.
"""

import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import dashboard  # noqa: E402
import journal  # noqa: E402


def wake(reason):
    if reason:
        print(f"dashboard gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def state_path():
    return journal.state_dir() / "dashboard-gate.json"


def store_state(state):
    path = state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    except OSError:
        pass


def main(argv):
    ap = config.Parser(prog="dashboard_gate.py")
    ap.add_argument("--force", action="store_true",
                    help="wake now and store the state")
    ap.add_argument("--status", action="store_true",
                    help="print the verdict in words, write nothing")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        if args.status:
            return 2
        return wake("no config; run scripts/setup.py once on this machine")

    try:
        entries = journal.read()
        last = entries[-1] if entries else None
        current = dashboard.result_fingerprint(last)
        dashboard.settings(cfg)
        page, error = dashboard.find_page(dashboard.TITLES["page"])
    except (OSError, ValueError) as exc:
        if args.status:
            print(f"error: {exc}")
            return 1
        return wake(f"cannot read the page: {exc}")

    if page is None:
        if args.status:
            print(f"fingerprint: {current}")
            print(f"verdict: {error}")
            return 0
        store_state({"fingerprint": current, "page_fingerprint": "",
                     "page_updated_at": "", "checked_at": journal.now()})
        return wake(error)

    markdown = str(page.get("markdown") or "")
    stored = dashboard.marker_fingerprint(markdown) or ""
    problems = dashboard.validate_page(markdown, last, cfg)
    state = {
        "fingerprint": current,
        "page_fingerprint": stored,
        "page_updated_at": str(page.get("updatedAt") or ""),
        "checked_at": journal.now(),
    }

    if args.status:
        print(f"fingerprint: {current}")
        print(f"page:         {stored or 'none'}")
        print(f"updated:      {state['page_updated_at'] or 'unknown'}")
        print("verdict:      " + ("current" if not problems else "; ".join(problems)))
        return 0

    if args.force:
        store_state(state)
        return wake("forced")

    if problems:
        store_state(state)
        return wake("; ".join(problems))

    store_state(state)
    print(f"dashboard gate: page result {current} current, updated "
          f"{state['page_updated_at'] or 'unknown'}")
    print('{"wakeAgent": false}')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
