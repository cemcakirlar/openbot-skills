#!/usr/bin/env python3
"""Find this host's OpenBot chat store and write the skill's config.

Probe first, ask second. The only value this skill needs is the path of
`openbot.db`; everything else has a working default. When a store cannot be
found, the script prints one ASK line and exits 2, so the agent knows the single
question to put to the person.

    python3 scripts/setup.py            # probe, write config
    python3 scripts/setup.py --db PATH  # use a path directly
    python3 scripts/setup.py --json     # machine-readable result

Exit 0 configured, 2 needs one answer from the owner, 1 error.
"""

import argparse
import glob
import json
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402


def candidates():
    seen = []
    env = os.environ.get("OPENBOT_DB")
    if env:
        seen.append(os.path.expanduser(env))
    home = pathlib.Path.home()
    seen.append(str(home / ".config/OpenBot/openbot.db"))
    seen.append(str(home / ".openbot/openbot.db"))
    seen.append(str(home / ".openbot/openbot.db/openbot.db"))
    for pattern in ("~/.config/*/openbot.db", "~/.openbot/*/openbot.db"):
        seen.extend(sorted(glob.glob(os.path.expanduser(pattern))))
    out = []
    for path in seen:
        if path not in out and os.path.isfile(path):
            out.append(path)
    return out


def inspect(path, cfg):
    """Return (ok, detail) after a read-only open and a table check."""
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        return False, f"cannot open read-only: {exc}"
    try:
        names = {row[0] for row in db.execute(
            "select name from sqlite_master where type='table'")}
        needed = [cfg["agents_table"], cfg["threads_table"], cfg["messages_table"]]
        missing = [name for name in needed if name not in names]
        if missing:
            return False, "missing table(s): " + ", ".join(missing)
        messages = db.execute(
            f"select count(*) from {cfg['messages_table']}").fetchone()[0]
        return True, f"{messages} messages"
    except sqlite3.Error as exc:
        return False, f"query failed: {exc}"
    finally:
        db.close()


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", help="path to openbot.db")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite an existing config")
    args = ap.parse_args(argv)

    cfg = dict(config.DEFAULTS)
    existing = config.config_path()
    if existing.is_file() and not args.force and not args.db:
        try:
            current = config.load()
        except config.ConfigMissing:
            current = None
        if current:
            ok, detail = inspect(current["db_path"], current)
            if ok:
                result = {"status": "already", "config": str(existing),
                          "db_path": current["db_path"], "detail": detail}
                print(json.dumps(result) if args.json else
                      f"already configured: {current['db_path']} ({detail})")
                return 0

    pool = [os.path.expanduser(args.db)] if args.db else candidates()
    chosen, detail = None, ""
    for path in pool:
        ok, note = inspect(path, cfg)
        if ok:
            chosen, detail = path, note
            break
        detail = note

    if not chosen:
        ask = ("ASK: where is openbot.db on this machine? "
               "Run `python3 scripts/setup.py --db <path>` with the answer.")
        if args.json:
            print(json.dumps({"status": "missing", "detail": detail, "ask": ask[5:]}))
        else:
            print(f"store not found ({detail})")
            print(ask)
        return 2

    cfg["db_path"] = chosen
    written = config.save(cfg)
    result = {"status": "configured", "config": str(written),
              "db_path": chosen, "detail": detail}
    if args.json:
        print(json.dumps(result))
    else:
        print(f"store: {chosen} ({detail})")
        print(f"config: {written}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
