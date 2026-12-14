#!/usr/bin/env python3
"""Decide whether a transcript healthcheck pass has new chats to read.

OpenBot runs this before each scheduled run of the transcript routine and skips
the turn when the last printed line is {"wakeAgent": false}. The fingerprint is
the local chat store's message count and newest timestamp, so an unchanged fleet
costs no model turn.

    python3 scripts/transcript_gate.py          # wake only on new chat activity
    python3 scripts/transcript_gate.py --force  # wake now, store the fingerprint

Exit codes: 0 reached a decision, even when the decision is to stay asleep. A
missing config, chat store or table wakes the agent, so a broken install is
reported instead of hidden.
"""

import argparse
import hashlib
import json
import pathlib
import sqlite3
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402


def wake(reason):
    if reason:
        print(f"transcript gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def state_path():
    return config.state_path("transcript-gate.json")


def read_state(path):
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def fingerprint(cfg):
    """Message count and newest timestamp of the configured chat store."""
    path = cfg.get("chat_db_path") or ""
    if not path:
        raise FileNotFoundError("chat store is not configured; run scripts/setup.py --db <path>")
    if not pathlib.Path(path).is_file():
        raise FileNotFoundError(f"chat store not found: {path}; run scripts/setup.py --db <path>")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        row = db.execute(
            f"select count(*), coalesce(max(created_at), '') "
            f"from {cfg['chat_messages_table']}").fetchone()
    except sqlite3.Error as exc:
        raise ValueError(f"chat store query failed: {exc}") from None
    finally:
        db.close()
    digest = hashlib.sha256(json.dumps([row[0], row[1]]).encode("utf-8")).hexdigest()
    return digest, row[0], row[1]


def main(argv):
    ap = config.Parser()
    ap.add_argument("--force", action="store_true",
                    help="wake now and replace the stored fingerprint")
    args = ap.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return wake("no config; run scripts/setup.py once on this machine")
    try:
        digest, count, newest = fingerprint(cfg)
    except (OSError, ValueError) as exc:
        return wake(str(exc))

    path = state_path()
    previous = read_state(path)
    if not args.force and previous.get("digest") == digest:
        print(f"transcript gate: {count} message(s), newest {newest}, "
              f"unchanged since {previous.get('at', '?')}")
        print('{"wakeAgent": false}')
        return 0

    stamp = time.strftime("%Y-%m-%d %H:%M")
    fresh = {"digest": digest, "messages": count, "newest": newest, "at": stamp}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fresh, indent=2) + "\n", encoding="utf-8")
    if args.force:
        return wake("forced")
    if previous.get("digest"):
        return wake(f"chat store changed since {previous.get('at', '?')}")
    return wake(f"first pass over {count} message(s)")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
