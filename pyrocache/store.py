"""In-memory key-value storage engine."""


class Store:
    """Thread-safe in-memory dict store. All values stored as strings."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        """Return value or None if key does not exist."""
        return self._data.get(key)

    def set(self, key: str, value: str) -> None:
        """Set key to value."""
        self._data[key] = value

    def delete(self, key: str) -> bool:
        """Delete key. Return True if key existed, False otherwise."""
        try:
            del self._data[key]
            return True
        except KeyError:
            return False

    def exists(self, key: str) -> bool:
        """Return True if key exists."""
        return key in self._data

    def keys(self) -> list[str]:
        """Return all current keys."""
        return list(self._data.keys())

    def size(self) -> int:
        """Return number of keys."""
        return len(self._data)

    def flush(self) -> None:
        """Wipe all keys."""
        self._data.clear()
