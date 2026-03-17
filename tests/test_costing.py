"""Tests for the cost savings tracker."""

import pytest
from pyrocache.costing import CostTracker, CostConfig


@pytest.fixture
def tracker():
    return CostTracker(CostConfig(
        avg_upstream_latency_ms=2500.0,
        avg_upstream_cost_usd=0.002,
        avg_cache_latency_ms=0.5,
    ))


class TestCostTracker:

    def test_record_hit_increments(self, tracker):
        tracker.record_hit("search:abc", 0.5)
        assert tracker.cache_hits == 1
        assert tracker.avoided_calls == 1

    def test_record_miss_increments(self, tracker):
        tracker.record_miss("search:abc", 2500)
        assert tracker.cache_misses == 1
        assert tracker.avoided_calls == 0  # miss doesn't avoid

    def test_record_stale_serve(self, tracker):
        tracker.record_stale_serve()
        assert tracker.stale_serves == 1
        assert tracker.avoided_calls == 1

    def test_estimated_cost_saved(self, tracker):
        for _ in range(10):
            tracker.record_hit("k", 0.5)
        assert tracker.estimated_cost_saved_usd == pytest.approx(0.02, abs=0.001)

    def test_latency_saved(self, tracker):
        tracker.record_hit("k", 0.5)
        # Should save ~2499.5ms
        assert tracker.total_latency_saved_ms > 2499

    def test_coalesced_saves(self, tracker):
        tracker.record_coalesced(5)
        assert tracker.coalesced_saves == 5
        assert tracker.avoided_calls == 5

    def test_top_expensive_misses(self, tracker):
        for _ in range(5):
            tracker.record_miss("search:abc", 2500)
        for _ in range(3):
            tracker.record_miss("topic:xyz", 2500)
        top = tracker.top_expensive_misses(2)
        assert len(top) == 2
        assert top[0]["pattern"] == "search:*"
        assert top[0]["misses"] == 5

    def test_pattern_extraction(self, tracker):
        assert tracker._extract_pattern("search:abc123") == "search:*"
        assert tracker._extract_pattern("single_key") == "single_key"
        assert tracker._extract_pattern("") == "unknown"

    def test_stats_returns_complete_dict(self, tracker):
        tracker.record_hit("a", 1)
        tracker.record_miss("b", 2500)
        s = tracker.stats()
        assert "avoided_calls" in s
        assert "cache_hits" in s
        assert "cache_misses" in s
        assert "latency_saved_ms" in s
        assert "estimated_cost_saved_usd" in s
        assert "top_expensive_misses" in s
        assert "uptime_hours" in s

    def test_zero_avoided_no_division_error(self, tracker):
        s = tracker.stats()
        assert s["avg_latency_saved_ms"] == 0
