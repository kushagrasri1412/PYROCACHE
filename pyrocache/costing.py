"""Cost savings tracker — estimates business value of caching."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class CostConfig:
    """Configurable cost assumptions per upstream call."""
    avg_upstream_latency_ms: float = 2500.0     # Average Apify/API call latency
    avg_upstream_cost_usd: float = 0.002         # ~$0.002 per Apify scrape
    avg_cache_latency_ms: float = 0.5            # Sub-millisecond cache hit


class CostTracker:
    """Tracks avoided upstream calls, latency saved, and estimated cost savings."""

    def __init__(self, config: CostConfig | None = None) -> None:
        self.config = config or CostConfig()

        # Counters
        self.cache_hits: int = 0
        self.cache_misses: int = 0
        self.stale_serves: int = 0
        self.coalesced_saves: int = 0

        # Latency tracking
        self.total_latency_saved_ms: float = 0.0
        self.total_miss_latency_ms: float = 0.0

        # Per-route / per-key-pattern tracking
        self._miss_by_pattern: dict[str, int] = defaultdict(int)
        self._hit_by_pattern: dict[str, int] = defaultdict(int)

        self._start_time = time.time()

    def record_hit(self, key: str = "", latency_ms: float = 0.0) -> None:
        """Record a cache hit and estimate savings."""
        self.cache_hits += 1
        saved = self.config.avg_upstream_latency_ms - latency_ms
        self.total_latency_saved_ms += max(0, saved)
        pattern = self._extract_pattern(key)
        self._hit_by_pattern[pattern] += 1

    def record_miss(self, key: str = "", latency_ms: float = 0.0) -> None:
        """Record a cache miss (upstream call was required)."""
        self.cache_misses += 1
        self.total_miss_latency_ms += latency_ms
        pattern = self._extract_pattern(key)
        self._miss_by_pattern[pattern] += 1

    def record_stale_serve(self) -> None:
        """Record a stale serve (avoided upstream despite expiry)."""
        self.stale_serves += 1
        self.total_latency_saved_ms += self.config.avg_upstream_latency_ms

    def record_coalesced(self, count: int = 1) -> None:
        """Record coalesced/stampede-prevented requests."""
        self.coalesced_saves += count
        self.total_latency_saved_ms += count * self.config.avg_upstream_latency_ms

    @property
    def avoided_calls(self) -> int:
        return self.cache_hits + self.stale_serves + self.coalesced_saves

    @property
    def estimated_cost_saved_usd(self) -> float:
        return self.avoided_calls * self.config.avg_upstream_cost_usd

    @property
    def uptime_hours(self) -> float:
        return (time.time() - self._start_time) / 3600

    def top_expensive_misses(self, n: int = 10) -> list[dict]:
        """Return the key patterns with the most cache misses."""
        sorted_patterns = sorted(
            self._miss_by_pattern.items(), key=lambda x: x[1], reverse=True
        )
        return [
            {"pattern": p, "misses": c, "estimated_cost": round(c * self.config.avg_upstream_cost_usd, 4)}
            for p, c in sorted_patterns[:n]
        ]

    def _extract_pattern(self, key: str) -> str:
        """Extract a broad pattern from a cache key for grouping."""
        if not key:
            return "unknown"
        parts = key.split(":")
        if len(parts) >= 2:
            return f"{parts[0]}:*"
        return key

    def stats(self) -> dict:
        avg_latency_saved = (
            self.total_latency_saved_ms / self.avoided_calls
            if self.avoided_calls > 0 else 0
        )
        return {
            "avoided_calls": self.avoided_calls,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "stale_serves": self.stale_serves,
            "coalesced_saves": self.coalesced_saves,
            "latency_saved_ms": round(self.total_latency_saved_ms, 1),
            "avg_latency_saved_ms": round(avg_latency_saved, 1),
            "estimated_cost_saved_usd": round(self.estimated_cost_saved_usd, 4),
            "uptime_hours": round(self.uptime_hours, 2),
            "top_expensive_misses": self.top_expensive_misses(5),
        }


# Global singleton
cost_tracker = CostTracker()
