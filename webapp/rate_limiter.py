"""Rate limiter built on PyroCache — demonstrates real-world cache use case."""

from __future__ import annotations

from .cache_client import PyroCacheClient


class RateLimiter:
    """IP-based rate limiter using PyroCache as the backing store."""

    def __init__(self, cache: PyroCacheClient, max_requests: int = 20, window_secs: int = 60) -> None:
        self.cache = cache
        self.max_requests = max_requests
        self.window_secs = window_secs

    def is_allowed(self, client_ip: str) -> tuple[bool, dict]:
        """Check if a request from this IP is allowed.

        Returns (allowed: bool, info: dict with rate limit details).
        """
        key = f"rate:{client_ip}"
        current = self.cache.incr_rate(key, self.window_secs)
        remaining = max(0, self.max_requests - current)
        ttl = self.cache.ttl(key)

        info = {
            "limit": self.max_requests,
            "remaining": remaining,
            "current": current,
            "reset_in": ttl if ttl > 0 else self.window_secs,
            "window": self.window_secs,
        }

        return current <= self.max_requests, info


class SessionManager:
    """Session management using PyroCache."""

    def __init__(self, cache: PyroCacheClient, session_ttl: int = 3600) -> None:
        self.cache = cache
        self.session_ttl = session_ttl

    def get_session(self, session_id: str) -> dict | None:
        """Get session data."""
        return self.cache.get_json(f"session:{session_id}")

    def set_session(self, session_id: str, data: dict) -> None:
        """Store session data."""
        self.cache.set_json(f"session:{session_id}", data, ex=self.session_ttl)

    def track_search(self, session_id: str, query: str) -> list[str]:
        """Track a user's search history in their session."""
        session = self.get_session(session_id) or {"searches": [], "count": 0}
        session["searches"].insert(0, query)
        session["searches"] = session["searches"][:10]  # Keep last 10
        session["count"] = session.get("count", 0) + 1
        self.set_session(session_id, session)
        return session["searches"]
