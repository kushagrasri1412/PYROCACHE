"""JSON data type support for PyroCache."""

from __future__ import annotations

import re
from typing import Any


class JSONStore:
    """Stores JSON documents as Python dicts, accessible via JSONPath-like syntax."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    def set(self, key: str, path: str, value: Any) -> bool:
        """Set value at JSONPath.

        Path "$" means root (replaces entire document).
        Path "$.field" sets a top-level field.
        Path "$.a.b" sets a nested field.
        """
        if path == "$":
            self._data[key] = value
            return True

        if key not in self._data:
            self._data[key] = {}

        doc = self._data[key]
        if not isinstance(doc, dict):
            return False

        self._set_path(doc, path, value)
        return True

    def get(self, key: str, path: str = "$") -> Any | None:
        """Get value at JSONPath. "$" returns whole document."""
        if key not in self._data:
            return None

        if path == "$":
            return self._data[key]

        return self._resolve_path(self._data[key], path)

    def delete(self, key: str, path: str = "$") -> bool:
        """Delete at path. "$" deletes entire key."""
        if key not in self._data:
            return False

        if path == "$":
            del self._data[key]
            return True

        doc = self._data[key]
        parts = self._parse_path(path)
        if not parts:
            return False

        # Navigate to the parent of the target
        current = doc
        for part in parts[:-1]:
            current = self._access(current, part)
            if current is None:
                return False

        last = parts[-1]
        if isinstance(last, int):
            if isinstance(current, list) and 0 <= last < len(current):
                current.pop(last)
                return True
            return False
        elif isinstance(current, dict) and last in current:
            del current[last]
            return True

        return False

    def _parse_path(self, path: str) -> list[str | int]:
        """Parse a JSONPath string into a list of keys/indices.

        "$"           -> []
        "$.name"      -> ["name"]
        "$.a.b"       -> ["a", "b"]
        "$[0]"        -> [0]
        "$.items[2]"  -> ["items", 2]
        """
        if path == "$":
            return []

        if not path.startswith("$.") and not path.startswith("$["):
            return []

        rest = path[1:]  # strip leading "$"
        parts: list[str | int] = []

        while rest:
            if rest.startswith("."):
                rest = rest[1:]
                # Read field name up to next '.' or '['
                match = re.match(r"([^.\[]+)", rest)
                if match:
                    parts.append(match.group(1))
                    rest = rest[len(match.group(1)):]
                else:
                    break
            elif rest.startswith("["):
                match = re.match(r"\[(\d+)\]", rest)
                if match:
                    parts.append(int(match.group(1)))
                    rest = rest[len(match.group(0)):]
                else:
                    break
            else:
                break

        return parts

    def _access(self, obj: Any, key: str | int) -> Any:
        """Access a single level of nesting."""
        if isinstance(key, int):
            if isinstance(obj, list) and 0 <= key < len(obj):
                return obj[key]
            return None
        if isinstance(obj, dict) and key in obj:
            return obj[key]
        return None

    def _resolve_path(self, doc: Any, path: str) -> Any:
        """Navigate path and return value."""
        parts = self._parse_path(path)
        current = doc
        for part in parts:
            current = self._access(current, part)
            if current is None:
                return None
        return current

    def _set_path(self, doc: dict, path: str, value: Any) -> None:
        """Set value at nested path."""
        parts = self._parse_path(path)
        if not parts:
            return

        current: Any = doc
        for part in parts[:-1]:
            if isinstance(part, int):
                if isinstance(current, list) and 0 <= part < len(current):
                    current = current[part]
                else:
                    return
            else:
                if isinstance(current, dict):
                    if part not in current:
                        current[part] = {}
                    current = current[part]
                else:
                    return

        last = parts[-1]
        if isinstance(last, int):
            if isinstance(current, list) and 0 <= last < len(current):
                current[last] = value
        elif isinstance(current, dict):
            current[last] = value
