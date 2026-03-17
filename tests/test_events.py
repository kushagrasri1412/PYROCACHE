"""Tests for the event bus / observability ticker."""

import time
import pytest
from pyrocache.events import EventBus, EventType, EventSeverity, CacheEvent


@pytest.fixture
def bus():
    return EventBus(max_events=10)


class TestEventBus:
    """Test event bus ring buffer and structured events."""

    def test_emit_and_recent(self, bus):
        bus.emit(EventType.CACHE_HIT, "hit on key1", severity=EventSeverity.SUCCESS, key="key1")
        events = bus.recent(10)
        assert len(events) == 1
        assert events[0]["type"] == EventType.CACHE_HIT
        assert events[0]["severity"] == "success"
        assert events[0]["key"] == "key1"

    def test_recent_returns_newest_first(self, bus):
        bus.emit(EventType.CACHE_HIT, "first")
        bus.emit(EventType.CACHE_MISS, "second")
        bus.emit(EventType.KEY_EXPIRED, "third")
        events = bus.recent(10)
        assert events[0]["message"] == "third"
        assert events[2]["message"] == "first"

    def test_ring_buffer_evicts_oldest(self, bus):
        """Bus with max_events=10 should drop oldest after 10 events."""
        for i in range(15):
            bus.emit(EventType.CACHE_HIT, f"event_{i}")
        events = bus.recent(20)
        assert len(events) == 10
        # Oldest kept should be event_5
        assert events[-1]["message"] == "event_5"

    def test_counts_tracks_per_type(self, bus):
        bus.emit(EventType.CACHE_HIT, "a")
        bus.emit(EventType.CACHE_HIT, "b")
        bus.emit(EventType.CACHE_MISS, "c")
        counts = bus.counts()
        assert counts[EventType.CACHE_HIT] == 2
        assert counts[EventType.CACHE_MISS] == 1

    def test_clear_empties_buffer(self, bus):
        bus.emit(EventType.CACHE_HIT, "test")
        assert len(bus.recent()) > 0
        bus.clear()
        assert len(bus.recent()) == 0

    def test_event_age_sec(self, bus):
        bus.emit(EventType.CACHE_HIT, "test")
        events = bus.recent()
        assert events[0]["age_sec"] >= 0
        assert events[0]["age_sec"] < 2

    def test_event_details(self, bus):
        bus.emit(EventType.HOT_KEY_DETECTED, "hot", details={"count": 42, "risk": "high"})
        events = bus.recent()
        assert events[0]["details"]["count"] == 42
        assert events[0]["details"]["risk"] == "high"

    def test_all_event_types_valid(self):
        """All EventType enum members should be strings."""
        for et in EventType:
            assert isinstance(et.value, str)

    def test_all_severity_levels_valid(self):
        for s in EventSeverity:
            assert s.value in ("info", "warn", "error", "success")


class TestCacheEvent:
    def test_to_dict(self):
        evt = CacheEvent(type="test", message="hello", severity="info", key="k1")
        d = evt.to_dict()
        assert d["type"] == "test"
        assert d["message"] == "hello"
        assert "age_sec" in d
        assert "timestamp" in d
