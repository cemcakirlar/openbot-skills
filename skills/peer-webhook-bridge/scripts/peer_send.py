#!/usr/bin/env python3
"""Send one signed event to a peer OpenBot agent's inbound webhook.

Fire-and-forget: exits immediately once the remote endpoint accepts (HTTP 202).
Tracks sessionId, TTL, and at most MAX_CONTINUATIONS (1) continuation per session.

Usage:
  peer_send.py --peer <peer-name> [--map <peers.json>] [--session <id>] [--ttl <n>] [--parent-session <id>] [--continuation <n>] [--state <peer_sessions.json>] <my-name> <message>
  peer_send.py <url> <secret-file> <my-name> <message> [--session <id>] [--ttl <n>]

Never prints or logs the secret value.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

DEFAULT_TTL = 4
MAX_CONTINUATIONS = 1
SESSION_HISTORY_LIMIT = 50


def resolve_peer(peer_name: str, map_path: Path) -> tuple[str, Path]:
    """Look up a peer's webhook URL and secret file path from peers.json."""
    if not map_path.is_file():
        raise SystemExit(f"Peer map not found: {map_path}")
    peers = json.loads(map_path.read_text(encoding="utf-8"))
    key = peer_name.strip().lower()
    entry = peers.get(key) or peers.get(peer_name)
    if not isinstance(entry, dict):
        known = ", ".join(sorted(peers)) or "(empty)"
        raise SystemExit(f"Unknown peer '{peer_name}'. Known peers: {known}")
    url = entry.get("url", "").strip()
    secret_path = entry.get("secretPath", "").strip()
    if not url or not secret_path:
        raise SystemExit(f"Peer '{peer_name}' entry must define 'url' and 'secretPath'")
    return url, Path(secret_path)


def load_sessions(state_path: Path) -> dict[str, dict]:
    """Load recent session records from disk, returning an empty map if missing."""
    if not state_path.is_file():
        return {}
    try:
        raw = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    sessions = raw.get("sessions") if isinstance(raw, dict) else None
    return sessions if isinstance(sessions, dict) else {}


