"""Hot key detection — rolling frequency counters and risk scoring."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass
class HotKeyInfo:
    key: str
    count_1m: int
    count_5m: int
    qps: float
    ttl_remaining_ms: int
    risk: str  # "low", "medium", "high", "critical"


class HotKeyDetector:
    """Tracks per-key request frequency with rolling 1m and 5m windows."""

    def __init__(self, hot_threshold_1m: int = 10, high_risk_ttl_ms: int = 30000) -> None:
        self.hot_threshold_1m = hot_threshold_1m
        self.high_risk_ttl_ms = high_risk_ttl_ms

        # Rolling window: key → deque of timestamps
        self._access_times: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=5000)
        )

    def record_access(self, key: str) -> None:
        """Record a key access timestamp."""
        self._access_times[key].append(time.monotonic())

    def get_count(self, key: str, window_secs: float) -> int:
        """Count accesses for key within the last window_secs."""
        if key not in self._access_times:
            return 0
        cutoff = time.monotonic() - window_secs
        times = self._access_times[key]
        return sum(1 for t in times if t > cutoff)

    def get_hot_keys(self, expiry_manager=None, top_n: int = 10) -> list[dict]:
        """Return top N hot keys ranked by 1-minute access count."""
        now = time.monotonic()
        cutoff_1m = now - 60
        cutoff_5m = now - 300

        scored: list[tuple[str, int, int]] = []
        for key, times in self._access_times.items():
            c1 = sum(1 for t in times if t > cutoff_1m)
            c5 = sum(1 for t in times if t > cutoff_5m)
            if c1 > 0:
                scored.append((key, c1, c5))

        # Sort by 1m count descending
        scored.sort(key=lambda x: x[1], reverse=True)

        results = []
        for key, c1, c5 in scored[:top_n]:
            ttl_ms = -1
            if expiry_manager:
                ttl_ms = expiry_manager.get_ttl_ms(key)

            risk = self._compute_risk(c1, ttl_ms)
            qps = c1 / 60.0

            results.append({
                "key": key,
                "count_1m": c1,
                "count_5m": c5,
                "qps": round(qps, 2),
                "ttl_remaining_ms": ttl_ms,
                "risk": risk,
            })

        return results

    def _compute_risk(self, count_1m: int, ttl_ms: int) -> str:
        """Compute risk level based on frequency and TTL."""
        is_hot = count_1m >= self.hot_threshold_1m
        is_expiring_soon = 0 < ttl_ms < self.high_risk_ttl_ms

        if is_hot and is_expiring_soon:
            return "critical"
        elif is_hot and ttl_ms == -1:
            return "medium"  # hot but no TTL
        elif is_hot:
            return "high" if ttl_ms < 60000 else "medium"
        elif is_expiring_soon:
            return "medium"
        return "low"

    @property
    def active_hot_count(self) -> int:
        cutoff = time.monotonic() - 60
        return sum(
            1 for times in self._access_times.values()
            if sum(1 for t in times if t > cutoff) >= self.hot_threshold_1m
        )

    def cleanup(self, max_age_secs: float = 600) -> None:
        """Remove keys with no accesses in the last max_age_secs."""
        cutoff = time.monotonic() - max_age_secs
        stale = [k for k, times in self._access_times.items()
                 if not times or times[-1] < cutoff]
        for k in stale:
            del self._access_times[k]

    def stats(self) -> dict:
        return {
            "tracked_keys": len(self._access_times),
            "hot_keys_active": self.active_hot_count,
        }


# Global singleton
hot_key_detector = HotKeyDetector()
