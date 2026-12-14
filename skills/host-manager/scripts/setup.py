#!/usr/bin/env python3
"""Write this host's config for host-manager.

The probe looks for the two folders a host is expected to carry. It asks only
when it finds more than one candidate, and writes nothing inside the skill
folder: the config belongs at ~/.config/openbot-skills/host-manager.json.

    python3 scripts/setup.py
    python3 scripts/setup.py --set shared_root=~/OpenBot/Shared
    python3 scripts/setup.py --json

Exit 0 configured, exit 2 one answer needed, exit 1 error or bad usage.
"""

import argparse
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402

FOLDERS = {"agents_root": "Agents", "shared_root": "Shared"}


def candidates(name):
    """Folders that could hold this name, most likely first. Never a guess."""
    home = pathlib.Path.home()
    out = []
    openbot_home = os.environ.get("OPENBOT_HOME")
    if openbot_home:
        out.append(pathlib.Path(os.path.expanduser(openbot_home)) / name)
    out.append(home / "OpenBot" / name)
    out.append(home / name)
    seen = []
    for path in out:
        if path not in seen:
            seen.append(path)
    return seen


def probe():
    found, ambiguous = {}, {}
    for key, name in FOLDERS.items():
        existing = [path for path in candidates(name) if path.is_dir()]
        if len(existing) == 1:
            found[key] = str(existing[0])
        elif len(existing) > 1:
            ambiguous[key] = [str(path) for path in existing]
        else:
            found[key] = str(candidates(name)[0])
    return found, ambiguous


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means an answer is needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main(argv):
    parser = Parser()
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    found, ambiguous = probe()
    for pair in args.set:
        key, sep, value = pair.partition("=")
        if not sep or key not in FOLDERS:
            print(f"error: --set expects one of {sorted(FOLDERS)}=<path>, got {pair!r}")
            return 1
        found[key] = os.path.expanduser(value)
        ambiguous.pop(key, None)

    if ambiguous:
        key = sorted(ambiguous)[0]
        options = " or ".join(ambiguous[key])
        print(f"ASK: which folder is `{key}` on this machine, {options}? "
              f"Run: python3 scripts/setup.py --set {key}=<path>")
        return 2

    data = json.loads(json.dumps(config.DEFAULTS))
    data["paths"] = {"agents_root": found["agents_root"], "shared_root": found["shared_root"]}
    path = config.save(data)
    if args.json:
        print(json.dumps({"config": str(path), "values": data["paths"]}, indent=2))
    else:
        print(f"configured {path}")
        print("next: bin/hm apply")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