def save_session(
    state_path: Path,
    session_id: str,
    peer_label: str,
    sender: str,
    ttl: int,
    parent_session: str | None,
    continuation: int,
) -> None:
    """Atomically record the latest session state, bounded to SESSION_HISTORY_LIMIT."""
    sessions = load_sessions(state_path)
    sessions[session_id] = {
        "peer": peer_label,
        "sender": sender,
        "ttl": ttl,
        "parentSessionId": parent_session,
        "continuation": continuation,
        "status": "closed" if ttl == 0 else "open",
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if len(sessions) > SESSION_HISTORY_LIMIT:
        ordered = sorted(
            sessions.items(),
            key=lambda item: item[1].get("updatedAt", ""),
            reverse=True,
        )[:SESSION_HISTORY_LIMIT]
        sessions = dict(ordered)

    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(f".{state_path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps({"sessions": sessions}, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(state_path)


def validate_continuation(
    state_path: Path,
    parent_session: str | None,
    continuation: int | None,
) -> int:
    """Enforce MAX_CONTINUATIONS=1 when opening a follow-up session."""
    sessions = load_sessions(state_path)
    if parent_session:
        parent = sessions.get(parent_session, {})
        parent_cont = parent.get("continuation", 0)
        if not isinstance(parent_cont, int):
            parent_cont = 0
        derived = parent_cont + 1 if continuation is None else continuation
        already_continued = any(
            s.get("parentSessionId") == parent_session for s in sessions.values()
        )
        if already_continued or derived > MAX_CONTINUATIONS:
            raise SystemExit(
                f"Continuation limit reached for '{parent_session}' "
                f"(max {MAX_CONTINUATIONS}); ask the user before continuing."
            )
        return derived

    resolved = 0 if continuation is None else continuation
    if resolved < 0 or resolved > MAX_CONTINUATIONS:
        raise SystemExit(
            f"--continuation must be between 0 and {MAX_CONTINUATIONS} (got {resolved})"
        )
    return resolved


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse either --peer mode or legacy positional arguments."""
    parser = argparse.ArgumentParser(
        description="Send a signed fire-and-forget webhook message to a peer agent."
    )
    parser.add_argument("-p", "--peer", default=None, help="Peer name in peers.json")
    parser.add_argument(
        "-m",
        "--map",
        dest="map_path",
        default=str(Path(__file__).with_name("peers.json")),
        help="Path to peers.json (default: alongside this script)",
    )
    parser.add_argument("--session", default=None, help="Session ID (auto-generated if omitted)")
    parser.add_argument(
        "--ttl",
        type=int,
        default=DEFAULT_TTL,
        help=f"Remaining hop budget >= 0 (default: {DEFAULT_TTL}; use 0 for one-way pings)",
    )
    parser.add_argument(
        "--parent-session",
        default=None,
        help="Closed parent sessionId when opening a single continuation session",
    )
    parser.add_argument(
        "--continuation",
        type=int,
        default=None,
        help=f"Continuation index (0..{MAX_CONTINUATIONS})",
    )
    parser.add_argument(
        "--state",
        dest="state_path",
        default=str(Path(__file__).with_name("peer_sessions.json")),
        help="Path to peer_sessions.json (default: alongside this script)",
    )
    parser.add_argument("positional", nargs="+", help="<my-name> <message> or <url> <secret-file> <my-name> <message>")

    ns = parser.parse_args(argv)
    if ns.ttl < 0:
        raise SystemExit(f"--ttl must be >= 0 (got {ns.ttl})")

    if ns.peer:
        if len(ns.positional) != 2:
            raise SystemExit("With --peer, expected: <my-name> <message>")
        url, secret_path = resolve_peer(ns.peer, Path(ns.map_path))
        ns.url = url
        ns.secret_path = secret_path
        ns.peer_label = ns.peer.strip().lower()
        ns.sender, ns.message = ns.positional
    else:
        if len(ns.positional) != 4:
            raise SystemExit(
                "Usage:\n"
                "  peer_send.py --peer <peer-name> [--session <id>] [--ttl <n>] <my-name> <message>\n"
                "  peer_send.py <url> <secret-file> <my-name> <message>"
            )
        ns.url = ns.positional[0]
        ns.secret_path = Path(ns.positional[1])
        ns.peer_label = ns.url
        ns.sender = ns.positional[2]
        ns.message = ns.positional[3]

    ns.session_id = ns.session.strip() if ns.session else f"ses-{uuid.uuid4().hex[:12]}"
    ns.state_file = Path(ns.state_path)
    ns.continuation_num = validate_continuation(
        ns.state_file, ns.parent_session, ns.continuation
    )
    return ns


def send_signed(
    url: str,
    secret_path: Path,
    sender: str,
    message: str,
    session_id: str,
    ttl: int,
    parent_session: str | None = None,
    continuation: int = 0,
) -> int:
    """Sign and POST an OpenBot webhook event; return the HTTP status code."""
    if not url.startswith(("https://", "http://")):
        raise SystemExit("Webhook URL must start with https:// or http://")
    if not secret_path.is_file():
        raise SystemExit(f"Secret file not found: {secret_path}")

    secret = secret_path.read_text(encoding="utf-8").strip()
    if not secret:
        raise SystemExit(f"Secret file is empty: {secret_path}")

    data_obj: dict[str, object] = {
        "from": sender,
        "message": message,
        "sessionId": session_id,
        "ttl": ttl,
    }
    if parent_session:
        data_obj["parentSessionId"] = parent_session
    if continuation > 0:
        data_obj["continuation"] = continuation

    body = json.dumps(
        {
            "type": f"{sender}.message",
            "occurredAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "data": data_obj,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    ts = str(int(time.time()))
    did = uuid.uuid4().hex
    sig = hmac.new(
        secret.encode("utf-8"),
        f"{ts}.{did}.".encode("utf-8") + body,
        hashlib.sha256,
    ).hexdigest()

    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-openbot-timestamp": ts,
            "x-openbot-delivery-id": did,
            "x-openbot-signature": f"sha256={sig}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:300]
        print(err.code, detail)
        return 0


def main() -> None:
    ns = parse_args(sys.argv[1:])
    status = send_signed(
        url=ns.url,
        secret_path=ns.secret_path,
        sender=ns.sender,
        message=ns.message,
        session_id=ns.session_id,
        ttl=ns.ttl,
        parent_session=ns.parent_session,
        continuation=ns.continuation_num,
    )
    if not status:
        sys.exit(1)
    save_session(
        state_path=ns.state_file,
        session_id=ns.session_id,
        peer_label=ns.peer_label,
        sender=ns.sender,
        ttl=ns.ttl,
        parent_session=ns.parent_session,
        continuation=ns.continuation_num,
    )
    print(f"{status} session={ns.session_id} ttl={ns.ttl}")


if __name__ == "__main__":
    main()
