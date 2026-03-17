"""Tests for pyrocache.eviction."""

from pyrocache.eviction import LRUCache
from pyrocache.store import Store


class TestLRUCache:
    def setup_method(self):
        self.store = Store()
        self.lru = LRUCache(self.store, max_keys=5)

    def test_evicts_oldest_at_capacity(self):
        """Insert MAX_KEYS+1 items — oldest is evicted."""
        for i in range(6):
            self.lru.set(f"key{i}", f"val{i}")
        # key0 should be evicted
        assert self.store.get("key0") is None
        assert self.store.get("key5") == "val5"

    def test_access_prevents_eviction(self):
        """Access key A, insert until capacity — A is not evicted."""
        for i in range(5):
            self.lru.set(f"key{i}", f"val{i}")
        # Access key0 to make it recently used
        self.lru.get("key0")
        # Insert one more — key1 (oldest) should be evicted, not key0
        self.lru.set("key5", "val5")
        assert self.store.get("key0") == "val0"
        assert self.store.get("key1") is None

    def test_evict_lru_empty(self):
        """evict_lru() on empty store returns None."""
        assert self.lru.evict_lru() is None

    def test_delete(self):
        self.lru.set("foo", "bar")
        assert self.lru.delete("foo") is True
        assert self.store.get("foo") is None

    def test_delete_nonexistent(self):
        assert self.lru.delete("nonexistent") is False

    def test_set_returns_evicted_key(self):
        for i in range(5):
            self.lru.set(f"key{i}", f"val{i}")
        evicted = self.lru.set("key5", "val5")
        assert evicted == "key0"

    def test_set_no_eviction(self):
        evicted = self.lru.set("foo", "bar")
        assert evicted is None

    def test_update_existing_key_no_eviction(self):
        for i in range(5):
            self.lru.set(f"key{i}", f"val{i}")
        # Update existing key — should not evict
        evicted = self.lru.set("key0", "newval")
        assert evicted is None
        assert self.store.get("key0") == "newval"
        assert self.store.size() == 5

    def test_fill_exactly_max_keys(self):
        """Fill to exactly MAX_KEYS — no eviction."""
        for i in range(5):
            evicted = self.lru.set(f"key{i}", f"val{i}")
            assert evicted is None
        assert self.store.size() == 5

    def test_touch(self):
        for i in range(5):
            self.lru.set(f"key{i}", f"val{i}")
        self.lru.touch("key0")
        self.lru.set("key5", "val5")
        assert self.store.get("key0") == "val0"  # touched, not evicted
        assert self.store.get("key1") is None  # evicted instead

    def test_unlimited_when_max_zero(self):
        """MAX_KEYS = 0 means unlimited (no eviction)."""
        lru = LRUCache(self.store, max_keys=0)
        for i in range(100):
            evicted = lru.set(f"key{i}", f"val{i}")
            assert evicted is None
        assert self.store.size() == 100
