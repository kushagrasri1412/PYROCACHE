"""Integration tests for the web dashboard API."""

import json
import socket
import time

import pytest

# These tests require PyroCache server running on port 6380
# Skip if server not available

def is_server_running(port=6380):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=1)
        s.close()
        return True
    except (ConnectionRefusedError, OSError):
        return False


requires_server = pytest.mark.skipif(
    not is_server_running(),
    reason="PyroCache server not running on port 6380"
)


class TestCacheClient:
    """Test the PyroCache TCP client used by the webapp."""

    @requires_server
    def test_set_and_get(self):
        from webapp.cache_client import PyroCacheClient
        c = PyroCacheClient()
        c.connect()
        assert c.set("test:key", "hello") is True
        assert c.get("test:key") == "hello"
        c.delete("test:key")
        c.close()

    @requires_server
    def test_get_missing_key(self):
        from webapp.cache_client import PyroCacheClient
        c = PyroCacheClient()
        c.connect()
        assert c.get("test:nonexistent:key") is None
        c.close()

    @requires_server
    def test_set_with_ttl(self):
        from webapp.cache_client import PyroCacheClient
        c = PyroCacheClient()
        c.connect()
        c.set("test:ttl", "value", ex=2)
        assert c.get("test:ttl") == "value"
        ttl = c.ttl("test:ttl")
        assert 0 < ttl <= 2
        c.close()

    @requires_server
    def test_json_roundtrip(self):
        from webapp.cache_client import PyroCacheClient
        c = PyroCacheClient()
        c.connect()
        data = {"name": "PyroCache", "features": ["fast", "smart"], "version": 1}
        c.set_json("test:json", data, ex=10)
        result = c.get_json("test:json")
        assert result == data
        c.delete("test:json")
        c.close()

    @requires_server
    def test_exists_and_delete(self):
        from webapp.cache_client import PyroCacheClient
        c = PyroCacheClient()
        c.connect()
        c.set("test:exists", "yes")
        assert c.exists("test:exists") is True
        assert c.delete("test:exists") is True
        assert c.exists("test:exists") is False
        c.close()

    @requires_server
    def test_incr_rate(self):
        from webapp.cache_client import PyroCacheClient
        c = PyroCacheClient()
        c.connect()
        c.delete("test:rate")
        count1 = c.incr_rate("test:rate", window_secs=10)
        count2 = c.incr_rate("test:rate", window_secs=10)
        assert count1 == 1
        assert count2 == 2
        c.delete("test:rate")
        c.close()

    @requires_server
    def test_info(self):
        from webapp.cache_client import PyroCacheClient
        c = PyroCacheClient()
        c.connect()
        info = c.info()
        assert "pyrocache_version" in info
        assert "keys" in info
        assert "hits" in info
        c.close()


class TestRateLimiter:
    """Test rate limiting logic."""

    @requires_server
    def test_allows_under_limit(self):
        from webapp.cache_client import PyroCacheClient
        from webapp.rate_limiter import RateLimiter
        c = PyroCacheClient()
        c.connect()
        c.delete("rate:test-ip-1")
        rl = RateLimiter(c, max_requests=5, window_secs=10)
        allowed, info = rl.is_allowed("test-ip-1")
        assert allowed is True
        assert info["remaining"] == 4
        c.delete("rate:test-ip-1")
        c.close()

    @requires_server
    def test_blocks_over_limit(self):
        from webapp.cache_client import PyroCacheClient
        from webapp.rate_limiter import RateLimiter
        c = PyroCacheClient()
        c.connect()
        c.delete("rate:test-ip-2")
        rl = RateLimiter(c, max_requests=3, window_secs=10)
        for _ in range(3):
            rl.is_allowed("test-ip-2")
        allowed, info = rl.is_allowed("test-ip-2")
        assert allowed is False
        assert info["remaining"] == 0
        c.delete("rate:test-ip-2")
        c.close()


class TestSessionManager:
    """Test session tracking."""

    @requires_server
    def test_session_roundtrip(self):
        from webapp.cache_client import PyroCacheClient
        from webapp.rate_limiter import SessionManager
        c = PyroCacheClient()
        c.connect()
        sm = SessionManager(c, session_ttl=30)
        sm.set_session("test-sess-1", {"user": "test", "count": 0})
        data = sm.get_session("test-sess-1")
        assert data["user"] == "test"
        c.delete("session:test-sess-1")
        c.close()

    @requires_server
    def test_track_search(self):
        from webapp.cache_client import PyroCacheClient
        from webapp.rate_limiter import SessionManager
        c = PyroCacheClient()
        c.connect()
        sm = SessionManager(c, session_ttl=30)
        history = sm.track_search("test-sess-2", "python")
        assert "python" in history
        history = sm.track_search("test-sess-2", "rust")
        assert history[0] == "rust"
        assert history[1] == "python"
        c.delete("session:test-sess-2")
        c.close()


class TestScraper:
    """Test scraper caching logic (demo mode — no Apify key needed)."""

    @requires_server
    def test_search_returns_results(self):
        from webapp.cache_client import PyroCacheClient
        from webapp.scraper import WebScraper
        c = PyroCacheClient()
        c.connect()
        s = WebScraper(c)
        result = s.search("test query")
        assert "results" in result
        assert len(result["results"]) > 0
        assert result["cached"] is False
        c.close()

    @requires_server
    def test_search_cache_hit(self):
        from webapp.cache_client import PyroCacheClient
        from webapp.scraper import WebScraper
        c = PyroCacheClient()
        c.connect()
        s = WebScraper(c)
        # First call — cache miss
        s.search("cache test query")
        # Second call — cache hit
        result = s.search("cache test query")
        assert result["cached"] is True
        c.close()

    @requires_server
    def test_recent_searches_tracked(self):
        from webapp.cache_client import PyroCacheClient
        from webapp.scraper import WebScraper
        c = PyroCacheClient()
        c.connect()
        s = WebScraper(c)
        s.search("tracked query")
        recent = s.get_recent_searches()
        queries = [r["query"] for r in recent]
        assert "tracked query" in queries
        c.close()
