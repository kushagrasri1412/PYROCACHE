"""Stale-while-revalidate and stale-if-error cache strategy."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable

from .events import event_bus, EventType, EventSeverity


class CacheStatus:
    HIT = "hit"
    MISS = "miss"
    STALE = "stale"
    STALE_ERROR = "stale_error_fallback"


class StaleCache:
    """Wraps a cache client with stale-while-revalidate and stale-if-error.

    When a key expires:
    - If within stale_revalidate_sec, serve stale immediately + refresh in background
    - If upstream fails and stale copy exists within stale_error_sec, serve stale
    """

    def __init__(
        self,
        cache_client,
        stale_revalidate_sec: int = 30,
        stale_error_sec: int = 120,
    ) -> None:
        self.cache = cache_client
        self.stale_revalidate_sec = stale_revalidate_sec
        self.stale_error_sec = stale_error_sec

        # Stats
        self.stale_serves: int = 0
        self.stale_error_serves: int = 0
        self.background_refreshes: int = 0
        self.refresh_failures: int = 0

    def get_with_stale(self, primary_key: str, stale_key: str | None = None) -> tuple[Any, str]:
        """Get value with stale fallback awareness.

        Returns:
            (value, cache_status) where cache_status is one of CacheStatus values.

        The stale copy is stored under '{key}:stale' with a longer TTL.
        """
        if stale_key is None:
            stale_key = f"{primary_key}:stale"

        # Try primary (fresh) cache
        value = self.cache.get_json(primary_key)
        if value is not None:
            return value, CacheStatus.HIT

        # Primary miss — check stale copy
        stale_value = self.cache.get_json(stale_key)
        if stale_value is not None:
            self.stale_serves += 1
            event_bus.emit(
                EventType.STALE_SERVED,
                f"Served stale data while refreshing: {primary_key}",
                severity=EventSeverity.WARN,
                key=primary_key,
            )
            return stale_value, CacheStatus.STALE

        return None, CacheStatus.MISS

    def set_with_stale(self, primary_key: str, value: Any,
                       primary_ttl: int = 300, stale_key: str | None = None) -> None:
        """Store value in both primary and stale locations.

        Primary gets normal TTL, stale gets extended TTL for fallback.
        """
        if stale_key is None:
            stale_key = f"{primary_key}:stale"

        self.cache.set_json(primary_key, value, ex=primary_ttl)
        stale_ttl = primary_ttl + self.stale_revalidate_sec + self.stale_error_sec
        self.cache.set_json(stale_key, value, ex=stale_ttl)

    def serve_stale_on_error(self, primary_key: str, stale_key: str | None = None) -> tuple[Any, str]:
        """When upstream fails, attempt to serve stale copy.

        Returns:
            (value, cache_status) — value may be None if no stale copy exists.
        """
        if stale_key is None:
            stale_key = f"{primary_key}:stale"

        stale_value = self.cache.get_json(stale_key)
        if stale_value is not None:
            self.stale_error_serves += 1
            event_bus.emit(
                EventType.STALE_ERROR_FALLBACK,
                f"Upstream error — recovered with stale fallback: {primary_key}",
                severity=EventSeverity.WARN,
                key=primary_key,
            )
            return stale_value, CacheStatus.STALE_ERROR

        return None, CacheStatus.MISS

    def record_background_refresh(self, success: bool = True) -> None:
        """Track background refresh outcome."""
        if success:
            self.background_refreshes += 1
            event_bus.emit(
                EventType.BACKGROUND_REFRESH,
                "Background cache refresh completed",
                severity=EventSeverity.SUCCESS,
            )
        else:
            self.refresh_failures += 1

    def stats(self) -> dict:
        return {
            "stale_serves": self.stale_serves,
            "stale_error_serves": self.stale_error_serves,
            "background_refreshes": self.background_refreshes,
            "refresh_failures": self.refresh_failures,
            "stale_revalidate_sec": self.stale_revalidate_sec,
            "stale_error_sec": self.stale_error_sec,
        }
