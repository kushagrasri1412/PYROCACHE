"""LRU eviction using OrderedDict for O(1) move-to-end on access."""

from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .store import Store


class LRUCache:
    """LRU eviction wrapper around Store using OrderedDict."""

    def __init__(self, store: "Store", max_keys: int = 1000) -> None:
        self.store = store
        self.max_keys = max_keys
        self._order: OrderedDict[str, None] = OrderedDict()

    def get(self, key: str) -> str | None:
        """Get value and move key to most-recently-used end."""
        value = self.store.get(key)
        if value is not None and key in self._order:
            self._order.move_to_end(key)
        return value

    def set(self, key: str, value: str) -> str | None:
        """Set key. If at capacity, evict LRU key first. Return evicted key or None."""
        evicted = None

        # If key already exists, just update
        if key in self._order:
            self.store.set(key, value)
            self._order.move_to_end(key)
            return None

        # Evict if at capacity (max_keys=0 means unlimited)
        if self.max_keys > 0 and len(self._order) >= self.max_keys:
            evicted = self.evict_lru()

        self.store.set(key, value)
        self._order[key] = None
        return evicted

    def delete(self, key: str) -> bool:
        """Remove from OrderedDict and store."""
        self._order.pop(key, None)
        return self.store.delete(key)

    def evict_lru(self) -> str | None:
        """Pop the oldest (least recently used) item. Return evicted key or None."""
        if not self._order:
            return None
        key, _ = self._order.popitem(last=False)
        self.store.delete(key)
        return key

    def touch(self, key: str) -> None:
        """Move key to most-recently-used end without fetching value."""
        if key in self._order:
            self._order.move_to_end(key)

    def remove_from_order(self, key: str) -> None:
        """Remove key from access order tracking only."""
        self._order.pop(key, None)
