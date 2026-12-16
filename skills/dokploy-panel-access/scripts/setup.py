#!/usr/bin/env python3
"""Store the panel address of one Dokploy instance.

The panel address cannot be probed from this machine, so it is the one value
this skill asks for. Nothing else is stored: the API key lives in the OpenBot
vault as DOKPLOY_API_KEY and is passed in the environment of the command that
needs it. DOKPLOY_URL overrides the stored value at read time and is never
written to the config file.

    python3 scripts/setup.py                      # read back, or ask
    python3 scripts/setup.py --url https://panel.example.com  # write a known address
    python3 scripts/setup.py --shared-root PATH   # answer the ASK line for Shared
    python3 scripts/setup.py --json               # machine-readable result

The config is written to
<Shared>/openbot-config/skills/dokploy-panel-access/config.json and the
ownership manifest beside it. Exit 0 configured, 2 needs one answer from the
owner, 1 error or bad usage.
"""

import argparse
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402


def normalise(value):
    """Return a usable panel address, or "" when the value is not one."""
    url = (value or "").strip().rstrip("/")
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        return ""
    host = url.split("://", 1)[1]
    if len(host) < 3 or "." not in host:
        return ""
    return url


def emit(args, result, line):
    print(json.dumps(result) if args.json else line)


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means an answer is needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main(argv):
    ap = Parser()
    ap.add_argument("--shared-root",
                    help="the host's Shared folder, holding openbot-config")
    ap.add_argument("--url", help="panel address, for example https://panel.example.com")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.shared_root:
        shared = pathlib.Path(os.path.expanduser(args.shared_root))
        os.environ["OPENBOT_SKILLS_HOME"] = str(shared / "openbot-config")
    explicit = normalise(args.url) if args.url else ""
    if args.url and not explicit:
        line = f"not a panel address: {args.url}"
        emit(args, {"status": "invalid_url", "error": line}, line)
        return 1
    from_env = normalise(os.environ.get("DOKPLOY_URL"))
    try:
        path = config.config_path()
    except config.ConfigMissing as exc:
        ask = (f"ASK: where is this host's Shared folder? ({exc}). "
               "Run `python3 scripts/setup.py --shared-root <Shared path>` with the answer.")
        emit(args, {"status": "shared_root_needed", "ask": ask[5:]}, ask)
        return 2

    if explicit:
        written = config.save({"panel_url": explicit})
        config.write_manifest()
        emit(args, {"status": "written", "panel_url": explicit, "config": str(written)},
             f"written: {explicit}  ({written})")
        return 0

    if path.is_file():
        try:
            current = config.load()
        except config.ConfigMissing as exc:
            line = f"config exists but is unusable: {exc}"
            emit(args, {"status": "config_unusable", "error": line}, line)
            return 1
        source = "DOKPLOY_URL" if from_env else str(path)
        emit(args, {"status": "configured", "panel_url": current["panel_url"],
                    "config": str(path), "source": source},
             f"configured: {current['panel_url']}  ({source})")
        return 0

    if from_env:
        emit(args, {"status": "configured", "panel_url": from_env,
                    "config": str(path), "source": "DOKPLOY_URL"},
             f"configured: {from_env}  (DOKPLOY_URL, nothing written)")
        return 0

    ask = "the Dokploy panel address, for example https://panel.example.com"
    emit(args, {"status": "panel_url_needed", "ask": ask}, f"ASK: {ask}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
