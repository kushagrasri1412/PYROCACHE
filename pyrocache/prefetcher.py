"""Background asyncio task: pre-warm predicted keys."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from .logger import prefetch_log

if TYPE_CHECKING:
    from .eviction import LRUCache
    from .expiry import ExpiryManager
    from .predictor import AccessLogger, AIPredictor
    from .store import Store


class Prefetcher:
    """Background task that predicts hot keys and pre-warms them."""

    def __init__(
        self,
        store: "Store",
        lru: "LRUCache",
        expiry: "ExpiryManager",
        predictor: "AIPredictor",
        logger: "AccessLogger",
        stats: dict,
        interval: int = 60,
    ) -> None:
        self.store = store
        self.lru = lru
        self.expiry = expiry
        self.predictor = predictor
        self.logger = logger
        self.stats = stats
        self.interval = interval

    async def run(self) -> None:
        """Infinite loop: sleep interval, call predict, pre-warm keys."""
        while True:
            await asyncio.sleep(self.interval)
            try:
                log = self.logger.get_recent()
                if not log:
                    continue
                predicted_keys = self.predictor.predict(log)
                for key in predicted_keys:
                    if self.store.exists(key):
                        # Refresh TTL to prevent LRU eviction
                        self.expiry.set_expiry(key, ttl_ms=120_000)  # 2 min
                        # Move to most-recently-used in LRU
                        self.lru.touch(key)
                        self.stats["prewarmed"] += 1
            except Exception as e:
                prefetch_log.warning("Prediction cycle failed: %s", e)
