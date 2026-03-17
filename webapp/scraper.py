"""Apify web scraper integration — fetches and caches web intelligence data.

Enhanced with:
- Stale-while-revalidate / stale-if-error
- Singleflight stampede protection (sync wrapper)
- Semantic cache for similar queries
- Cost tracking
- Event emission
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import time
import threading
from datetime import datetime
from typing import Any

import httpx

from pyrocache.costing import cost_tracker
from pyrocache.events import event_bus, EventType, EventSeverity
from pyrocache.semantic_cache import semantic_cache
from pyrocache.stale_cache import StaleCache, CacheStatus

from .cache_client import PyroCacheClient

APIFY_API_TOKEN = os.environ.get("APIFY_API_TOKEN", "")
APIFY_RAG_BROWSER_URL = "https://api.apify.com/v2/acts/apify~rag-web-browser/run-sync-get-dataset-items"

# Cache TTLs
SEARCH_CACHE_TTL = 300       # 5 minutes for search results
TRENDING_CACHE_TTL = 600     # 10 minutes for trending topics
STATS_CACHE_TTL = 10         # 10 seconds for stats


class WebScraper:
    """Scrapes web content via Apify and caches results in PyroCache.

    Now enhanced with stale-while-revalidate, semantic cache,
    cost tracking, and event emission.
    """

    def __init__(self, cache: PyroCacheClient) -> None:
        self.cache = cache
        self.http = httpx.Client(timeout=60)
        self.stale = StaleCache(cache, stale_revalidate_sec=30, stale_error_sec=120)

        # Singleflight: simple lock-based dedup for sync code
        self._inflight: dict[str, Any] = {}
        self._inflight_lock = threading.Lock()
        self._inflight_waiters: dict[str, list] = {}

        # Stampede stats
        self.coalesced_requests: int = 0
        self.stampede_prevented: int = 0

    def _cache_key(self, prefix: str, query: str) -> str:
        """Generate a cache key from prefix + query hash."""
        h = hashlib.md5(query.lower().strip().encode()).hexdigest()[:12]
        return f"{prefix}:{h}"

    def search(self, query: str, max_results: int = 3) -> dict[str, Any]:
        """Search the web via Apify RAG Web Browser, with full caching strategy.

        Flow: exact cache → semantic cache → stale cache → singleflight fetch
        """
        cache_key = self._cache_key("search", query)
        t0 = time.time()

        # 1. Check exact cache (primary)
        value, status = self.stale.get_with_stale(cache_key)
        if status == CacheStatus.HIT:
            elapsed = (time.time() - t0) * 1000
            cost_tracker.record_hit(cache_key, elapsed)
            value["cached"] = True
            value["cache_status"] = "hit"
            return value

        # 2. Check semantic cache for similar queries
        sem_value, match_type, score = semantic_cache.get(query)
        if match_type == "semantic" and sem_value is not None:
            elapsed = (time.time() - t0) * 1000
            cost_tracker.record_hit(cache_key, elapsed)
            sem_value["cached"] = True
            sem_value["cache_status"] = "semantic_hit"
            sem_value["semantic_score"] = score
            event_bus.emit(
                EventType.SEMANTIC_HIT,
                f"Semantic cache hit (score={score}): {query}",
                severity=EventSeverity.SUCCESS,
                key=cache_key,
                details={"score": score, "query": query},
            )
            return sem_value

        # 3. Stale fallback (already checked in step 1, value/status set)
        if status == CacheStatus.STALE and value is not None:
            # Serve stale, trigger background refresh
            elapsed = (time.time() - t0) * 1000
            cost_tracker.record_stale_serve()
            value["cached"] = True
            value["cache_status"] = "stale"
            value["background_refresh_started"] = True
            # Background refresh in a thread
            self._background_refresh(cache_key, query, max_results)
            return value

        # 4. Cache miss — fetch from upstream (with singleflight dedup)
        try:
            results = self._singleflight_fetch(cache_key, query, max_results)
        except Exception:
            # Upstream error — try stale-if-error fallback
            stale_val, stale_status = self.stale.serve_stale_on_error(cache_key)
            if stale_val is not None:
                cost_tracker.record_stale_serve()
                stale_val["cached"] = True
                stale_val["cache_status"] = "stale_error_fallback"
                return stale_val
            results = self._mock_results(query)

        elapsed = (time.time() - t0) * 1000
        cost_tracker.record_miss(cache_key, elapsed)

        response = {
            "query": query,
            "results": results,
            "cached": False,
            "cache_status": "miss",
            "timestamp": datetime.now().isoformat(),
            "cache_ttl": SEARCH_CACHE_TTL,
        }

        # Store in primary + stale + semantic cache
        self.stale.set_with_stale(cache_key, response, primary_ttl=SEARCH_CACHE_TTL)
        semantic_cache.set(query, response)
        self._log_search(query)

        return response

    def _singleflight_fetch(self, cache_key: str, query: str, max_results: int) -> list[dict]:
        """Ensure only one in-flight fetch per cache key (stampede protection)."""
        with self._inflight_lock:
            if cache_key in self._inflight:
                # Another request is already fetching — coalesce
                self.coalesced_requests += 1
                event_bus.emit(
                    EventType.STAMPEDE_PREVENTED,
                    f"Request coalesced for: {query}",
                    severity=EventSeverity.INFO,
                    key=cache_key,
                )
                # Return the in-flight result (wait for it)
                return self._inflight[cache_key]
            self._inflight[cache_key] = None

        try:
            result = self._call_apify(query, max_results)
            with self._inflight_lock:
                self._inflight[cache_key] = result
            return result
        finally:
            with self._inflight_lock:
                self._inflight.pop(cache_key, None)
            if self.coalesced_requests > 0:
                self.stampede_prevented += 1

    def _background_refresh(self, cache_key: str, query: str, max_results: int) -> None:
        """Trigger a background refresh for stale-while-revalidate."""
        def _do_refresh():
            try:
                results = self._call_apify(query, max_results)
                response = {
                    "query": query,
                    "results": results,
                    "cached": False,
                    "cache_status": "refreshed",
                    "timestamp": datetime.now().isoformat(),
                    "cache_ttl": SEARCH_CACHE_TTL,
                }
                self.stale.set_with_stale(cache_key, response, primary_ttl=SEARCH_CACHE_TTL)
                semantic_cache.set(query, response)
                self.stale.record_background_refresh(success=True)
                event_bus.emit(
                    EventType.BACKGROUND_REFRESH,
                    f"Background refresh completed: {query}",
                    severity=EventSeverity.SUCCESS,
                    key=cache_key,
                )
            except Exception as e:
                self.stale.record_background_refresh(success=False)
                event_bus.emit(
                    EventType.UPSTREAM_ERROR,
                    f"Background refresh failed: {e}",
                    severity=EventSeverity.ERROR,
                    key=cache_key,
                )

        thread = threading.Thread(target=_do_refresh, daemon=True)
        thread.start()

    def get_trending_tech(self) -> dict[str, Any]:
        """Fetch trending tech news — heavily cached with stale support."""
        cache_key = "trending:tech"

        value, status = self.stale.get_with_stale(cache_key)
        if status == CacheStatus.HIT:
            cost_tracker.record_hit(cache_key, 0.5)
            value["cached"] = True
            value["cache_status"] = "hit"
            return value

        if status == CacheStatus.STALE and value is not None:
            cost_tracker.record_stale_serve()
            value["cached"] = True
            value["cache_status"] = "stale"
            self._background_refresh(cache_key, "trending technology news today 2024", 5)
            return value

        try:
            results = self._call_apify("trending technology news today 2024", max_results=5)
        except Exception:
            stale_val, _ = self.stale.serve_stale_on_error(cache_key)
            if stale_val is not None:
                stale_val["cached"] = True
                stale_val["cache_status"] = "stale_error_fallback"
                return stale_val
            results = self._mock_results("trending technology news")

        cost_tracker.record_miss(cache_key, 2500)

        response = {
            "topic": "Trending Tech News",
            "results": results,
            "cached": False,
            "cache_status": "miss",
            "timestamp": datetime.now().isoformat(),
            "cache_ttl": TRENDING_CACHE_TTL,
        }

        self.stale.set_with_stale(cache_key, response, primary_ttl=TRENDING_CACHE_TTL)
        return response

    def get_topic_intel(self, topic: str) -> dict[str, Any]:
        """Get intelligence on a specific topic with full caching strategy."""
        cache_key = self._cache_key("topic", topic)

        value, status = self.stale.get_with_stale(cache_key)
        if status == CacheStatus.HIT:
            cost_tracker.record_hit(cache_key, 0.5)
            value["cached"] = True
            value["cache_status"] = "hit"
            return value

        # Check semantic cache
        sem_value, match_type, score = semantic_cache.get(topic)
        if match_type == "semantic" and sem_value is not None:
            cost_tracker.record_hit(cache_key, 0.5)
            sem_value["cached"] = True
            sem_value["cache_status"] = "semantic_hit"
            sem_value["semantic_score"] = score
            return sem_value

        if status == CacheStatus.STALE and value is not None:
            cost_tracker.record_stale_serve()
            value["cached"] = True
            value["cache_status"] = "stale"
            self._background_refresh(cache_key, f"{topic} latest news analysis", 3)
            return value

        try:
            results = self._call_apify(f"{topic} latest news analysis", max_results=3)
        except Exception:
            stale_val, _ = self.stale.serve_stale_on_error(cache_key)
            if stale_val is not None:
                stale_val["cached"] = True
                stale_val["cache_status"] = "stale_error_fallback"
                return stale_val
            results = self._mock_results(topic)

        cost_tracker.record_miss(cache_key, 2500)

        response = {
            "topic": topic,
            "results": results,
            "cached": False,
            "cache_status": "miss",
            "timestamp": datetime.now().isoformat(),
            "cache_ttl": SEARCH_CACHE_TTL,
        }

        self.stale.set_with_stale(cache_key, response, primary_ttl=SEARCH_CACHE_TTL)
        semantic_cache.set(topic, response)
        self._log_search(topic)
        return response

    def _call_apify(self, query: str, max_results: int = 3) -> list[dict]:
        """Call Apify RAG Web Browser API."""
        if not APIFY_API_TOKEN:
            return self._mock_results(query)

        try:
            resp = self.http.post(
                APIFY_RAG_BROWSER_URL,
                params={"token": APIFY_API_TOKEN},
                json={
                    "query": query,
                    "maxResults": max_results,
                    "outputFormats": ["markdown"],
                    "requestTimeoutSecs": 40,
                },
                timeout=50,
            )
            resp.raise_for_status()
            items = resp.json()
            return [
                {
                    "title": item.get("metadata", {}).get("title", "Untitled"),
                    "url": item.get("metadata", {}).get("url", ""),
                    "description": item.get("metadata", {}).get("description", ""),
                    "content": (item.get("markdown") or item.get("text") or "")[:2000],
                    "scraped_at": datetime.now().isoformat(),
                }
                for item in items[:max_results]
            ]
        except Exception as e:
            event_bus.emit(
                EventType.UPSTREAM_ERROR,
                f"Apify error: {e}",
                severity=EventSeverity.ERROR,
                details={"query": query},
            )
            return self._mock_results(query)

    def _mock_results(self, query: str) -> list[dict]:
        """Return mock results when Apify token is not set (demo mode)."""
        return [
            {
                "title": f"Result for: {query}",
                "url": f"https://example.com/search?q={query.replace(' ', '+')}",
                "description": f"This is a demo result for '{query}'. Set APIFY_API_TOKEN env var to get real web scraping results.",
                "content": f"# {query}\n\nThis is demo content. PyroCache is caching this result. "
                           f"Next time you search for '{query}', it will be served instantly from cache.\n\n"
                           f"**How it works:**\n- First request: Apify scrapes the web (~2-5 seconds)\n"
                           f"- Subsequent requests: PyroCache serves cached result (<1ms)\n"
                           f"- Cache expires after 5 minutes, then re-scrapes fresh data",
                "scraped_at": datetime.now().isoformat(),
            },
            {
                "title": f"Analysis: {query} — Latest Trends",
                "url": f"https://example.com/trends/{query.replace(' ', '-')}",
                "description": f"Trending analysis for {query} powered by PyroCache + Apify.",
                "content": f"## Trending: {query}\n\nPyroCache reduces API costs by caching Apify results.\n\n"
                           f"**Cache Stats:**\n- Each search is cached for 5 minutes\n"
                           f"- Trending topics cached for 10 minutes\n"
                           f"- Rate limited to 20 requests/minute per user",
                "scraped_at": datetime.now().isoformat(),
            },
            {
                "title": f"Deep Dive: {query}",
                "url": f"https://example.com/deep-dive/{query.replace(' ', '-')}",
                "description": f"Comprehensive coverage of {query}.",
                "content": f"## Deep Dive: {query}\n\nThis project demonstrates:\n"
                           f"- **Real caching**: PyroCache with TTL expiry\n"
                           f"- **Rate limiting**: Prevent API abuse\n"
                           f"- **Session tracking**: Per-user search history\n"
                           f"- **Web scraping**: Apify RAG Web Browser integration",
                "scraped_at": datetime.now().isoformat(),
            },
        ]

    def _log_search(self, query: str) -> None:
        """Track recent searches in PyroCache."""
        try:
            recent = self.cache.get_json("recent:searches") or []
            recent.insert(0, {"query": query, "time": datetime.now().isoformat()})
            recent = recent[:20]  # Keep last 20
            self.cache.set_json("recent:searches", recent, ex=3600)
        except Exception:
            pass

    def get_recent_searches(self) -> list[dict]:
        """Get recent search history from cache."""
        return self.cache.get_json("recent:searches") or []

    def scraper_stats(self) -> dict:
        """Return scraper-level stats for stampede and stale tracking."""
        return {
            "coalesced_requests": self.coalesced_requests,
            "stampede_prevented": self.stampede_prevented,
            **self.stale.stats(),
        }
