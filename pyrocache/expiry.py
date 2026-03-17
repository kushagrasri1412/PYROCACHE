"""Min-heap TTL scheduler with lazy + active expiry."""

from __future__ import annotations

import heapq
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .store import Store


class ExpiryManager:
    """Manages key expiration using a min-heap and monotonic time."""

    def __init__(self, store: "Store") -> None:
        self.store = store
        self._heap: list[tuple[float, str]] = []
        self._deadlines: dict[str, float] = {}  # key → deadline (monotonic)

    def set_expiry(self, key: str, ttl_ms: int) -> None:
        """Set expiry for a key in milliseconds from now."""
        deadline = time.monotonic() + ttl_ms / 1000.0
        self._deadlines[key] = deadline
        heapq.heappush(self._heap, (deadline, key))

    def is_expired(self, key: str) -> bool:
        """Check if key has passed its deadline."""
        if key not in self._deadlines:
            return False
        return time.monotonic() > self._deadlines[key]

    def check_and_delete(self, key: str) -> bool:
        """If key is expired, delete from store and return True."""
        if self.is_expired(key):
            self.store.delete(key)
            del self._deadlines[key]
            return True
        return False

    def active_sweep(self) -> int:
        """Pop all expired entries from heap, delete from store. Return count."""
        now = time.monotonic()
        count = 0
        while self._heap and self._heap[0][0] <= now:
            deadline, key = heapq.heappop(self._heap)
            # Check if this is a stale entry (key was re-expired or removed)
            if key not in self._deadlines:
                continue
            if self._deadlines[key] != deadline:
                continue  # Stale heap entry — newer deadline exists
            if self.store.exists(key):
                self.store.delete(key)
                count += 1
            del self._deadlines[key]
        return count

    def get_ttl_ms(self, key: str) -> int:
        """Return ms until expiry, -1 if no TTL, -2 if expired/missing."""
        if key not in self._deadlines:
            return -1
        remaining = self._deadlines[key] - time.monotonic()
        if remaining <= 0:
            return -2
        return int(remaining * 1000)

    def remove(self, key: str) -> None:
        """Cancel TTL for a key (called on DEL/PERSIST)."""
        self._deadlines.pop(key, None)
        # Heap entry becomes stale; will be skipped in active_sweep
