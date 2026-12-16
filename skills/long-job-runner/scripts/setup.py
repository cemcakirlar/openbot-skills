#!/usr/bin/env python3
"""Configure this skill on this host.

Probe first, ask second: the heartbeat threshold defaults to 60 seconds and can
be changed with `--set heartbeat_seconds=<number>`.

    python3 scripts/setup.py
    python3 scripts/setup.py --set heartbeat_seconds=90

Exit 0 configured, 2 one answer needed, 1 error.
"""

import argparse
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402


def probe():
    """Return the values this host reports without asking. Never guess."""
    return {"heartbeat_seconds": 60}


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--shared-root",
                        help="the host's Shared folder, holding openbot-config")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.shared_root:
        os.environ["OPENBOT_SHARED_DIR"] = os.path.expanduser(args.shared_root)
    try:
        config.config_path()
    except config.ConfigMissing as exc:
        print(f"ASK: where is this host's Shared folder? ({exc}). "
              "Run: python3 scripts/setup.py --shared-root <Shared path>")
        return 2

    values = probe()
    for pair in args.set:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            print(f"error: --set expects key=value, got {pair!r}")
            return 1
        values[key] = value

    missing = [key for key in config.DEFAULTS if not values.get(key)]
    if missing:
        key = missing[0]
        print(f"ASK: what is `{key}` on this machine? "
              f"Run: python3 scripts/setup.py --set {key}=<value>")
        return 2

    path = config.save(values)
    config.write_manifest()
    if args.json:
        print(json.dumps({"config": str(path), "values": values}))
    else:
        print(f"configured {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
