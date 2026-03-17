"""Tests for hot key detection and risk scoring."""

import time
import pytest
from pyrocache.hotkeys import HotKeyDetector


@pytest.fixture
def detector():
    return HotKeyDetector(hot_threshold_1m=5, high_risk_ttl_ms=30000)


class TestHotKeyDetector:

    def test_record_and_count(self, detector):
        for _ in range(10):
            detector.record_access("key1")
        assert detector.get_count("key1", 60) == 10

    def test_count_zero_for_unknown_key(self, detector):
        assert detector.get_count("nonexistent", 60) == 0

    def test_get_hot_keys_ranked(self, detector):
        for _ in range(20):
            detector.record_access("hot")
        for _ in range(5):
            detector.record_access("warm")
        for _ in range(2):
            detector.record_access("cold")
        keys = detector.get_hot_keys(top_n=10)
        assert len(keys) == 3
        assert keys[0]["key"] == "hot"
        assert keys[0]["count_1m"] == 20

    def test_risk_scoring_no_ttl(self, detector):
        """Hot key with no TTL = medium risk."""
        for _ in range(10):
            detector.record_access("k")
        keys = detector.get_hot_keys()
        assert keys[0]["risk"] == "medium"  # hot but no TTL info

    def test_active_hot_count(self, detector):
        for _ in range(10):
            detector.record_access("hot1")
        for _ in range(10):
            detector.record_access("hot2")
        for _ in range(2):
            detector.record_access("cold")
        assert detector.active_hot_count == 2

    def test_cleanup_removes_stale(self, detector):
        detector.record_access("old_key")
        assert detector.get_count("old_key", 999) == 1
        # Cleanup with max_age=0 should remove everything
        detector.cleanup(max_age_secs=0)
        assert len(detector._access_times) == 0

    def test_top_n_limit(self, detector):
        for i in range(20):
            for _ in range(i + 1):
                detector.record_access(f"key_{i}")
        keys = detector.get_hot_keys(top_n=5)
        assert len(keys) == 5

    def test_qps_calculation(self, detector):
        for _ in range(60):
            detector.record_access("k")
        keys = detector.get_hot_keys()
        assert keys[0]["qps"] == pytest.approx(1.0, abs=0.01)

    def test_stats(self, detector):
        detector.record_access("a")
        s = detector.stats()
        assert "tracked_keys" in s
        assert "hot_keys_active" in s
        assert s["tracked_keys"] == 1
