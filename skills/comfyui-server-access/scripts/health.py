#!/usr/bin/env python3
"""Check ComfyUI target liveness, versions, RAM/VRAM, and queue depth."""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from _comfy import (
    ComfyError,
    Parser,
    SetupRequired,
    TargetConfig,
    add_target_args,
    configure_utf8_stdio,
    list_targets,
    print_error,
    request_json,
    resolve_target,
    resolve_timeout,
)

BYTES_PER_GIB = 1024**3


def _bytes_to_gib(value: Any) -> float | None:
    if isinstance(value, (int, float)) and value >= 0:
        return round(float(value) / BYTES_PER_GIB, 2)
    return None


def _summarize_devices(raw_devices: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_devices, list):
        return []
    devices: list[dict[str, Any]] = []
    for dev in raw_devices:
        if not isinstance(dev, dict):
            continue
        devices.append(
            {
                "name": dev.get("name"),
                "type": dev.get("type"),
                "vram_free_gib": _bytes_to_gib(dev.get("vram_free")),
                "vram_total_gib": _bytes_to_gib(dev.get("vram_total")),
            }
        )
    return devices


def probe_target(target: TargetConfig, timeout: float = 10.0) -> dict[str, Any]:
    """Query /system_stats and /prompt for a single ComfyUI target."""
    started = time.perf_counter()
    try:
        stats = request_json(target, "/system_stats", timeout=timeout)
        prompt_info = request_json(target, "/prompt", timeout=timeout)
    except ComfyError as exc:
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "ok": False,
            "target": target.name,
            "url": target.url,
            "note": target.note,
            "latency_ms": latency_ms,
            "error": str(exc),
        }

    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    system = stats.get("system") or {}
    exec_info = prompt_info.get("exec_info") or {}

    return {
        "ok": True,
        "target": target.name,
        "url": target.url,
        "note": target.note,
        "latency_ms": latency_ms,
        "comfyui_version": system.get("comfyui_version"),
        "pytorch_version": system.get("pytorch_version"),
        "os": system.get("os"),
        "ram_free_gib": _bytes_to_gib(system.get("ram_free")),
        "ram_total_gib": _bytes_to_gib(system.get("ram_total")),
        "queue_remaining": exec_info.get("queue_remaining"),
        "devices": _summarize_devices(stats.get("devices")),
    }


def _format_result(result: dict[str, Any]) -> str:
    label = f"{result['target']} ({result['url']})" if result.get("url") else str(result["target"])
    if not result["ok"]:
        if not result.get("url"):
            return f"[DOWN] {label} | {result['error']}"
        return f"[DOWN] {label} | {result['latency_ms']} ms | {result['error']}"

    parts = [
        f"[OK] {label}",
        f"{result['latency_ms']} ms",
        f"ComfyUI {result.get('comfyui_version') or '?'}",
        f"queue: {result.get('queue_remaining') if result.get('queue_remaining') is not None else '?'}",
    ]
    if result.get("ram_free_gib") is not None and result.get("ram_total_gib") is not None:
        parts.append(f"RAM free: {result['ram_free_gib']}/{result['ram_total_gib']} GiB")

    for dev in result.get("devices") or []:
        if dev.get("vram_free_gib") is not None and dev.get("vram_total_gib") is not None:
            dev_name = str(dev.get("name") or dev.get("type") or "device").split(":")[0].strip()
            parts.append(f"{dev_name} VRAM free: {dev['vram_free_gib']}/{dev['vram_total_gib']} GiB")

    return " | ".join(parts)


def parse_args(argv: list[str] | None = None) -> Any:
    parser = Parser(description="Check ComfyUI server liveness, resource stats, and queue depth.")
    parser.add_argument("--all", action="store_true", help="probe every target defined in config")
    add_target_args(parser, default_timeout=10.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(argv)
    results: list[dict[str, Any]] = []

    try:
        if args.all:
            if args.target:
                return print_error(ComfyError("--all cannot be combined with --target"), as_json=args.json)
            names = list_targets()
            for name in names:
                try:
                    target = resolve_target(target=name)
                except SetupRequired as exc:
                    return print_error(exc, as_json=args.json)
                except ComfyError as exc:
                    results.append(
                        {
                            "ok": False,
                            "target": name,
                            "url": None,
                            "note": "",
                            "latency_ms": 0.0,
                            "error": str(exc),
                        }
                    )
                    continue
                timeout = resolve_timeout(args.timeout, target, kind="http", fallback=10.0)
                results.append(probe_target(target, timeout=timeout))
        else:
            target = resolve_target(target=args.target)
            timeout = resolve_timeout(args.timeout, target, kind="http", fallback=10.0)
            results.append(probe_target(target, timeout=timeout))
    except ComfyError as exc:
        return print_error(exc, as_json=args.json)

    all_ok = all(item["ok"] for item in results)
    if args.json:
        print(json.dumps({"ok": all_ok, "results": results}, indent=2))
    else:
        for item in results:
            print(_format_result(item))

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
