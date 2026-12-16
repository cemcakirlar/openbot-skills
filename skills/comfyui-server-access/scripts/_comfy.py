"""ComfyUI target resolution, HTTP/WebSocket helpers, and error formatting."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import config

DEFAULT_HEADERS = {
    "User-Agent": "comfyui-server-access/0.1",
    "Accept": "application/json",
}
VALID_MEDIA_TYPES = ("output", "temp", "input")


def configure_utf8_stdio() -> None:
    """Prevent legacy codepage crashes on Unicode output."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means setup is required."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


class ComfyError(RuntimeError):
    """Raised when configuration, authentication, or ComfyUI HTTP calls fail."""

    exit_code = 1

    def __init__(self, message: str, *, status_code: int | None = None, detail: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


class SetupRequired(ComfyError):
    """Raised when config or a named secret is missing; exit 2, run setup."""

    exit_code = 2


@dataclass(frozen=True)
class TargetConfig:
    name: str
    url: str
    headers: dict[str, str]
    note: str = ""
    raw_entry: dict[str, Any] = field(default_factory=dict)
    global_defaults: dict[str, Any] = field(default_factory=dict)


def load_config() -> dict[str, Any]:
    try:
        return config.load()
    except config.ConfigMissing as exc:
        raise SetupRequired(str(exc)) from exc


def list_targets() -> list[str]:
    return sorted(load_config()["targets"].keys())


def resolve_target(target: str | None = None) -> TargetConfig:
    """Resolve CLI > COMFYUI_TARGET > default_target, with COMFYUI_URL override."""
    cfg = load_config()
    target_name = (
        (target or "").strip()
        or os.environ.get("COMFYUI_TARGET", "").strip()
        or str(cfg.get("default_target") or "").strip()
    )
    if not target_name:
        raise SetupRequired(
            "no target selected and 'default_target' is unset; "
            "run scripts/setup.py --url <base-url> --default"
        )

    entry = cfg["targets"].get(target_name)
    if not isinstance(entry, dict) or not entry.get("url"):
        available = ", ".join(sorted(cfg["targets"])) or "(none)"
        if target or os.environ.get("COMFYUI_TARGET", "").strip():
            raise ComfyError(f"unknown target '{target_name}'. Available: {available}")
        raise SetupRequired(
            f"target '{target_name}' is not configured; "
            "run scripts/setup.py --url <base-url>"
        )

    env_url = os.environ.get("COMFYUI_URL", "").strip()
    if env_url:
        url = config.normalise_url(env_url)
        if not url:
            raise ComfyError("COMFYUI_URL is not a valid http(s) base URL")
    else:
        url = config.normalise_url(str(entry["url"]))
        if not url:
            raise SetupRequired(
                f"target '{target_name}' has an invalid base URL in config; "
                f"run scripts/setup.py --url <base-url> --name {target_name}"
            )

    headers = dict(DEFAULT_HEADERS)
    key_map = entry.get("headers_from_keys") or {}
    if not isinstance(key_map, dict):
        raise ComfyError(f"invalid 'headers_from_keys' for target '{target_name}'")

    for header_name, key_name in key_map.items():
        env_name = str(key_name).strip()
        if not env_name:
            raise ComfyError(f"empty secret name for header '{header_name}' on target '{target_name}'")
        value = os.environ.get(env_name, "").strip()
        if not value:
            raise SetupRequired(
                f"missing secret '{env_name}' for header '{header_name}' on target '{target_name}'. "
                "Resolve it through the secret flow and set it only in the environment "
                "of this command."
            )
        headers[str(header_name)] = value

    return TargetConfig(
        name=str(target_name),
        url=url,
        headers=headers,
        note=str(entry.get("note") or ""),
        raw_entry=dict(entry),
        global_defaults=dict(cfg),
    )


def _layered_setting(
    cli_value: Any,
    env_key: str,
    target: TargetConfig,
    config_key: str,
    fallback: Any = None,
) -> tuple[Any, str]:
    if cli_value is not None:
        return cli_value, "cli"
    env_val = os.environ.get(env_key, "").strip()
    if env_val:
        return env_val, env_key
    if config_key in target.raw_entry and target.raw_entry[config_key] is not None:
        return target.raw_entry[config_key], f"targets.{target.name}.{config_key}"
    if config_key in target.global_defaults and target.global_defaults[config_key] is not None:
        return target.global_defaults[config_key], config_key
    return fallback, "default"


def resolve_timeout(
    cli_value: float | None,
    target: TargetConfig,
    *,
    kind: str = "http",
    fallback: float = 10.0,
) -> float:
    """Resolve http or run timeout across CLI, env, target and host config."""
    if kind == "run":
        env_key, config_key = "COMFYUI_RUN_TIMEOUT", "run_timeout"
    else:
        env_key, config_key = "COMFYUI_HTTP_TIMEOUT", "http_timeout"
    raw, source = _layered_setting(cli_value, env_key, target, config_key, fallback)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ComfyError(f"invalid timeout from {source}: {raw!r}") from exc
    if value <= 0:
        raise ComfyError(f"timeout from {source} must be positive, got {value}")
    return value


def resolve_out_dir(cli_value: Path | None, target: TargetConfig, *, fallback: Path | None = None) -> Path | None:
    raw, _ = _layered_setting(cli_value, "COMFYUI_OUT_DIR", target, "out_dir", fallback)
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return raw if isinstance(raw, Path) else Path(str(raw).strip()).expanduser()


def _format_http_error(code: int, method: str, path: str, body_text: str, reason: Any) -> ComfyError:
    raw = body_text.strip()
    if not raw:
        return ComfyError(f"HTTP {code} on {method} {path}: {reason}", status_code=code)

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        snippet = raw if len(raw) <= 2000 else f"{raw[:2000]}... [truncated {len(raw)} chars]"
        return ComfyError(f"HTTP {code} on {method} {path}: {snippet}", status_code=code, detail=raw)

    lines = [f"HTTP {code} on {method} {path}"]
    if isinstance(parsed, dict):
        top_err = parsed.get("error")
        if isinstance(top_err, dict):
            msg = top_err.get("message") or top_err.get("type") or "Error"
            details = top_err.get("details")
            lines.append(f"  {top_err.get('type')}: {msg}" + (f" - {details}" if details else ""))
        elif top_err is not None:
            lines.append(f"  {top_err}")

        node_errors = parsed.get("node_errors")
        if isinstance(node_errors, dict) and node_errors:
            for nid, info in node_errors.items():
                if not isinstance(info, dict):
                    lines.append(f"  node {nid}: {info}")
                    continue
                ctype = info.get("class_type") or "?"
                for err in info.get("errors") or []:
                    if isinstance(err, dict):
                        etype = err.get("type") or "error"
                        emsg = err.get("message") or ""
                        edetails = err.get("details") or ""
                        line = f"  node {nid} ({ctype}): [{etype}] {emsg}"
                        if edetails:
                            line += f" - {edetails}"
                        lines.append(line)
                    else:
                        lines.append(f"  node {nid} ({ctype}): {err}")

        if len(lines) == 1:
            lines.append(json.dumps(parsed, indent=2, ensure_ascii=False))
    else:
        lines.append(json.dumps(parsed, ensure_ascii=False))

    return ComfyError("\n".join(lines), status_code=code, detail=parsed)


def _send_request(
    req: urllib.request.Request,
    full_url: str,
    method: str,
    path: str,
    timeout: float,
) -> bytes:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        raise _format_http_error(exc.code, method, path, body_text, exc.reason) from exc
    except urllib.error.URLError as exc:
        raise ComfyError(f"connection failed for {full_url}: {exc.reason}") from exc
    except OSError as exc:
        raise ComfyError(f"network error for {full_url}: {exc}") from exc


def request_json(
    target: TargetConfig,
    path: str,
    *,
    method: str = "GET",
    body: Any = None,
    timeout: float = 10.0,
    allow_empty: bool = False,
) -> Any:
    """Send one request to a ComfyUI endpoint and decode its JSON response."""
    if not path.startswith("/"):
        path = "/" + path
    full_url = f"{target.url}{path}"

    headers = dict(target.headers)
    data: bytes | None = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(full_url, data=data, headers=headers, method=method.upper())
    raw = _send_request(req, full_url, method.upper(), path, timeout).decode("utf-8")

    if allow_empty and not raw.strip():
        return None

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        snippet = raw.strip()[:400]
        raise ComfyError(f"non-JSON response from {full_url}: {snippet}") from exc


def request_raw(
    target: TargetConfig,
    path: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    content_type: str | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict[str, str], bytes]:
    """Send a request without raising on HTTP error status; return status, headers, body."""
    if not path.startswith("/"):
        path = "/" + path
    full_url = f"{target.url}{path}"
    headers = dict(target.headers)
    headers["Accept"] = "*/*"
    if body is not None and content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(full_url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, payload
    except urllib.error.URLError as exc:
        raise ComfyError(f"connection failed for {full_url}: {exc.reason}") from exc
    except OSError as exc:
        raise ComfyError(f"network error for {full_url}: {exc}") from exc


def download_file(
    target: TargetConfig,
    path: str,
    dest_path: Path,
    *,
    timeout: float = 60.0,
) -> Path:
    """Download a binary file from a ComfyUI endpoint (for example /view)."""
    if not path.startswith("/"):
        path = "/" + path
    full_url = f"{target.url}{path}"

    headers = dict(target.headers)
    headers["Accept"] = "*/*"
    req = urllib.request.Request(full_url, headers=headers, method="GET")
    data = _send_request(req, full_url, "GET", path, timeout)

    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(data)
    except OSError as exc:
        raise ComfyError(f"cannot write {dest_path}: {exc}") from exc
    return dest_path


def _sanitize_disposition_token(
    value: str,
    *,
    label: str,
    is_filename: bool = False,
) -> str:
    if "\r" in value or "\n" in value or "\x00" in value:
        raise ComfyError(f"invalid control character in multipart {label}")
    cleaned = value.replace('"', "").replace(";", "")
    if is_filename:
        cleaned = Path(cleaned.replace("\\", "/")).name
    if not cleaned:
        raise ComfyError(f"empty multipart {label}")
    return cleaned


def request_multipart(
    target: TargetConfig,
    path: str,
    *,
    file_field: str,
    file_path: Path,
    upload_filename: str | None = None,
    fields: dict[str, str] | None = None,
    timeout: float = 60.0,
) -> Any:
    """Upload a file using multipart/form-data and decode the JSON response."""
    if not path.startswith("/"):
        path = "/" + path
    full_url = f"{target.url}{path}"

    boundary = f"----comfyui-server-access-{uuid.uuid4().hex}"
    safe_field = _sanitize_disposition_token(file_field, label="file_field")
    safe_filename = _sanitize_disposition_token(
        upload_filename or file_path.name,
        label="filename",
        is_filename=True,
    )
    content_type = mimetypes.guess_type(safe_filename)[0] or "application/octet-stream"
    file_bytes = file_path.read_bytes()

    parts: list[bytes] = []
    for k, v in (fields or {}).items():
        safe_key = _sanitize_disposition_token(str(k), label="field name")
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{safe_key}"\r\n\r\n'
                f"{v}\r\n"
            ).encode("utf-8")
        )

    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{safe_field}"; filename="{safe_filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        + file_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    headers = dict(target.headers)
    headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"

    req = urllib.request.Request(full_url, data=body, headers=headers, method="POST")
    raw = _send_request(req, full_url, "POST", path, timeout).decode("utf-8")

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        snippet = raw.strip()[:400]
        raise ComfyError(f"non-JSON response from {full_url}: {snippet}") from exc


def websocket_url(target: TargetConfig, client_id: str) -> str:
    """Convert the HTTP(S) base URL to its /ws?clientId=... WebSocket URL."""
    parsed = urllib.parse.urlsplit(target.url)
    scheme = "wss" if parsed.scheme == "https" else "ws"
    base_path = parsed.path.rstrip("/")
    query = urllib.parse.urlencode({"clientId": client_id})
    return urllib.parse.urlunsplit((scheme, parsed.netloc, f"{base_path}/ws", query, ""))


def add_target_args(
    parser: argparse.ArgumentParser,
    *,
    default_timeout: float = 10.0,
    timeout_kind: str = "http",
) -> None:
    parser.add_argument(
        "--target",
        help="target name from config (env: COMFYUI_TARGET, default: default_target)",
    )
    env_hint = "COMFYUI_RUN_TIMEOUT" if timeout_kind == "run" else "COMFYUI_HTTP_TIMEOUT"
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help=f"timeout in seconds (env: {env_hint}, fallback: {default_timeout:g})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print machine-readable JSON output",
    )


def print_error(exc: ComfyError, *, as_json: bool = False, exit_code: int | None = None) -> int:
    code = exit_code if exit_code is not None else getattr(exc, "exit_code", 1)
    message = str(exc)
    if code == 2 and "setup.py" not in message:
        message = f"{message}\nRun: python3 scripts/setup.py"
    if as_json:
        payload: dict[str, Any] = {"ok": False, "error": message}
        if code == 2:
            payload["setup_required"] = True
        if exc.status_code is not None:
            payload["status_code"] = exc.status_code
        if exc.detail is not None:
            payload["server_error"] = exc.detail
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Error: {message}", file=sys.stderr)
    return code
