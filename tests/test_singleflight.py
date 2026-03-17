"""Tests for stampede protection / singleflight module."""

import asyncio
import pytest
from pyrocache.singleflight import SingleFlight


@pytest.fixture
def sf():
    return SingleFlight()


class TestSingleFlight:
    """Test stampede protection / request coalescing."""

    def test_single_request_passes_through(self, sf):
        """A single request should execute the fetch function once."""
        call_count = 0

        async def fetch():
            nonlocal call_count
            call_count += 1
            return "result"

        result = asyncio.get_event_loop().run_until_complete(sf.do("k1", fetch))
        assert result == "result"
        assert call_count == 1
        assert sf.coalesced_requests == 0

    def test_concurrent_requests_coalesced(self, sf):
        """Multiple concurrent requests for the same key should trigger only 1 fetch."""
        call_count = 0

        async def fetch():
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.05)
            return "shared_result"

        async def run():
            tasks = [sf.do("k1", fetch) for _ in range(100)]
            results = await asyncio.gather(*tasks)
            return results

        results = asyncio.get_event_loop().run_until_complete(run())
        assert all(r == "shared_result" for r in results)
        assert call_count == 1, f"Expected 1 upstream fetch, got {call_count}"
        assert sf.coalesced_requests == 99

    def test_different_keys_not_coalesced(self, sf):
        """Different keys should each trigger their own fetch."""
        keys_fetched = []

        async def make_fetch(key):
            async def fetch():
                keys_fetched.append(key)
                await asyncio.sleep(0.01)
                return f"result_{key}"
            return fetch

        async def run():
            tasks = [sf.do(f"k{i}", await make_fetch(f"k{i}")) for i in range(5)]
            return await asyncio.gather(*tasks)

        results = asyncio.get_event_loop().run_until_complete(run())
        assert len(keys_fetched) == 5
        assert sf.coalesced_requests == 0

    def test_fetch_error_propagates_to_all_waiters(self, sf):
        """If fetch fails, all waiters should receive the error."""
        async def bad_fetch():
            await asyncio.sleep(0.05)
            raise ValueError("upstream down")

        async def run():
            tasks = [sf.do("k1", bad_fetch) for _ in range(5)]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            return results

        results = asyncio.get_event_loop().run_until_complete(run())
        assert all(isinstance(r, ValueError) for r in results)

    def test_inflight_count(self, sf):
        """inflight_count should reflect active fetches."""
        assert sf.inflight_count == 0

        async def run():
            async def slow_fetch():
                assert sf.inflight_count == 1
                await asyncio.sleep(0.05)
                return "ok"
            await sf.do("k1", slow_fetch)
            assert sf.inflight_count == 0

        asyncio.get_event_loop().run_until_complete(run())

    def test_stats(self, sf):
        """Stats should reflect all counters."""
        s = sf.stats()
        assert s["coalesced_requests"] == 0
        assert s["inflight_keys"] == 0
        assert s["stampede_prevented"] == 0
        assert s["total_flights"] == 0

    def test_sequential_same_key_not_coalesced(self, sf):
        """Sequential (not concurrent) requests for the same key should each fetch."""
        call_count = 0

        async def fetch():
            nonlocal call_count
            call_count += 1
            return "result"

        async def run():
            r1 = await sf.do("k1", fetch)
            r2 = await sf.do("k1", fetch)
            return r1, r2

        r1, r2 = asyncio.get_event_loop().run_until_complete(run())
        assert call_count == 2
        assert sf.coalesced_requests == 0
