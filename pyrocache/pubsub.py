"""Pub/Sub — SUBSCRIBE / PUBLISH / UNSUBSCRIBE with asyncio Queue."""

from __future__ import annotations

import asyncio
from collections import defaultdict


class PubSubManager:
    """Channel-based pub/sub with asyncio Queue per subscriber."""

    def __init__(self) -> None:
        self._channels: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, channel: str) -> asyncio.Queue:
        """Create queue, register in channel set, return queue."""
        queue: asyncio.Queue = asyncio.Queue()
        self._channels[channel].add(queue)
        return queue

    def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        """Remove queue from channel set."""
        if channel in self._channels:
            self._channels[channel].discard(queue)
            if not self._channels[channel]:
                del self._channels[channel]

    def publish(self, channel: str, message: str) -> int:
        """Put message onto every subscriber queue. Return subscriber count."""
        if channel not in self._channels:
            return 0
        subscribers = self._channels[channel]
        for queue in subscribers:
            queue.put_nowait(message)
        return len(subscribers)

    def unsubscribe_all(self, queues: dict[str, asyncio.Queue]) -> None:
        """Remove all queues for a disconnecting client."""
        for channel, queue in queues.items():
            self.unsubscribe(channel, queue)
