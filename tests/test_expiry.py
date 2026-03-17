"""Tests for pyrocache.expiry."""

import time

from pyrocache.commands import dispatch
from pyrocache.expiry import ExpiryManager
from pyrocache.store import Store


class TestExpiryManager:
    def setup_method(self):
        self.store = Store()
        self.expiry = ExpiryManager(self.store)

    def test_set_with_ex_expires(self):
        self.store.set("foo", "bar")
        self.expiry.set_expiry("foo", 100)  # 100ms
        assert not self.expiry.is_expired("foo")
        time.sleep(0.15)
        assert self.expiry.is_expired("foo")

    def test_set_with_ex_get_returns_nil(self):
        """SET key with EX 1 — after 1.1s, GET returns nil."""
        self.store.set("foo", "bar")
        dispatch(self.store, ["SET", "foo", "bar", "EX", "1"], expiry=self.expiry)
        time.sleep(1.1)
        result = dispatch(self.store, ["GET", "foo"], expiry=self.expiry)
        assert result == b"$-1\r\n"

    def test_ttl_with_expiry(self):
        """TTL on key with expiry returns positive int."""
        self.store.set("foo", "bar")
        self.expiry.set_expiry("foo", 5000)  # 5 seconds
        ms = self.expiry.get_ttl_ms("foo")
        assert ms > 0

    def test_ttl_without_expiry(self):
        """TTL on key without expiry returns -1."""
        self.store.set("foo", "bar")
        ms = self.expiry.get_ttl_ms("foo")
        assert ms == -1

    def test_ttl_missing_key(self):
        """TTL on missing key returns -2 (via command)."""
        result = dispatch(self.store, ["TTL", "nonexistent"], expiry=self.expiry)
        assert result == b":-2\r\n"

    def test_persist_removes_ttl(self):
        """PERSIST removes TTL — key stays after deadline."""
        self.store.set("foo", "bar")
        self.expiry.set_expiry("foo", 200)  # 200ms
        self.expiry.remove("foo")
        time.sleep(0.3)
        assert not self.expiry.is_expired("foo")
        assert self.store.get("foo") == "bar"

    def test_active_sweep_deletes_expired(self):
        """active_sweep() deletes only expired keys."""
        self.store.set("expired", "val")
        self.store.set("alive", "val")
        self.expiry.set_expiry("expired", 50)  # 50ms
        self.expiry.set_expiry("alive", 10000)  # 10s
        time.sleep(0.1)
        count = self.expiry.active_sweep()
        assert count == 1
        assert not self.store.exists("expired")
        assert self.store.exists("alive")

    def test_check_and_delete(self):
        self.store.set("foo", "bar")
        self.expiry.set_expiry("foo", 50)
        time.sleep(0.1)
        assert self.expiry.check_and_delete("foo") is True
        assert self.store.get("foo") is None

    def test_check_and_delete_not_expired(self):
        self.store.set("foo", "bar")
        self.expiry.set_expiry("foo", 10000)
        assert self.expiry.check_and_delete("foo") is False

    def test_is_expired_no_ttl(self):
        self.store.set("foo", "bar")
        assert self.expiry.is_expired("foo") is False

    def test_sweep_stale_entries(self):
        """Heap may contain stale entries — sweep handles gracefully."""
        self.store.set("foo", "bar")
        self.expiry.set_expiry("foo", 50)
        self.store.delete("foo")  # Delete key but heap entry remains
        time.sleep(0.1)
        count = self.expiry.active_sweep()
        assert count == 0  # Key already deleted

    def test_expire_command(self):
        dispatch(self.store, ["SET", "foo", "bar"])
        result = dispatch(self.store, ["EXPIRE", "foo", "10"], expiry=self.expiry)
        assert result == b":1\r\n"
        ms = self.expiry.get_ttl_ms("foo")
        assert ms > 0

    def test_expire_missing_key(self):
        result = dispatch(self.store, ["EXPIRE", "nonexistent", "10"], expiry=self.expiry)
        assert result == b":0\r\n"
