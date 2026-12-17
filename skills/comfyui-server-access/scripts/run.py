#!/usr/bin/env python3
"""Submit an API-format workflow graph verbatim and wait for completion."""

from __future__ import annotations

import json
import socket
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from _comfy import (
    ComfyError,
    Parser,
    TargetConfig,
    add_target_args,
    configure_utf8_stdio,
    print_error,
    request_json,
    resolve_out_dir,
    resolve_target,
    resolve_timeout,
    websocket_url,
)
from _ws import SimpleWebSocket, WebSocketError
from fetch import download_outputs, extract_outputs


def load_workflow(source: str) -> dict[str, Any]:
    """Read a workflow JSON object from a file or stdin without changing it."""
    if source == "-":
        raw = sys.stdin.read()
        label = "stdin"
    else:
        path = Path(source)
        if not path.is_file():
            raise ComfyError(f"workflow file not found: {path}")
        raw = path.read_text(encoding="utf-8")
        label = str(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ComfyError(f"workflow from {label} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ComfyError(f"workflow from {label} must be a JSON object mapping node ids to nodes")
    return data


def _node_label(workflow: dict[str, Any], node_id: str | None) -> str:
    if not node_id:
        return "?"
    node = workflow.get(str(node_id))
    if isinstance(node, dict):
        title = (node.get("_meta") or {}).get("title")
        ctype = node.get("class_type")
        if title and ctype and title != ctype:
            return f"{node_id}:{title} ({ctype})"
        return f"{node_id}:{title or ctype or '?'}"
    return str(node_id)


def _last_frame(traceback_lines: Any) -> str | None:
    """The raise site only. A full traceback in the agent context gets repeated."""
    if not isinstance(traceback_lines, list):
        return None
    for line in reversed(traceback_lines):
        text = str(line).strip()
        if text:
            return text
    return None


def format_runtime_error(err: dict[str, Any]) -> str:
    node_id = err.get("node_id")
    node_type = err.get("node_type") or "?"
    exc_type = err.get("exception_type") or "ExecutionError"
    exc_msg = str(err.get("exception_message") or "Execution failed").strip()
    lines = [f"Node {node_id} ({node_type}): {exc_type}: {exc_msg}"]
    last = _last_frame(err.get("traceback"))
    if last:
        lines.append(f"Last frame: {last}")
    return "\n".join(lines)


def compact_error_detail(err: dict[str, Any]) -> dict[str, Any]:
    """Drop the traceback list. Keep the last frame so JSON output stays short."""
    detail = {key: value for key, value in err.items() if key != "traceback"}
    last = _last_frame(err.get("traceback"))
    if last:
        detail["traceback_tail"] = last
    return detail


def _extract_history_error(status_block: dict[str, Any]) -> dict[str, Any] | None:
    messages = status_block.get("messages")
    if not isinstance(messages, list):
        return None
    for entry in reversed(messages):
        if (
            isinstance(entry, list)
            and len(entry) == 2
            and entry[0] in ("execution_error", "execution_interrupted")
            and isinstance(entry[1], dict)
        ):
            return entry[1]
    return None


def _wait_via_ws(
    ws: SimpleWebSocket,
    prompt_id: str,
    workflow: dict[str, Any],
    *,
    timeout: float,
    quiet: bool,
) -> tuple[str, dict[str, Any] | None]:
    """Wait on an open WebSocket for prompt completion. Returns (status, error_data)."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ComfyError(f"timed out after {timeout:.0f}s waiting for prompt {prompt_id}")
        ws.settimeout(min(remaining, 30.0))

        try:
            frame = ws.recv_message()
        except socket.timeout:
            continue

        if frame is None:
            raise WebSocketError("Server closed WebSocket before completion.")
        kind, payload = frame
        if kind != "text" or not isinstance(payload, str):
            continue

        try:
            event = json.loads(payload)
        except json.JSONDecodeError:
            continue

        etype = event.get("type")
        data = event.get("data") or {}
        if data.get("prompt_id") != prompt_id:
            continue

        if etype == "execution_start" and not quiet:
            print(f"[ws] started {prompt_id}", file=sys.stderr)
        elif etype == "executing":
            node_id = data.get("node")
            if node_id is None:
                return ("success", None)
            if not quiet:
                print(f"[ws] executing {_node_label(workflow, node_id)}", file=sys.stderr)
        elif etype == "progress" and not quiet:
            val, max_val = data.get("value"), data.get("max")
            if isinstance(val, int) and isinstance(max_val, int) and max_val > 0:
                print(f"[ws] progress {val}/{max_val}", file=sys.stderr)
        elif etype == "execution_success":
            return ("success", None)
        elif etype == "execution_interrupted":
            return ("interrupted", data)
        elif etype == "execution_error":
            return ("error", data)


def _poll_history(
    target: TargetConfig,
    prompt_id: str,
    *,
    timeout: float,
    poll_interval: float,
    quiet: bool,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        history = request_json(target, f"/history/{prompt_id}", timeout=15.0)
        if isinstance(history, dict) and prompt_id in history:
            return history[prompt_id]
        if time.monotonic() >= deadline:
            raise ComfyError(f"timed out after {timeout:.0f}s polling /history/{prompt_id}")
        if not quiet:
            print(f"[poll] waiting for {prompt_id}...", file=sys.stderr)
        time.sleep(poll_interval)


def execute_workflow(
    target: TargetConfig,
    workflow: dict[str, Any],
    *,
    wait: bool = True,
    timeout: float = 600.0,
    http_timeout: float = 30.0,
    poll_interval: float = 1.0,
    out_dir: Path | None = None,
    quiet: bool = False,
) -> dict[str, Any]:
    """Queue an API workflow dict on target and optionally wait and fetch outputs."""
    started = time.perf_counter()
    client_id = uuid.uuid4().hex
    ws: SimpleWebSocket | None = None

    if wait:
        try:
            ws = SimpleWebSocket.connect(
                websocket_url(target, client_id),
                headers=target.headers,
                timeout=min(http_timeout, 15.0),
            )
        except (WebSocketError, OSError) as exc:
            if not quiet:
                print(f"[ws] connect failed ({exc}); falling back to /history polling", file=sys.stderr)
            ws = None

    try:
        resp = request_json(
            target,
            "/prompt",
            method="POST",
            body={"prompt": workflow, "client_id": client_id},
            timeout=http_timeout,
        )
        prompt_id = str(resp["prompt_id"])

        if not wait:
            return {
                "ok": True,
                "target": target.name,
                "prompt_id": prompt_id,
                "number": resp.get("number"),
                "status": "queued",
                "outputs": [],
                "downloaded": [],
                "error": None,
                "error_detail": None,
            }

        wait_mode = "poll"
        ws_status: str | None = None
        err_data: dict[str, Any] | None = None
        if ws is not None:
            wait_mode = "ws"
            try:
                ws_status, err_data = _wait_via_ws(
                    ws, prompt_id, workflow, timeout=timeout, quiet=quiet
                )
            except (WebSocketError, OSError) as exc:
                if not quiet:
                    print(f"[ws] dropped ({exc}); falling back to /history polling", file=sys.stderr)
                wait_mode = "ws+poll_fallback"
    finally:
        if ws is not None:
            ws.close()

    remaining = max(5.0, timeout - (time.perf_counter() - started))
    entry = _poll_history(
        target,
        prompt_id,
        timeout=remaining,
        poll_interval=poll_interval,
        quiet=True if ws_status is not None else quiet,
    )

    status_block = entry.get("status") or {}
    status_str = ws_status or str(status_block.get("status_str") or "unknown")
    if err_data is None and status_str != "success":
        err_data = _extract_history_error(status_block)
    err_text = format_runtime_error(err_data) if err_data else None
    outputs = extract_outputs(entry)
    downloaded = (
        download_outputs(target, outputs, out_dir, timeout=max(http_timeout, 60.0))
        if out_dir and outputs
        else []
    )
    elapsed_s = round(time.perf_counter() - started, 2)

    return {
        "ok": status_str == "success",
        "target": target.name,
        "prompt_id": prompt_id,
        "status": status_str,
        "wait_mode": wait_mode,
        "elapsed_s": elapsed_s,
        "outputs": outputs,
        "downloaded": downloaded,
        "error": err_text,
        "error_detail": compact_error_detail(err_data) if err_data else None,
    }


def print_run_result(result: dict[str, Any], *, as_json: bool) -> int:
    if as_json:
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1

    if result["status"] == "queued":
        print(f"queued prompt_id={result['prompt_id']} number={result.get('number')}")
        return 0

    print(
        f"[{str(result['status']).upper()}] prompt_id={result['prompt_id']} "
        f"({result.get('wait_mode')}, {result.get('elapsed_s')}s)"
    )
    for item in result.get("outputs") or []:
        print(f"  output: {item['type']}/{item['subfolder']}/{item['filename']}".replace("//", "/"))
    for path in result.get("downloaded") or []:
        print(f"  saved:  {path}")
    if result.get("error"):
        print(result["error"], file=sys.stderr)
    return 0 if result["ok"] else 1


def parse_args(argv: list[str] | None = None) -> Any:
    parser = Parser(
        description="Submit a ComfyUI API-format workflow graph, wait via WebSocket or /history, and inspect outputs."
    )
    parser.add_argument("workflow", help="path to API workflow JSON (or '-' for stdin)")
    parser.add_argument("--no-wait", action="store_true", help="queue prompt and exit with prompt_id")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="download output files via /view (env: COMFYUI_OUT_DIR)",
    )
    parser.add_argument("--quiet", action="store_true", help="suppress progress logs on stderr")
    add_target_args(parser, default_timeout=600.0, timeout_kind="run")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(argv)
    quiet = args.quiet or args.json
    try:
        workflow = load_workflow(args.workflow)
        target = resolve_target(target=args.target)
        run_timeout = resolve_timeout(args.timeout, target, kind="run", fallback=600.0)
        http_timeout = resolve_timeout(None, target, kind="http", fallback=30.0)
        out_dir = resolve_out_dir(args.out_dir, target, fallback=None)
        result = execute_workflow(
            target,
            workflow,
            wait=not args.no_wait,
            timeout=run_timeout,
            http_timeout=http_timeout,
            out_dir=out_dir,
            quiet=quiet,
        )
        return print_run_result(result, as_json=args.json)
    except ComfyError as exc:
        return print_error(exc, as_json=args.json)
    except OSError as exc:
        return print_error(ComfyError(str(exc)), as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
