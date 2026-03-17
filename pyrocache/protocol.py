"""RESP (REdis Serialization Protocol) parser and serializer."""


class RESPParser:
    """Stateful per-client RESP parser with internal buffer."""

    def __init__(self) -> None:
        self.buffer: bytes = b""

    def feed(self, data: bytes) -> None:
        """Append data to internal buffer."""
        self.buffer += data

    def get_command(self) -> list[str] | None:
        """Parse one complete RESP command from buffer.

        Returns list of strings if a complete command is available,
        None if buffer has no complete command yet.
        Only consumes bytes for successfully parsed commands.
        """
        if not self.buffer:
            return None

        try:
            result, consumed = self._parse_message(self.buffer)
            if result is None:
                return None
            self.buffer = self.buffer[consumed:]
            return result
        except (UnicodeDecodeError, ValueError):
            return None

    def _parse_message(self, data: bytes) -> tuple[list[str] | None, int]:
        """Parse a RESP message, returning (result, bytes_consumed) or (None, 0)."""
        if not data:
            return None, 0

        # Handle inline commands (non-RESP, plain text commands)
        if data[0:1] != b"*":
            end = data.find(b"\r\n")
            if end == -1:
                return None, 0
            line = data[:end].decode("utf-8").strip()
            if not line:
                return None, end + 2
            parts = line.split()
            return parts, end + 2

        # RESP Array
        end = data.find(b"\r\n")
        if end == -1:
            return None, 0

        count = int(data[1:end].decode("utf-8"))
        if count == 0:
            return [], end + 2
        if count < 0:
            return None, end + 2

        pos = end + 2
        elements: list[str] = []

        for _ in range(count):
            if pos >= len(data):
                return None, 0

            if data[pos:pos + 1] != b"$":
                return None, 0

            end = data.find(b"\r\n", pos)
            if end == -1:
                return None, 0

            length = int(data[pos + 1:end].decode("utf-8"))
            if length < 0:
                elements.append("")
                pos = end + 2
                continue

            start = end + 2
            if start + length + 2 > len(data):
                return None, 0  # Not enough data yet

            element = data[start:start + length].decode("utf-8")
            elements.append(element)
            pos = start + length + 2

        return elements, pos


class RESPSerializer:
    """RESP response serializer. All methods are static."""

    @staticmethod
    def simple_string(s: str) -> bytes:
        """Encode as RESP simple string: +<text>\\r\\n"""
        return f"+{s}\r\n".encode("utf-8")

    @staticmethod
    def error(msg: str) -> bytes:
        """Encode as RESP error: -ERR <message>\\r\\n"""
        if msg.startswith(("ERR ", "NOAUTH ", "WRONGPASS ")):
            return f"-{msg}\r\n".encode("utf-8")
        return f"-ERR {msg}\r\n".encode("utf-8")

    @staticmethod
    def bulk_string(s: str | None) -> bytes:
        """Encode as RESP bulk string. None produces null bulk string $-1\\r\\n."""
        if s is None:
            return b"$-1\r\n"
        encoded = s.encode("utf-8")
        return f"${len(encoded)}\r\n".encode("utf-8") + encoded + b"\r\n"

    @staticmethod
    def integer(n: int) -> bytes:
        """Encode as RESP integer: :<n>\\r\\n"""
        return f":{n}\r\n".encode("utf-8")

    @staticmethod
    def array(items: list) -> bytes:
        """Encode as RESP array."""
        if items is None:
            return b"*-1\r\n"
        result = f"*{len(items)}\r\n".encode("utf-8")
        for item in items:
            if isinstance(item, bytes):
                result += item
            elif isinstance(item, str):
                result += RESPSerializer.bulk_string(item)
            elif isinstance(item, int):
                result += RESPSerializer.integer(item)
            elif item is None:
                result += b"$-1\r\n"
            else:
                result += RESPSerializer.bulk_string(str(item))
        return result
