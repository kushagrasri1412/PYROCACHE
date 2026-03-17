"""Tests for pyrocache.pubsub."""

import asyncio

import pytest

from pyrocache.pubsub import PubSubManager


class TestPubSub:
    def setup_method(self):
        self.pubsub = PubSubManager()

    def test_publish_no_subscribers(self):
        """Publish to channel with no subscribers → returns 0."""
        count = self.pubsub.publish("ch1", "hello")
        assert count == 0

    def test_subscribe_then_publish(self):
        """Subscribe → publish → queue receives message."""
        queue = self.pubsub.subscribe("ch1")
        count = self.pubsub.publish("ch1", "hello")
        assert count == 1
        assert queue.get_nowait() == "hello"

    def test_two_subscribers(self):
        """Two subscribers → publish → both queues receive message."""
        q1 = self.pubsub.subscribe("ch1")
        q2 = self.pubsub.subscribe("ch1")
        count = self.pubsub.publish("ch1", "hello")
        assert count == 2
        assert q1.get_nowait() == "hello"
        assert q2.get_nowait() == "hello"

    def test_unsubscribe(self):
        """Unsubscribe → publish → unsubscribed queue does not receive."""
        q1 = self.pubsub.subscribe("ch1")
        self.pubsub.unsubscribe("ch1", q1)
        count = self.pubsub.publish("ch1", "hello")
        assert count == 0
        assert q1.empty()

    def test_subscribe_same_channel_twice(self):
        """Client subscribes to same channel twice — two separate queues."""
        q1 = self.pubsub.subscribe("ch1")
        q2 = self.pubsub.subscribe("ch1")
        count = self.pubsub.publish("ch1", "msg")
        assert count == 2

    def test_unsubscribe_all(self):
        q1 = self.pubsub.subscribe("ch1")
        q2 = self.pubsub.subscribe("ch2")
        self.pubsub.unsubscribe_all({"ch1": q1, "ch2": q2})
        assert self.pubsub.publish("ch1", "msg") == 0
        assert self.pubsub.publish("ch2", "msg") == 0

    def test_large_message(self):
        """PUBLISH with very long message — queue accepts it."""
        queue = self.pubsub.subscribe("ch1")
        big_msg = "x" * 100_000
        self.pubsub.publish("ch1", big_msg)
        assert queue.get_nowait() == big_msg

    def test_multiple_channels(self):
        q1 = self.pubsub.subscribe("ch1")
        q2 = self.pubsub.subscribe("ch2")
        self.pubsub.publish("ch1", "msg1")
        self.pubsub.publish("ch2", "msg2")
        assert q1.get_nowait() == "msg1"
        assert q2.get_nowait() == "msg2"
        assert q1.empty()  # ch1 didn't get ch2's message
