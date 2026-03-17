"""Tests for pyrocache.protocol."""

from pyrocache.protocol import RESPParser, RESPSerializer


class TestRESPParser:
    def setup_method(self):
        self.parser = RESPParser()

    def test_parse_ping(self):
        self.parser.feed(b"*1\r\n$4\r\nPING\r\n")
        assert self.parser.get_command() == ["PING"]

    def test_parse_set_foo_bar(self):
        self.parser.feed(b"*3\r\n$3\r\nSET\r\n$3\r\nfoo\r\n$3\r\nbar\r\n")
        assert self.parser.get_command() == ["SET", "foo", "bar"]

    def test_parse_get_foo(self):
        self.parser.feed(b"*2\r\n$3\r\nGET\r\n$3\r\nfoo\r\n")
        assert self.parser.get_command() == ["GET", "foo"]

    def test_incomplete_command_returns_none(self):
        self.parser.feed(b"*3\r\n$3\r\nSET\r\n")
        assert self.parser.get_command() is None

    def test_two_commands_in_one_buffer(self):
        data = b"*1\r\n$4\r\nPING\r\n*1\r\n$4\r\nPING\r\n"
        self.parser.feed(data)
        assert self.parser.get_command() == ["PING"]
        assert self.parser.get_command() == ["PING"]
        assert self.parser.get_command() is None

    def test_partial_data_two_feeds(self):
        self.parser.feed(b"*1\r\n$4\r\n")
        assert self.parser.get_command() is None
        self.parser.feed(b"PING\r\n")
        assert self.parser.get_command() == ["PING"]

    def test_empty_buffer(self):
        assert self.parser.get_command() is None

    def test_zero_element_array(self):
        self.parser.feed(b"*0\r\n")
        assert self.parser.get_command() == []

    def test_inline_command(self):
        self.parser.feed(b"PING\r\n")
        assert self.parser.get_command() == ["PING"]


class TestRESPSerializer:
    def test_simple_string(self):
        assert RESPSerializer.simple_string("OK") == b"+OK\r\n"
        assert RESPSerializer.simple_string("PONG") == b"+PONG\r\n"

    def test_bulk_string(self):
        assert RESPSerializer.bulk_string("bar") == b"$3\r\nbar\r\n"

    def test_null_bulk_string(self):
        assert RESPSerializer.bulk_string(None) == b"$-1\r\n"

    def test_integer(self):
        assert RESPSerializer.integer(1) == b":1\r\n"
        assert RESPSerializer.integer(0) == b":0\r\n"

    def test_error(self):
        assert RESPSerializer.error("unknown command 'foo'") == b"-ERR unknown command 'foo'\r\n"

    def test_array(self):
        result = RESPSerializer.array([
            RESPSerializer.bulk_string("subscribe"),
            RESPSerializer.bulk_string("ch1"),
            RESPSerializer.integer(1),
        ])
        assert result.startswith(b"*3\r\n")

    def test_empty_array(self):
        assert RESPSerializer.array([]) == b"*0\r\n"

    def test_bulk_string_empty(self):
        assert RESPSerializer.bulk_string("") == b"$0\r\n\r\n"
