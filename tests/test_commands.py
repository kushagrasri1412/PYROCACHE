"""Tests for pyrocache.commands."""

from pyrocache.commands import dispatch
from pyrocache.store import Store


class TestCommands:
    def setup_method(self):
        self.store = Store()

    def test_ping_no_args(self):
        result = dispatch(self.store, ["PING"])
        assert result == b"+PONG\r\n"

    def test_ping_with_arg(self):
        result = dispatch(self.store, ["PING", "hello"])
        assert result == b"$5\r\nhello\r\n"

    def test_set_and_get(self):
        dispatch(self.store, ["SET", "foo", "bar"])
        result = dispatch(self.store, ["GET", "foo"])
        assert result == b"$3\r\nbar\r\n"

    def test_get_missing_key(self):
        result = dispatch(self.store, ["GET", "nonexistent"])
        assert result == b"$-1\r\n"

    def test_del_existing_key(self):
        dispatch(self.store, ["SET", "foo", "bar"])
        result = dispatch(self.store, ["DEL", "foo"])
        assert result == b":1\r\n"

    def test_del_missing_key(self):
        result = dispatch(self.store, ["DEL", "nonexistent"])
        assert result == b":0\r\n"

    def test_del_multiple_keys(self):
        dispatch(self.store, ["SET", "a", "1"])
        dispatch(self.store, ["SET", "b", "2"])
        result = dispatch(self.store, ["DEL", "a", "b"])
        assert result == b":2\r\n"

    def test_exists(self):
        dispatch(self.store, ["SET", "foo", "bar"])
        assert dispatch(self.store, ["EXISTS", "foo"]) == b":1\r\n"
        assert dispatch(self.store, ["EXISTS", "nope"]) == b":0\r\n"

    def test_unknown_command(self):
        result = dispatch(self.store, ["FOOBAR"])
        assert result.startswith(b"-ERR")
        assert b"unknown command" in result

    def test_command_handler(self):
        result = dispatch(self.store, ["COMMAND"])
        assert result == b"+OK\r\n"

    def test_echo(self):
        result = dispatch(self.store, ["ECHO", "hello"])
        assert result == b"$5\r\nhello\r\n"

    def test_keys_all(self):
        dispatch(self.store, ["SET", "a", "1"])
        dispatch(self.store, ["SET", "b", "2"])
        result = dispatch(self.store, ["KEYS"])
        # Should contain both keys in array format
        assert b"*2\r\n" in result or result.startswith(b"*2\r\n")

    def test_flushall(self):
        dispatch(self.store, ["SET", "a", "1"])
        dispatch(self.store, ["FLUSHALL"])
        assert self.store.size() == 0

    def test_case_insensitive(self):
        dispatch(self.store, ["set", "foo", "bar"])
        result = dispatch(self.store, ["get", "foo"])
        assert result == b"$3\r\nbar\r\n"

    def test_empty_command(self):
        result = dispatch(self.store, [])
        assert result.startswith(b"-ERR")

    def test_getset(self):
        dispatch(self.store, ["SET", "foo", "old"])
        result = dispatch(self.store, ["GETSET", "foo", "new"])
        assert result == b"$3\r\nold\r\n"
        assert dispatch(self.store, ["GET", "foo"]) == b"$3\r\nnew\r\n"

    def test_getset_missing(self):
        result = dispatch(self.store, ["GETSET", "foo", "value"])
        assert result == b"$-1\r\n"
