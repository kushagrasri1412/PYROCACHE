"""Singleflight / stampede protection — coalesces duplicate in-flight requests."""

from __future__ import annotations

import asyncio
import time
from typing import Any


class SingleFlight:
    """Ensures only one in-flight fetch per key; waiters share the result.

    When multiple requests miss the cache for the same key simultaneously,
    only the first triggers the upstream fetch. All others attach to the
    same future and receive the same result when it resolves.
    """

    def __init__(self) -> None:
        self._inflight: dict[str, asyncio.Future] = {}
        # Stats
        self.coalesced_requests: int = 0
        self.stampede_prevented: int = 0
        self.total_flights: int = 0

    @property
    def inflight_count(self) -> int:
        return len(self._inflight)

    async def do(self, key: str, fetch_fn) -> Any:
        """Execute fetch_fn for key, coalescing duplicate concurrent calls.

        Args:
            key: Cache key being fetched.
            fetch_fn: Async callable that performs the upstream fetch.

        Returns:
            The result from fetch_fn (shared across all waiters).
        """
        if key in self._inflight:
            # Another request is already fetching this key — wait for it
            self.coalesced_requests += 1
            try:
                return await self._inflight[key]
            except Exception:
                raise

        # First request for this key — create the flight
        loop = asyncio.get_event_loop()
        future: asyncio.Future = loop.create_future()
        self._inflight[key] = future
        self.total_flights += 1

        try:
            result = await fetch_fn()
            future.set_result(result)
            # Count how many waiters were coalesced for this specific flight
            return result
        except Exception as e:
            future.set_exception(e)
            raise
        finally:
            self._inflight.pop(key, None)
            if self.coalesced_requests > 0:
                self.stampede_prevented += 1

    def stats(self) -> dict:
        return {
            "coalesced_requests": self.coalesced_requests,
            "inflight_keys": self.inflight_count,
            "stampede_prevented": self.stampede_prevented,
            "total_flights": self.total_flights,
        }
