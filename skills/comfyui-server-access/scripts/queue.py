#!/usr/bin/env python3
"""Inspect ComfyUI queue, cancel/clear pending items, interrupt runs, or free memory."""

from __future__ import annotations

import json
import sys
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


def _summarize_queue_items(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []
    summary: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, list) and len(item) >= 2:
            summary.append({"number": item[0], "prompt_id": str(item[1])})
    return summary


def apply_queue_actions(
    target: TargetConfig,
    *,
    interrupt: bool = False,
    cancel: list[str] | None = None,
    clear: bool = False,
    free: bool = False,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Execute requested queue or memory actions and return updated queue state."""
    actions_taken: list[str] = []
    if interrupt:
        request_json(target, "/interrupt", method="POST", body={}, timeout=timeout, allow_empty=True)
        actions_taken.append("interrupt")

    if clear or cancel:
        q_body: dict[str, Any] = {}
        if clear:
            q_body["clear"] = True
            actions_taken.append("clear")
        if cancel:
            q_body["delete"] = cancel
            actions_taken.append(f"cancel({len(cancel)})")
        request_json(target, "/queue", method="POST", body=q_body, timeout=timeout, allow_empty=True)

    if free:
        request_json(
            target,
            "/free",
            method="POST",
            body={"unload_models": True, "free_memory": True},
            timeout=timeout,
            allow_empty=True,
        )
        actions_taken.append("free")

    raw_queue = request_json(target, "/queue", timeout=timeout)
    return {
        "ok": True,
        "target": target.name,
        "actions": actions_taken,
        "running": _summarize_queue_items(raw_queue.get("queue_running")),
        "pending": _summarize_queue_items(raw_queue.get("queue_pending")),
    }


def parse_args(argv: list[str] | None = None) -> Any:
    parser = Parser(
        description="Inspect ComfyUI queue, interrupt or cancel jobs, or free unloaded models and memory."
    )
    parser.add_argument("--interrupt", action="store_true", help="interrupt current execution (POST /interrupt)")
    parser.add_argument(
        "--cancel",
        action="append",
        default=[],
        metavar="PROMPT_ID",
        help="remove specific pending prompt_id values from the queue (repeatable)",
    )
    parser.add_argument("--clear", action="store_true", help="clear all pending items from the queue")
    parser.add_argument("--free", action="store_true", help="unload models and free memory (POST /free)")
    add_target_args(parser, default_timeout=10.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(argv)
    try:
        target = resolve_target(target=args.target)
        timeout = resolve_timeout(args.timeout, target, kind="http", fallback=10.0)
        payload = apply_queue_actions(
            target,
            interrupt=args.interrupt,
            cancel=args.cancel,
            clear=args.clear,
            free=args.free,
            timeout=timeout,
        )
    except ComfyError as exc:
        return print_error(exc, as_json=args.json)

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        if payload["actions"]:
            print(f"{target.name}: applied {', '.join(payload['actions'])}")
        print(f"{target.name}: running={len(payload['running'])} pending={len(payload['pending'])}")
        for item in payload["running"]:
            print(f"  [running #{item['number']}] {item['prompt_id']}")
        for item in payload["pending"]:
            print(f"  [pending #{item['number']}] {item['prompt_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
