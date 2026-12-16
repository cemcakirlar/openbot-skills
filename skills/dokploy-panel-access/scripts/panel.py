#!/usr/bin/env python3
"""Call one Dokploy panel endpoint through the thin client.

    python3 scripts/panel.py get project.all
    python3 scripts/panel.py get postgres.one --param postgresId=<id>
    python3 scripts/panel.py post project.create --json '{"name": "<project>"}'
    python3 scripts/panel.py post project.create --json-file <payload.json>
    echo '{"name": "<project>"}' | python3 scripts/panel.py post project.create --json -

The panel address comes from this skill's config (DOKPLOY_URL overrides it) and
DOKPLOY_API_KEY from the environment. The JSON response is printed on success.
Send a payload that carries a password or connection value on stdin or through
an untracked file, never as a command-line argument.

Exit codes: 0 done, 1 error, bad usage or HTTP or network failure, 2 config or
vault key needed (run scripts/setup.py or provide DOKPLOY_API_KEY through the
secret flow).
"""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from dokploy_api import Api, ApiError, ConfigNeeded, Unreachable  # noqa: E402


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means setup or key needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def parse_params(items):
    params = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"--param expects key=value, got {item!r}")
        key, value = item.split("=", 1)
        if not key:
            raise ValueError("--param has an empty key")
        params[key] = value
    return params


def read_payload(args, parser):
    raw = args.payload
    if raw is None and args.json_file is not None:
        if args.json_file == "-":
            raw = sys.stdin.read()
        else:
            raw = pathlib.Path(args.json_file).expanduser().read_text(encoding="utf-8")
    elif raw == "-":
        raw = sys.stdin.read()
    elif raw is None:
        raw = sys.stdin.read() if not sys.stdin.isatty() else None
    if raw is None:
        parser.error("post needs --json, --json-file or a JSON object on stdin")
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"payload is not valid JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    return payload


def main(argv):
    ap = Parser(prog="panel.py")
    sub = ap.add_subparsers(dest="command", required=True)
    get = sub.add_parser("get")
    get.add_argument("endpoint")
    get.add_argument("--param", action="append", default=[],
                     help="query value as key=value; repeat for more")
    post = sub.add_parser("post")
    post.add_argument("endpoint")
    source = post.add_mutually_exclusive_group()
    source.add_argument("--json", dest="payload",
                        help="JSON object string; use - to read it from stdin")
    source.add_argument("--json-file",
                        help="file holding a JSON object; use - to read it from stdin")
    args = ap.parse_args(argv)

    try:
        api = Api()
        if args.command == "get":
            result = api.get(args.endpoint, **parse_params(args.param))
        else:
            result = api.post(args.endpoint, read_payload(args, ap))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except ConfigNeeded as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (ApiError, Unreachable, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
