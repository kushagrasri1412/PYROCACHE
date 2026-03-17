"""Tests for stale-while-revalidate and stale-if-error cache strategy."""

import pytest
from pyrocache.stale_cache import StaleCache, CacheStatus


class MockCacheClient:
    """In-memory mock of PyroCacheClient for testing."""

    def __init__(self):
        self._data = {}

    def get_json(self, key):
        return self._data.get(key)

    def set_json(self, key, value, ex=None):
        self._data[key] = value

    def delete(self, key):
        self._data.pop(key, None)


@pytest.fixture
def mock_cache():
    return MockCacheClient()


@pytest.fixture
def stale(mock_cache):
    return StaleCache(mock_cache, stale_revalidate_sec=30, stale_error_sec=120)


class TestStaleCache:

    def test_fresh_hit(self, stale, mock_cache):
        stale.set_with_stale("k1", {"data": "fresh"}, primary_ttl=300)
        val, status = stale.get_with_stale("k1")
        assert status == CacheStatus.HIT
        assert val["data"] == "fresh"

    def test_stale_fallback_when_primary_expired(self, stale, mock_cache):
        stale.set_with_stale("k1", {"data": "original"}, primary_ttl=300)
        # Simulate primary key expiry
        mock_cache.delete("k1")
        val, status = stale.get_with_stale("k1")
        assert status == CacheStatus.STALE
        assert val["data"] == "original"
        assert stale.stale_serves == 1

    def test_miss_when_nothing_cached(self, stale):
        val, status = stale.get_with_stale("nonexistent")
        assert status == CacheStatus.MISS
        assert val is None

    def test_stale_error_fallback(self, stale, mock_cache):
        stale.set_with_stale("k1", {"data": "backup"}, primary_ttl=300)
        mock_cache.delete("k1")  # primary expired
        val, status = stale.serve_stale_on_error("k1")
        assert status == CacheStatus.STALE_ERROR
        assert val["data"] == "backup"
        assert stale.stale_error_serves == 1

    def test_stale_error_returns_none_when_no_stale(self, stale):
        val, status = stale.serve_stale_on_error("nonexistent")
        assert val is None
        assert status == CacheStatus.MISS

    def test_set_with_stale_stores_both_keys(self, stale, mock_cache):
        stale.set_with_stale("k1", {"x": 1}, primary_ttl=300)
        assert mock_cache.get_json("k1") is not None
        assert mock_cache.get_json("k1:stale") is not None

    def test_custom_stale_key(self, stale, mock_cache):
        stale.set_with_stale("k1", {"x": 1}, primary_ttl=300, stale_key="backup:k1")
        mock_cache.delete("k1")
        val, status = stale.get_with_stale("k1", stale_key="backup:k1")
        assert status == CacheStatus.STALE

    def test_record_background_refresh_success(self, stale):
        stale.record_background_refresh(success=True)
        assert stale.background_refreshes == 1
        assert stale.refresh_failures == 0

    def test_record_background_refresh_failure(self, stale):
        stale.record_background_refresh(success=False)
        assert stale.background_refreshes == 0
        assert stale.refresh_failures == 1

    def test_stats(self, stale, mock_cache):
        stale.set_with_stale("k1", {"data": 1}, primary_ttl=300)
        mock_cache.delete("k1")
        stale.get_with_stale("k1")
        stale.serve_stale_on_error("k1")
        s = stale.stats()
        assert s["stale_serves"] == 1
        assert s["stale_error_serves"] == 1
        assert s["stale_revalidate_sec"] == 30
        assert s["stale_error_sec"] == 120
