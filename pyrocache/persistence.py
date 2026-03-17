"""Append-Only File (AOF) persistence — log + replay on startup."""

from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING

from .protocol import RESPParser, RESPSerializer

if TYPE_CHECKING:
    from .expiry import ExpiryManager
    from .store import Store


class AOFPersistence:
    """Append-only file for crash-safe persistence."""

    def __init__(self, filepath: str = "pyrocache.aof") -> None:
        self.filepath = filepath
        self._file = None
        try:
            self._file = open(filepath, "ab")
        except OSError:
            pass  # Disk issues — continue in-memory only

    def log(self, command: list[str]) -> None:
        """Serialize command as RESP array, append + fsync."""
        if self._file is None:
            return
        try:
            resp = self._serialize_command(command)
            self._file.write(resp)
            self._file.flush()
            os.fsync(self._file.fileno())
        except OSError:
            pass  # Disk full — continue operating in-memory only

    def _serialize_command(self, command: list[str]) -> bytes:
        """Serialize a command list to RESP format."""
        parts = [f"*{len(command)}\r\n".encode()]
        for arg in command:
            encoded = arg.encode("utf-8")
            parts.append(f"${len(encoded)}\r\n".encode() + encoded + b"\r\n")
        return b"".join(parts)

    def replay(self, store: "Store", expiry: "ExpiryManager") -> int:
        """Read AOF, re-execute each command, return count replayed."""
        if not os.path.exists(self.filepath):
            return 0

        count = 0
        parser = RESPParser()

        try:
            with open(self.filepath, "rb") as f:
                while True:
                    chunk = f.read(4096)
                    if not chunk:
                        break
                    parser.feed(chunk)
                    while True:
                        cmd = parser.get_command()
                        if cmd is None:
                            break
                        self._replay_command(store, expiry, cmd)
                        count += 1
        except FileNotFoundError:
            return 0

        return count

    def _replay_command(self, store: "Store", expiry: "ExpiryManager", cmd: list[str]) -> None:
        """Re-execute a single command during replay."""
        if not cmd:
            return

        name = cmd[0].upper()
        args = cmd[1:]

        if name == "SET":
            if len(args) >= 2:
                store.set(args[0], args[1])
                # Handle EX/PX during replay
                i = 2
                while i < len(args):
                    opt = args[i].upper()
                    if opt == "EX" and i + 1 < len(args):
                        ttl_s = int(args[i + 1])
                        # Calculate remaining TTL — for replay, set full TTL
                        # (AOF doesn't store absolute times for EX/PX)
                        expiry.set_expiry(args[0], ttl_s * 1000)
                        i += 2
                    elif opt == "PX" and i + 1 < len(args):
                        ttl_ms = int(args[i + 1])
                        expiry.set_expiry(args[0], ttl_ms)
                        i += 2
                    elif opt == "EXAT" and i + 1 < len(args):
                        timestamp = int(args[i + 1])
                        now = time.time()
                        ttl_ms = int((timestamp - now) * 1000)
                        if ttl_ms <= 0:
                            # Already expired — delete immediately
                            store.delete(args[0])
                            return
                        expiry.set_expiry(args[0], ttl_ms)
                        i += 2
                    else:
                        i += 1

        elif name == "DEL":
            for key in args:
                store.delete(key)
                expiry.remove(key)

        elif name == "EXPIRE":
            if len(args) >= 2 and store.exists(args[0]):
                ttl_s = int(args[1])
                # Check if deadline has already passed
                # For EXPIRE, we don't have the original timestamp, so re-apply
                expiry.set_expiry(args[0], ttl_s * 1000)

        elif name == "PEXPIRE":
            if len(args) >= 2 and store.exists(args[0]):
                ttl_ms = int(args[1])
                expiry.set_expiry(args[0], ttl_ms)

        elif name == "PERSIST":
            if args:
                expiry.remove(args[0])

        elif name == "FLUSHALL":
            store.flush()

        elif name == "GETSET":
            if len(args) >= 2:
                store.set(args[0], args[1])

    def rewrite(self, store: "Store") -> None:
        """Rewrite AOF from current store state (compaction)."""
        tmp_path = self.filepath + ".tmp"
        try:
            with open(tmp_path, "wb") as f:
                for key in store.keys():
                    value = store.get(key)
                    if value is not None:
                        cmd = self._serialize_command(["SET", key, value])
                        f.write(cmd)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.filepath)
            # Reopen file handle
            if self._file:
                self._file.close()
            self._file = open(self.filepath, "ab")
        except OSError:
            pass

    def close(self) -> None:
        """Close the AOF file."""
        if self._file:
            self._file.close()
            self._file = None
