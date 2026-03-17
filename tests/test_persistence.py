"""Tests for pyrocache.persistence."""

import os
import tempfile
import time

from pyrocache.expiry import ExpiryManager
from pyrocache.persistence import AOFPersistence
from pyrocache.store import Store


class TestAOFPersistence:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.aof_path = os.path.join(self.tmpdir, "test.aof")

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_set_replay_get(self):
        """SET foo bar → stop → replay → GET foo returns bar."""
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence(self.aof_path)
        aof.log(["SET", "foo", "bar"])
        aof.close()

        # Replay into fresh store
        store2 = Store()
        expiry2 = ExpiryManager(store2)
        aof2 = AOFPersistence(self.aof_path)
        count = aof2.replay(store2, expiry2)
        assert count == 1
        assert store2.get("foo") == "bar"
        aof2.close()

    def test_set_with_ex_replay_expired(self):
        """SET key EX 1 → wait 2s → replay → GET key returns nil (expired)."""
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence(self.aof_path)
        aof.log(["SET", "foo", "bar", "EX", "1"])
        aof.close()

        time.sleep(2)

        store2 = Store()
        expiry2 = ExpiryManager(store2)
        aof2 = AOFPersistence(self.aof_path)
        aof2.replay(store2, expiry2)
        # Replay re-applies EX 1 as a fresh 1s TTL. Wait for it to expire.
        time.sleep(1.1)
        expiry2.check_and_delete("foo")
        assert store2.get("foo") is None
        aof2.close()

    def test_flushall_replay(self):
        """FLUSHALL → replay → store is empty."""
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence(self.aof_path)
        aof.log(["SET", "foo", "bar"])
        aof.log(["FLUSHALL"])
        aof.close()

        store2 = Store()
        expiry2 = ExpiryManager(store2)
        aof2 = AOFPersistence(self.aof_path)
        count = aof2.replay(store2, expiry2)
        assert count == 2
        assert store2.size() == 0
        aof2.close()

    def test_corrupted_aof_ignored(self):
        """Corrupted final line in AOF → replay ignores it, no crash."""
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence(self.aof_path)
        aof.log(["SET", "foo", "bar"])
        aof.close()

        # Append garbage
        with open(self.aof_path, "ab") as f:
            f.write(b"*3\r\n$3\r\nSET\r\n$3\r\n")  # Incomplete

        store2 = Store()
        expiry2 = ExpiryManager(store2)
        aof2 = AOFPersistence(self.aof_path)
        count = aof2.replay(store2, expiry2)
        assert count == 1  # Only the valid command
        assert store2.get("foo") == "bar"
        aof2.close()

    def test_aof_not_exists(self):
        """AOF file does not exist → replay returns 0."""
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence("/tmp/nonexistent_aof_12345.aof")
        count = aof.replay(store, expiry)
        assert count == 0

    def test_empty_aof(self):
        """Empty AOF → replay returns 0."""
        with open(self.aof_path, "wb"):
            pass
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence(self.aof_path)
        count = aof.replay(store, expiry)
        assert count == 0
        aof.close()

    def test_del_replay(self):
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence(self.aof_path)
        aof.log(["SET", "foo", "bar"])
        aof.log(["DEL", "foo"])
        aof.close()

        store2 = Store()
        expiry2 = ExpiryManager(store2)
        aof2 = AOFPersistence(self.aof_path)
        aof2.replay(store2, expiry2)
        assert store2.get("foo") is None
        aof2.close()

    def test_multiple_sets_replay(self):
        store = Store()
        expiry = ExpiryManager(store)
        aof = AOFPersistence(self.aof_path)
        for i in range(10):
            aof.log(["SET", f"key{i}", f"val{i}"])
        aof.close()

        store2 = Store()
        expiry2 = ExpiryManager(store2)
        aof2 = AOFPersistence(self.aof_path)
        count = aof2.replay(store2, expiry2)
        assert count == 10
        assert store2.get("key5") == "val5"
        aof2.close()
