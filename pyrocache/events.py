"""Lightweight event bus — ring buffer of structured cache events for observability."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class EventSeverity(str, Enum):
    INFO = "info"
    WARN = "warn"
    ERROR = "error"
    SUCCESS = "success"


class EventType(str, Enum):
    CACHE_HIT = "cache_hit"
    CACHE_MISS = "cache_miss"
    STALE_SERVED = "stale_served"
    STALE_ERROR_FALLBACK = "stale_error_fallback"
    STAMPEDE_PREVENTED = "stampede_prevented"
    HOT_KEY_DETECTED = "hot_key_detected"
    KEY_EXPIRED = "key_expired"
    KEY_EVICTED = "key_evicted"
    PREWARM_TRIGGERED = "prewarm_triggered"
    AUTH_FAILURE = "auth_failure"
    UPSTREAM_ERROR = "upstream_error"
    SEMANTIC_HIT = "semantic_hit"
    BACKGROUND_REFRESH = "background_refresh"
    COST_SAVED = "cost_saved"


@dataclass
class CacheEvent:
    type: str
    message: str
    severity: str = "info"
    key: str = ""
    details: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "message": self.message,
            "severity": self.severity,
            "key": self.key,
            "details": self.details,
            "timestamp": self.timestamp,
            "age_sec": round(time.time() - self.timestamp, 1),
        }


class EventBus:
    """Bounded ring buffer of recent cache events. Thread-safe via deque."""

    def __init__(self, max_events: int = 100) -> None:
        self._events: deque[CacheEvent] = deque(maxlen=max_events)
        self._counters: dict[str, int] = {}

    def emit(self, event_type: str, message: str, severity: str = "info",
             key: str = "", details: dict | None = None) -> CacheEvent:
        """Create and store an event, return it."""
        evt = CacheEvent(
            type=event_type,
            message=message,
            severity=severity,
            key=key,
            details=details or {},
        )
        self._events.append(evt)
        self._counters[event_type] = self._counters.get(event_type, 0) + 1
        return evt

    def recent(self, n: int = 50) -> list[dict]:
        """Return last n events as dicts (newest first)."""
        events = list(self._events)
        return [e.to_dict() for e in reversed(events[-n:])]

    def counts(self) -> dict[str, int]:
        """Return event type counters."""
        return dict(self._counters)

    def clear(self) -> None:
        self._events.clear()


# Global singleton
event_bus = EventBus()
