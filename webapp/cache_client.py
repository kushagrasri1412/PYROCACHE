"""PyroCache client — communicates with PyroCache server over TCP using RESP protocol."""

from __future__ import annotations

import json
import socket
import time
from typing import Any


class PyroCacheClient:
    """Lightweight client for PyroCache server using raw RESP protocol."""

    def __init__(self, host: str = "127.0.0.1", port: int = 6380) -> None:
        self.host = host
        self.port = port
        self._sock: socket.socket | None = None

    def connect(self) -> None:
        """Establish TCP connection to PyroCache server."""
        self._sock = socket.create_connection((self.host, self.port), timeout=5)
        # Consume any initial response
        try:
            self._sock.settimeout(0.1)
            self._sock.recv(4096)
        except socket.timeout:
            pass
        self._sock.settimeout(5)

    def close(self) -> None:
        """Close the connection."""
        if self._sock:
            try:
                self._send_command("QUIT")
            except Exception:
                pass
            self._sock.close()
            self._sock = None

    def _ensure_connected(self) -> None:
        """Reconnect if not connected."""
        if self._sock is None:
            self.connect()

    def _send_command(self, *args: str) -> bytes:
        """Send RESP-encoded command and return raw response."""
        self._ensure_connected()
        cmd = f"*{len(args)}\r\n"
        for arg in args:
            s = str(arg)
            cmd += f"${len(s)}\r\n{s}\r\n"
        try:
            self._sock.sendall(cmd.encode())
            return self._sock.recv(65536)
        except (BrokenPipeError, ConnectionResetError, OSError):
            # Reconnect and retry once
            self.connect()
            self._sock.sendall(cmd.encode())
            return self._sock.recv(65536)

    def _parse_response(self, data: bytes) -> str | None:
        """Parse a RESP response into a Python string or None."""
        if not data:
            return None
        prefix = data[0:1]
        if prefix == b"+":
            return data[1:].decode().strip()
        elif prefix == b"$":
            if data.startswith(b"$-1"):
                return None
            # Find the \r\n after length
            idx = data.find(b"\r\n")
            length = int(data[1:idx])
            start = idx + 2
            return data[start:start + length].decode()
        elif prefix == b":":
            return data[1:].decode().strip()
        elif prefix == b"-":
            return None
        return data.decode().strip()

    # --- High-level commands ---

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        """SET key value [EX seconds]."""
        if ex:
            resp = self._send_command("SET", key, value, "EX", str(ex))
        else:
            resp = self._send_command("SET", key, value)
        return resp.startswith(b"+OK")

    def get(self, key: str) -> str | None:
        """GET key — returns value or None."""
        resp = self._send_command("GET", key)
        return self._parse_response(resp)

    def delete(self, key: str) -> bool:
        """DEL key."""
        resp = self._send_command("DEL", key)
        return b":1" in resp

    def exists(self, key: str) -> bool:
        """EXISTS key."""
        resp = self._send_command("EXISTS", key)
        return b":1" in resp

    def ttl(self, key: str) -> int:
        """TTL key — returns seconds remaining."""
        resp = self._send_command("TTL", key)
        parsed = self._parse_response(resp)
        return int(parsed) if parsed else -1

    def incr_rate(self, key: str, window_secs: int = 60) -> int:
        """Increment a rate counter. Returns current count.

        Uses GET + SET pattern since PyroCache doesn't have INCR.
        """
        current = self.get(key)
        if current is None:
            self.set(key, "1", ex=window_secs)
            return 1
        new_count = int(current) + 1
        # Preserve remaining TTL by getting it first
        remaining = self.ttl(key)
        if remaining > 0:
            self.set(key, str(new_count), ex=remaining)
        else:
            self.set(key, str(new_count), ex=window_secs)
        return new_count

    def set_json(self, key: str, data: Any, ex: int | None = None) -> bool:
        """Store JSON-serializable data."""
        return self.set(key, json.dumps(data), ex=ex)

    def get_json(self, key: str) -> Any | None:
        """Retrieve JSON data."""
        raw = self.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    def info(self) -> dict:
        """Get server stats via INFO command."""
        resp = self._send_command("INFO")
        parsed = self._parse_response(resp)
        if not parsed:
            return {}
        result = {}
        for line in parsed.strip().split("\r\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                result[k] = v
        return result
