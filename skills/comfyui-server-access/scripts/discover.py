#!/usr/bin/env python3
"""Discover ComfyUI model folders, model files, embeddings, node schemas, and nodes."""

from __future__ import annotations

import json
import sys
import urllib.parse
from typing import Any

from _comfy import (
    ComfyError,
    Parser,
    TargetConfig,
    add_target_args,
    configure_utf8_stdio,
    print_error,
    request_json,
    resolve_target,
    resolve_timeout,
)


def filter_items(items: list[str], substr: str | None) -> list[str]:
    if not substr:
        return items
    needle = substr.lower()
    return [item for item in items if needle in item.lower()]


def fetch_node_schema(target: TargetConfig, node_class: str, *, timeout: float = 15.0) -> dict[str, Any]:
    encoded = urllib.parse.quote(node_class, safe="")
    raw = request_json(target, f"/object_info/{encoded}", timeout=timeout)
    if not isinstance(raw, dict) or node_class not in raw:
        raise ComfyError(f"node class '{node_class}' not found on target '{target.name}'")
    return raw[node_class]


def fetch_discovery_list(
    target: TargetConfig,
    *,
    models_folder: str | None = None,
    embeddings: bool = False,
    nodes: bool = False,
    filter_text: str | None = None,
    timeout: float = 15.0,
) -> tuple[str, list[str]]:
    if models_folder:
        encoded = urllib.parse.quote(models_folder, safe="")
        items = request_json(target, f"/models/{encoded}", timeout=timeout)
        kind = f"models/{models_folder}"
    elif embeddings:
        items = request_json(target, "/embeddings", timeout=timeout)
        kind = "embeddings"
    elif nodes:
        obj_info = request_json(target, "/object_info", timeout=max(timeout, 30.0))
        items = sorted(obj_info.keys()) if isinstance(obj_info, dict) else []
        kind = "nodes"
    else:
        items = request_json(target, "/models", timeout=timeout)
        kind = "folders"
    if not isinstance(items, list):
        raise ComfyError(f"unexpected response for {kind}: expected a list")
    return kind, filter_items([str(x) for x in items], filter_text)


def _format_node_schema(node_class: str, info: dict[str, Any]) -> str:
    lines = [
        f"{node_class} (category: {info.get('category') or '-'}, output: {', '.join(info.get('output') or []) or '-'})"
    ]
    input_block = info.get("input") or {}
    for section in ("required", "optional"):
        fields = input_block.get(section)
        if not isinstance(fields, dict) or not fields:
            continue
        lines.append(f"  {section}:")
        for name, spec in fields.items():
            if isinstance(spec, list) and spec:
                head = spec[0]
                if isinstance(head, list):
                    preview = ", ".join(str(x) for x in head[:5])
                    more = f", ... (+{len(head) - 5})" if len(head) > 5 else ""
                    lines.append(f"    {name}: CHOICE[{preview}{more}]")
                else:
                    opts = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
                    default_str = f" default={opts['default']!r}" if "default" in opts else ""
                    lines.append(f"    {name}: {head}{default_str}")
            else:
                lines.append(f"    {name}: {spec!r}")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> Any:
    parser = Parser(
        description="List ComfyUI model folders, model files, embeddings, nodes, or one node schema."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--folder", metavar="FOLDER", help="list model files inside one model folder")
    group.add_argument("--embeddings", action="store_true", help="list embedding names")
    group.add_argument("--nodes", action="store_true", help="list registered node class names")
    group.add_argument("--schema", metavar="NODE_CLASS", help="show the input schema of one node class")
    parser.add_argument("--filter", help="keep only items containing this substring")
    add_target_args(parser, default_timeout=15.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(argv)
    try:
        target = resolve_target(target=args.target)
        timeout = resolve_timeout(args.timeout, target, kind="http", fallback=15.0)
        if args.schema:
            info = fetch_node_schema(target, args.schema, timeout=timeout)
            payload: dict[str, Any] = {
                "ok": True,
                "target": target.name,
                "kind": "schema",
                "node_class": args.schema,
                "schema": info,
            }
            if args.json:
                print(json.dumps(payload, indent=2, ensure_ascii=False))
            else:
                print(_format_node_schema(args.schema, info))
            return 0
        kind, items = fetch_discovery_list(
            target,
            models_folder=args.folder,
            embeddings=args.embeddings,
            nodes=args.nodes,
            filter_text=args.filter,
            timeout=timeout,
        )
    except ComfyError as exc:
        return print_error(exc, as_json=args.json)

    if args.json:
        print(json.dumps({"ok": True, "target": target.name, "kind": kind, "items": items},
                         indent=2, ensure_ascii=False))
    else:
        for item in items:
            print(item)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
