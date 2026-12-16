"""Minimal stdlib RFC 6455 WebSocket client for ComfyUI /ws event streams."""

from __future__ import annotations

import base64
import os
import socket
import ssl
import struct
import urllib.parse
from typing import Any


class WebSocketError(RuntimeError):
    """Raised on WebSocket handshake, framing, or connection failures."""


class SimpleWebSocket:
    """Blocking RFC 6455 client supporting ws://, wss://, and custom auth headers."""

    def __init__(self, sock: socket.socket, extra_buf: bytes = b"") -> None:
        self._sock = sock
        self._buf = bytearray(extra_buf)

    @classmethod
    def connect(
        cls,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        timeout: float = 15.0,
    ) -> "SimpleWebSocket":
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ("ws", "wss"):
            raise WebSocketError(f"Unsupported WebSocket scheme: {parsed.scheme!r}")

        host = parsed.hostname
        if not host:
            raise WebSocketError(f"Missing host in WebSocket URL: {url}")
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        raw_sock = socket.create_connection((host, port), timeout=timeout)
        try:
            sock: socket.socket
            if parsed.scheme == "wss":
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(raw_sock, server_hostname=host)
            else:
                sock = raw_sock
            sock.settimeout(timeout)

            ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
            host_header = host if (port in (80, 443) and parsed.port is None) else f"{host}:{port}"
            req_headers = {
                "Host": host_header,
                "Upgrade": "websocket",
                "Connection": "Upgrade",
                "Sec-WebSocket-Key": ws_key,
                "Sec-WebSocket-Version": "13",
            }
            for k, v in (headers or {}).items():
                if k.lower() not in ("host", "upgrade", "connection", "sec-websocket-key", "sec-websocket-version"):
                    req_headers[k] = v

            lines = [f"GET {path} HTTP/1.1"]
            lines.extend(f"{k}: {v}" for k, v in req_headers.items())
            payload = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
            sock.sendall(payload)

            raw = bytearray()
            while b"\r\n\r\n" not in raw:
                chunk = sock.recv(4096)
                if not chunk:
                    raise WebSocketError("Connection closed during WebSocket handshake.")
                raw.extend(chunk)
                if len(raw) > 65536:
                    raise WebSocketError("WebSocket handshake response header too large.")

            sep_idx = raw.index(b"\r\n\r\n")
            header_block = bytes(raw[:sep_idx]).decode("latin-1")
            extra_buf = bytes(raw[sep_idx + 4 :])
            header_lines = header_block.split("\r\n")
            status_parts = header_lines[0].split(" ", 2)
            if len(status_parts) < 2 or status_parts[1] != "101":
                raise WebSocketError(f"WebSocket handshake failed: {header_lines[0]}")

            return cls(sock, extra_buf=extra_buf)
        except Exception:
            raw_sock.close()
            raise

    def _read_bytes(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(max(4096, n - len(self._buf)))
            if not chunk:
                raise WebSocketError("WebSocket connection closed.")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, opcode: int, payload: bytes = b"") -> None:
        mask = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def settimeout(self, timeout: float | None) -> None:
        self._sock.settimeout(timeout)

    def recv_message(self) -> tuple[str, bytes | str] | None:
        """Read the next complete text or binary message. Returns None on clean close."""
        fragments: list[bytes] = []
        msg_opcode: int | None = None

        while True:
            b1, b2 = self._read_bytes(2)
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F

            if length == 126:
                (length,) = struct.unpack("!H", self._read_bytes(2))
            elif length == 127:
                (length,) = struct.unpack("!Q", self._read_bytes(8))

            mask_key = self._read_bytes(4) if masked else b""
            payload = self._read_bytes(length) if length else b""
            if masked:
                payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))

            if opcode == 0x8:
                try:
                    self._send_frame(0x8, b"")
                except OSError:
                    pass
                return None
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue

            if opcode != 0x0:
                msg_opcode = opcode
            fragments.append(payload)

            if fin:
                data = b"".join(fragments)
                if msg_opcode == 0x1:
                    return ("text", data.decode("utf-8", errors="replace"))
                return ("binary", data)

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass

    def __enter__(self) -> "SimpleWebSocket":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()
