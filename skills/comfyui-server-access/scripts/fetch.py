#!/usr/bin/env python3
"""Inspect /history outputs or download media files from ComfyUI via /view."""

from __future__ import annotations

import json
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from _comfy import (
    VALID_MEDIA_TYPES,
    ComfyError,
    Parser,
    TargetConfig,
    add_target_args,
    configure_utf8_stdio,
    download_file,
    print_error,
    request_json,
    resolve_out_dir,
    resolve_target,
    resolve_timeout,
)


def extract_outputs(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract output media descriptors from a single /history/{prompt_id} entry."""
    files: list[dict[str, Any]] = []
    outputs = entry.get("outputs") or {}
    if not isinstance(outputs, dict):
        return files

    for node_id, node_out in outputs.items():
        if not isinstance(node_out, dict):
            continue
        for media_key, items in node_out.items():
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and item.get("filename"):
                    files.append(
                        {
                            "node_id": str(node_id),
                            "kind": str(media_key),
                            "filename": str(item["filename"]),
                            "subfolder": str(item.get("subfolder") or ""),
                            "type": str(item.get("type") or "output"),
                        }
                    )
    return files


def fetch_history_entry(
    target: TargetConfig,
    prompt_id: str,
    *,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Fetch a single prompt_id entry from /history/{prompt_id}."""
    history = request_json(target, f"/history/{prompt_id}", timeout=timeout)
    if not isinstance(history, dict) or prompt_id not in history:
        raise ComfyError(f"prompt '{prompt_id}' not found in /history on target '{target.name}'")
    return history[prompt_id]


def _safe_dest_path(out_dir: Path, subfolder: str, filename: str) -> Path:
    """Resolve an output path inside out_dir and block directory traversal."""
    if not filename or "/" in filename or "\\" in filename or filename in (".", ".."):
        raise ComfyError(f"unsafe output filename from server: {filename!r}")

    raw_sub = subfolder.strip()
    if raw_sub.startswith(("/", "\\")):
        raise ComfyError(f"unsafe absolute output subfolder from server: {subfolder!r}")
    clean_sub = raw_sub.replace("\\", "/").rstrip("/")
    rel_sub = Path(clean_sub) if clean_sub else Path()
    if rel_sub.is_absolute() or ".." in rel_sub.parts:
        raise ComfyError(f"unsafe output subfolder from server: {subfolder!r}")

    base = out_dir.resolve()
    dest_rel = out_dir / rel_sub / filename
    if not dest_rel.resolve().is_relative_to(base):
        raise ComfyError(f"output path escapes target directory: {subfolder!r}/{filename!r}")
    return dest_rel


def download_outputs(
    target: TargetConfig,
    outputs: list[dict[str, Any]],
    out_dir: Path,
    *,
    timeout: float = 60.0,
) -> list[str]:
    """Download each output item via GET /view into out_dir, preserving subfolder."""
    downloaded: list[str] = []
    for item in outputs:
        filename = str(item["filename"])
        subfolder = str(item.get("subfolder") or "")
        params: dict[str, str] = {
            "filename": filename,
            "type": str(item.get("type") or "output"),
        }
        if subfolder:
            params["subfolder"] = subfolder
        query = urllib.parse.urlencode(params)
        dest = _safe_dest_path(out_dir, subfolder, filename)
        download_file(target, f"/view?{query}", dest, timeout=timeout)
        downloaded.append(str(dest))
    return downloaded


def parse_file_spec(
    spec: str,
    *,
    media_type: str | None = None,
    subfolder: str | None = None,
) -> dict[str, Any]:
    """Parse 'filename', 'sub/filename', or 'output/sub/filename' into a /view descriptor."""
    clean = spec.strip().replace("\\", "/").lstrip("/")
    if not clean or clean.endswith("/"):
        raise ComfyError(f"invalid file specifier: {spec!r}")

    parts = [p for p in clean.split("/") if p]
    if any(p == ".." for p in parts):
        raise ComfyError(f"invalid path traversal in file specifier: {spec!r}")

    inferred_type = "output"
    if media_type is None and len(parts) >= 2 and parts[0] in VALID_MEDIA_TYPES:
        inferred_type = parts[0]
        parts = parts[1:]

    filename = parts[-1]
    inferred_sub = "/".join(parts[:-1])
    return {
        "filename": filename,
        "subfolder": inferred_sub if subfolder is None else subfolder.strip("/\\"),
        "type": media_type or inferred_type,
    }


def parse_args(argv: list[str] | None = None) -> Any:
    parser = Parser(
        description="Fetch ComfyUI outputs by prompt ID (/history + /view) or by file path (/view)."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--prompt-id", help="prompt UUID to inspect/download from /history/{prompt_id}")
    source.add_argument(
        "--file",
        help="file name or path such as 'sample_00001_.png' or 'output/sub/file.png' (or 'temp/...')",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="download directory (env: COMFYUI_OUT_DIR, fallback: current dir)",
    )
    parser.add_argument("--list-only", action="store_true",
                        help="with --prompt-id, list outputs without downloading")
    add_target_args(parser, default_timeout=60.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(argv)
    try:
        target = resolve_target(target=args.target)
        timeout = resolve_timeout(args.timeout, target, kind="http", fallback=60.0)
        out_dir = resolve_out_dir(args.out_dir, target, fallback=Path(".")) or Path(".")
        if args.prompt_id:
            entry = fetch_history_entry(target, args.prompt_id, timeout=min(timeout, 30.0))
            outputs = extract_outputs(entry)
            downloaded = (
                []
                if args.list_only or not outputs
                else download_outputs(target, outputs, out_dir, timeout=timeout)
            )
            payload: dict[str, Any] = {
                "ok": True,
                "target": target.name,
                "prompt_id": args.prompt_id,
                "outputs": outputs,
                "downloaded": downloaded,
            }
        else:
            if args.list_only:
                raise ComfyError("--list-only can only be used with --prompt-id")
            item = parse_file_spec(args.file)
            downloaded = download_outputs(target, [item], out_dir, timeout=timeout)
            outputs = [item]
            payload = {
                "ok": True,
                "target": target.name,
                "outputs": outputs,
                "downloaded": downloaded,
            }
    except ComfyError as exc:
        return print_error(exc, as_json=args.json)

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        for item in payload["outputs"]:
            print(f"output: {item['type']}/{item['subfolder']}/{item['filename']}".replace("//", "/"))
        for path in payload["downloaded"]:
            print(f"saved:  {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
