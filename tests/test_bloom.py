"""Tests for pyrocache.bloom and BF.ADD / BF.EXISTS commands."""

from pyrocache.bloom import BloomFilter
from pyrocache.commands import dispatch
from pyrocache.store import Store


class TestBloomFilter:
    def test_add_and_exists(self):
        bf = BloomFilter()
        bf.add("hello")
        bf.add("world")
        assert bf.exists("hello") is True
        assert bf.exists("world") is True

    def test_not_exists(self):
        bf = BloomFilter()
        bf.add("hello")
        assert bf.exists("goodbye") is False
        assert bf.exists("missing") is False

    def test_count(self):
        bf = BloomFilter()
        assert bf.count == 0
        bf.add("a")
        assert bf.count == 1
        bf.add("b")
        bf.add("c")
        assert bf.count == 3

    def test_false_positive_rate(self):
        bf = BloomFilter(size=10000, num_hashes=7)
        # Add 1000 items
        for i in range(1000):
            bf.add(f"item-{i}")
        # Check 1000 items that were NOT added
        false_positives = sum(
            1 for i in range(1000) if bf.exists(f"other-{i}")
        )
        rate = false_positives / 1000
        assert rate < 0.05, f"False positive rate {rate:.2%} exceeds 5%"


class TestBloomCommands:
    def setup_method(self):
        self.store = Store()
        # Clear module-level bloom filters between tests
        from pyrocache.commands import _bloom_filters
        _bloom_filters.clear()

    def test_bf_add(self):
        result = dispatch(self.store, ["BF.ADD", "myfilter", "hello"])
        assert result == b":1\r\n"

    def test_bf_exists_present(self):
        dispatch(self.store, ["BF.ADD", "myfilter", "hello"])
        result = dispatch(self.store, ["BF.EXISTS", "myfilter", "hello"])
        assert result == b":1\r\n"

    def test_bf_exists_absent(self):
        dispatch(self.store, ["BF.ADD", "myfilter", "hello"])
        result = dispatch(self.store, ["BF.EXISTS", "myfilter", "nope"])
        assert result == b":0\r\n"

    def test_bf_exists_no_filter(self):
        result = dispatch(self.store, ["BF.EXISTS", "nofilter", "item"])
        assert result == b":0\r\n"

    def test_bf_add_wrong_args(self):
        result = dispatch(self.store, ["BF.ADD", "myfilter"])
        assert result.startswith(b"-ERR")

    def test_bf_exists_wrong_args(self):
        result = dispatch(self.store, ["BF.EXISTS", "myfilter"])
        assert result.startswith(b"-ERR")
