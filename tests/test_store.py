"""Tests for pyrocache.store."""

from pyrocache.store import Store


class TestStore:
    def setup_method(self):
        self.store = Store()

    def test_set_then_get(self):
        self.store.set("foo", "bar")
        assert self.store.get("foo") == "bar"

    def test_get_missing_key_returns_none(self):
        assert self.store.get("nonexistent") is None

    def test_delete_existing_key(self):
        self.store.set("foo", "bar")
        assert self.store.delete("foo") is True
        assert self.store.get("foo") is None

    def test_delete_missing_key_returns_false(self):
        assert self.store.delete("nonexistent") is False

    def test_exists_true(self):
        self.store.set("foo", "bar")
        assert self.store.exists("foo") is True

    def test_exists_false(self):
        assert self.store.exists("nonexistent") is False

    def test_flush_wipes_all(self):
        self.store.set("a", "1")
        self.store.set("b", "2")
        self.store.flush()
        assert self.store.size() == 0
        assert self.store.get("a") is None

    def test_keys_returns_all(self):
        self.store.set("a", "1")
        self.store.set("b", "2")
        assert sorted(self.store.keys()) == ["a", "b"]

    def test_size(self):
        assert self.store.size() == 0
        self.store.set("a", "1")
        assert self.store.size() == 1

    def test_values_stored_as_strings(self):
        self.store.set("num", "42")
        assert self.store.get("num") == "42"
        assert isinstance(self.store.get("num"), str)

    def test_overwrite_value(self):
        self.store.set("key", "old")
        self.store.set("key", "new")
        assert self.store.get("key") == "new"
        assert self.store.size() == 1
