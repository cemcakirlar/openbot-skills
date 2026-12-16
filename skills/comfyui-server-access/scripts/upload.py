#!/usr/bin/env python3
"""Upload a local media file to ComfyUI (/upload/image) and print its node reference."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from _comfy import (
    VALID_MEDIA_TYPES,
    ComfyError,
    Parser,
    TargetConfig,
    add_target_args,
    configure_utf8_stdio,
    print_error,
    request_multipart,
    resolve_target,
    resolve_timeout,
)


def build_node_ref(name: str, subfolder: str) -> str:
    clean_sub = subfolder.strip().strip("/\\").replace("\\", "/")
    return f"{clean_sub}/{name}" if clean_sub else name


def upload_file(
    target: TargetConfig,
    file_path: Path,
    *,
    name: str | None = None,
    media_type: str = "input",
    subfolder: str = "",
    overwrite: bool = False,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Upload file_path to ComfyUI and return descriptor including LoadImage 'ref'."""
    if not file_path.is_file():
        raise ComfyError(f"file not found: {file_path}")
    if media_type not in VALID_MEDIA_TYPES:
        raise ComfyError(
            f"invalid destination type '{media_type}'. Expected one of: {', '.join(VALID_MEDIA_TYPES)}"
        )

    fields: dict[str, str] = {"type": media_type}
    if subfolder:
        fields["subfolder"] = subfolder.strip("/\\")
    if overwrite:
        fields["overwrite"] = "true"

    resp = request_multipart(
        target,
        "/upload/image",
        file_field="image",
        file_path=file_path,
        upload_filename=name,
        fields=fields,
        timeout=timeout,
    )
    stored_name = str(resp["name"])
    stored_sub = str(resp.get("subfolder") or "")
    stored_type = str(resp.get("type") or media_type)
    return {
        "name": stored_name,
        "subfolder": stored_sub,
        "type": stored_type,
        "ref": build_node_ref(stored_name, stored_sub),
    }


def parse_args(argv: list[str] | None = None) -> Any:
    parser = Parser(
        description="Upload a media file to ComfyUI (/upload/image) and print its LoadImage reference."
    )
    parser.add_argument("file", type=Path, help="local path to the file to upload")
    parser.add_argument("--type", dest="media_type", choices=VALID_MEDIA_TYPES, default="input",
                        help="destination folder type (default: input)")
    parser.add_argument("--name", default=None, help="store under this filename instead of the local name")
    parser.add_argument("--subfolder", default="", help="optional subfolder under the ComfyUI input folder")
    parser.add_argument("--overwrite", action="store_true",
                        help="overwrite when a different file with the same name exists")
    add_target_args(parser, default_timeout=60.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(argv)
    try:
        target = resolve_target(target=args.target)
        timeout = resolve_timeout(args.timeout, target, kind="http", fallback=60.0)
        uploaded = upload_file(
            target,
            args.file,
            name=args.name,
            media_type=args.media_type,
            subfolder=args.subfolder,
            overwrite=args.overwrite,
            timeout=timeout,
        )
        payload: dict[str, Any] = {"ok": True, "target": target.name, **uploaded}
    except ComfyError as exc:
        return print_error(exc, as_json=args.json)
    except OSError as exc:
        return print_error(ComfyError(str(exc)), as_json=args.json)

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(uploaded["ref"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
