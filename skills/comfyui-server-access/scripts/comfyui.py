#!/usr/bin/env python3
"""CLI entrypoint for raw ComfyUI server access."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True

MODULES = {
    "health": "health",
    "run": "run",
    "queue": "queue",
    "fetch": "fetch",
    "upload": "upload",
    "discover": "discover",
    "request": "raw_request",
}
COMMANDS = tuple(MODULES)


def main(argv: list[str] | None = None) -> int:
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)

    from _comfy import configure_utf8_stdio

    configure_utf8_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(
            f"Usage: {Path(sys.argv[0]).name} <command> [args...]\n"
            f"Commands: {', '.join(COMMANDS)}",
            file=sys.stderr,
        )
        return 0 if args else 1

    cmd, rest = args[0], args[1:]
    if cmd not in MODULES:
        print(f"Error: unknown command '{cmd}'. Expected one of: {', '.join(COMMANDS)}", file=sys.stderr)
        return 1

    sys.argv = [f"{Path(sys.argv[0]).name} {cmd}", *rest]
    mod = importlib.import_module(MODULES[cmd])
    return int(mod.main(rest))


if __name__ == "__main__":
    raise SystemExit(main())
