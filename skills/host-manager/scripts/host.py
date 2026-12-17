#!/usr/bin/env python3
"""host-manager: eight commands over one declared state.

    hm update     refresh what is declared; only the clones are touched
    hm verify     compare this host with the declared state; records the answer
    hm apply      close the diff; a second run changes nothing
    hm register   write this host into a hosts repository clone, one file
    hm agents     copy this host's agent workspaces into hosts/<name>/agents/
    hm prepare    declare a host that does not exist yet and render its docker folder
    hm docker render|check   render hosts/<name>/docker/ and check its drift
    hm onboard    print the four values a new host needs; the steps live in the README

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

import agents  # noqa: E402
import apply  # noqa: E402
import docker  # noqa: E402
import onboard  # noqa: E402
import prepare  # noqa: E402
import register  # noqa: E402
import update  # noqa: E402
import verify  # noqa: E402

OS_CODES = ("linux", "macos", "windows")
RUNTIMES = ("docker", "native")

COMMANDS = {
    "update": update,
    "verify": verify,
    "apply": apply,
    "register": register,
    "agents": agents,
    "prepare": prepare,
    "docker": docker,
    "onboard": onboard,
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
    parser.add_argument("--host", metavar="NAME",
                        help="prepare/docker: the host slug (docker defaults to this host; prepare requires it)")
    parser.add_argument("--repo", metavar="PATH", help="prepare/register/docker: the hosts repository clone")
    parser.add_argument("--remote", metavar="URL", help="register: open the clone from this URL")
    parser.add_argument("--hosts-remote", metavar="URL", help="onboard: hosts repository remote printed with the four values")
    parser.add_argument("--push", action="store_true",
                        help="open or update one pull request on <host>/<topic>; does not push main")
    parser.add_argument("--force", action="store_true", help="prepare/register: overwrite a differing file")
    parser.add_argument("--message", metavar="TEXT", help="agents sync: commit message override")
    parser.add_argument("--os", dest="os_code", choices=OS_CODES,
                        help="prepare: operating system of the new host, default this machine's")
    parser.add_argument("--runtime", choices=RUNTIMES,
                        help="prepare: runtime of the new host, default docker on Linux, native elsewhere")
    parser.add_argument("--agents-root", help="prepare: agents root written into host.json, default from config")
    parser.add_argument("--shared-root", help="prepare: shared root written into host.json, default from config")
    parser.add_argument("--state-version", type=int,
                        help="prepare: declared-state version written into host.json, default the shipped one")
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
            "remote": args.remote, "hosts_remote": args.hosts_remote, "push": args.push, "force": args.force, "only": args.only, "message": args.message,
            "os_code": args.os_code, "runtime": args.runtime, "agents_root": args.agents_root,
            "shared_root": args.shared_root, "state_version": args.state_version}
    return COMMANDS[args.command].run(opts)



if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
