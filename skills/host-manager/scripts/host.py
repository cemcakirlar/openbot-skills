#!/usr/bin/env python3
"""host-manager: five commands over one declared state.

    hm update     refresh what is declared; only the clones are touched
    hm verify     compare this host with the declared state; records the answer
    hm apply      close the diff; a second run changes nothing
    hm register   write this host into a hosts repository clone, one file
    hm docker render|check   render hosts/<name>/docker/ and check its drift

Exit codes: 0 the host matches, 1 error, failed action or bad usage, 2 setup
required (missing or incomplete config; run `python3 scripts/setup.py`), 3 drift
found by `verify` or left by `apply`.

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
import docker  # noqa: E402
import register  # noqa: E402
import update  # noqa: E402
import verify  # noqa: E402

COMMANDS = {
    "update": update,
    "verify": verify,
    "apply": apply,
    "register": register,
    "docker": docker,
}


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means setup is required."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main(argv):
    parser = Parser(prog="hm", description="host-manager")
    parser.add_argument("command", choices=sorted(COMMANDS) + ["help"], nargs="?")
    parser.add_argument("sub", nargs="?", help="docker: render or check")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--dry-run", action="store_true", help="plan, change nothing")
    parser.add_argument("--no-record", action="store_true", help="do not add this run to the history")
    parser.add_argument("--version", action="store_true", help="print the declared version")
    parser.add_argument("--name", metavar="NAME", help="register: the host slug to write")
    parser.add_argument("--host", metavar="NAME", help="docker: the host slug (default: this host)")
    parser.add_argument("--repo", metavar="PATH", help="register/docker: the hosts repository clone")
    parser.add_argument("--remote", metavar="URL", help="register: open the clone from this URL")
    parser.add_argument("--push", action="store_true", help="register/docker render: send the commit to origin")
    parser.add_argument("--force", action="store_true", help="register: overwrite a differing file")
    parser.add_argument("--only", choices=["directives"],
                        help="apply: close only this declared group")
    args = parser.parse_args(argv)

    if args.version:
        import state
        print(state.load()["version"])
        return 0

    if not args.command or args.command == "help":
        print(__doc__.strip())
        return 0

    opts = {"json": args.json, "dry_run": args.dry_run, "no_record": args.no_record,
            "name": args.name, "host": args.host, "sub": args.sub, "repo": args.repo,
            "remote": args.remote, "push": args.push, "force": args.force, "only": args.only}
    return COMMANDS[args.command].run(opts)



if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
