#!/usr/bin/env python3
"""Send an arbitrary HTTP request to a ComfyUI target and print the response."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from _comfy import (
    ComfyError,
    Parser,
    add_target_args,
    configure_utf8_stdio,
    print_error,
    request_raw,
    resolve_target,
    resolve_timeout,
)


def parse_args(argv: list[str] | None = None) -> Any:
    parser = Parser(description="Send one raw HTTP request to a configured ComfyUI target.")
    parser.add_argument("method", help="HTTP method such as GET or POST")
    parser.add_argument("path", help="endpoint path such as /system_stats or /queue")
    parser.add_argument("--body", help="inline request body")
    parser.add_argument("--body-file", type=Path, help="read request body from a file ('-' for stdin)")
    parser.add_argument("--content-type", help="override Content-Type (default: json when body parses as JSON)")
    add_target_args(parser, default_timeout=30.0)
    return parser.parse_args(argv)


def _body_bytes(args: Any) -> tuple[bytes | None, str | None]:
    if args.body is not None and args.body_file is not None:
        raise ComfyError("use either --body or --body-file, not both")
    if args.body is None and args.body_file is None:
        return None, args.content_type
    if args.body_file is not None:
        raw = sys.stdin.read() if str(args.body_file) == "-" else args.body_file.read_text(encoding="utf-8")
    else:
        raw = args.body
    data = raw.encode("utf-8")
    content_type = args.content_type
    if content_type is None:
        try:
            json.loads(raw)
            content_type = "application/json"
        except json.JSONDecodeError:
            content_type = "text/plain; charset=utf-8"
    return data, content_type


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(argv)
    try:
        data, content_type = _body_bytes(args)
        target = resolve_target(target=args.target)
        timeout = resolve_timeout(args.timeout, target, kind="http", fallback=30.0)
        status, headers, body = request_raw(
            target,
            args.path,
            method=args.method,
            body=data,
            content_type=content_type,
            timeout=timeout,
        )
    except (ComfyError, OSError) as exc:
        if isinstance(exc, ComfyError):
            return print_error(exc, as_json=args.json)
        return print_error(ComfyError(str(exc)), as_json=args.json)

    text = body.decode("utf-8", errors="replace")
    parsed: Any = None
    try:
        parsed = json.loads(text) if text.strip() else None
    except json.JSONDecodeError:
        parsed = None

    ok = status < 400
    if args.json:
        print(json.dumps(
            {"ok": ok, "target": target.name, "status": status, "headers": headers,
             "body": parsed if parsed is not None else text},
            indent=2, ensure_ascii=False,
        ))
    else:
        if text:
            if parsed is not None:
                print(json.dumps(parsed, indent=2, ensure_ascii=False))
            else:
                print(text)
        if not ok:
            print(f"HTTP {status}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
