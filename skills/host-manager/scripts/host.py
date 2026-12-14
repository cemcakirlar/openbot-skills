#!/usr/bin/env python3
"""host-manager: five commands over one declared state.

    hm provision  build this machine from a tracked host file
    hm update     refresh what is declared; only the clones are touched
    hm verify     compare this host with the declared state; records the answer
    hm apply      close the diff; a second run changes nothing
    hm hosts-check  validate every host file in a hosts repo; touch nothing

Exit codes: 0 the host matches, 1 drift or a failed action, 2 bad usage.

Nothing here reads another skill's folder or config, and no other skill reads
this one's. A fact detected twice is acceptable; a shared module is not.
"""

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "verbs"))

import apply  # noqa: E402
import hosts_check  # noqa: E402
import provision  # noqa: E402
import update  # noqa: E402
import verify  # noqa: E402

COMMANDS = {
    "provision": provision,
    "update": update,
    "verify": verify,
    "apply": apply,
    "hosts-check": hosts_check,
}


def main(argv):
    parser = argparse.ArgumentParser(prog="hm", description="host-manager")
    parser.add_argument("command", choices=sorted(COMMANDS) + ["help"], nargs="?")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--dry-run", action="store_true", help="plan, change nothing")
    parser.add_argument("--no-record", action="store_true", help="do not add this run to the history")
    parser.add_argument("--version", action="store_true", help="print the declared version")
    parser.add_argument("--repo", help="path or remote of the hosts repo")
    parser.add_argument("--host", help="host folder to use instead of this machine's name")
    parser.add_argument("--into", help="where to clone the hosts repo when a remote is given")
    args = parser.parse_args(argv)

    if args.version:
        import state
        print(state.load()["version"])
        return 0

    if not args.command or args.command == "help":
        print(__doc__.strip())
        return 0

    opts = {"json": args.json, "dry_run": args.dry_run, "no_record": args.no_record,
            "repo": args.repo, "host": args.host, "into": args.into}
    return COMMANDS[args.command].run(opts)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
