"""Semantic cache — similarity-based lookup for AI/search queries."""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections import defaultdict
from typing import Any


class SemanticCache:
    """In-memory semantic cache using TF-IDF cosine similarity.

    Provides approximate matching for similar queries without requiring
    external embedding APIs. For production, swap _compute_similarity()
    with a proper embedding model (e.g., sentence-transformers).
    """

    def __init__(
        self,
        similarity_threshold: float = 0.75,
        max_entries: int = 1000,
        namespace: str = "default",
    ) -> None:
        self.threshold = similarity_threshold
        self.max_entries = max_entries
        self.namespace = namespace

        # Stores: normalized_query -> {value, raw_query, timestamp, tokens}
        self._entries: dict[str, dict] = {}
        self._token_idf: dict[str, float] = {}
        self._doc_count: int = 0

        # Stats
        self.semantic_hits: int = 0
        self.semantic_misses: int = 0
        self.exact_hits: int = 0
        self.false_rejects: int = 0  # Would need manual labeling in practice

    def get(self, query: str) -> tuple[Any | None, str, float]:
        """Look up a query, returning (value, match_type, similarity_score).

        match_type: 'exact', 'semantic', or 'miss'
        """
        normalized = self._normalize(query)

        # 1. Exact match first
        if normalized in self._entries:
            self.exact_hits += 1
            entry = self._entries[normalized]
            return entry["value"], "exact", 1.0

        # 2. Semantic search — find most similar cached query
        query_tokens = self._tokenize(normalized)
        query_vec = self._tfidf_vector(query_tokens)

        best_score = 0.0
        best_key = None

        for key, entry in self._entries.items():
            cached_vec = self._tfidf_vector(entry["tokens"])
            sim = self._cosine_similarity(query_vec, cached_vec)
            if sim > best_score:
                best_score = sim
                best_key = key

        if best_score >= self.threshold and best_key:
            self.semantic_hits += 1
            entry = self._entries[best_key]
            return entry["value"], "semantic", round(best_score, 3)

        self.semantic_misses += 1
        return None, "miss", best_score

    def set(self, query: str, value: Any) -> None:
        """Store a query-value pair in the semantic cache."""
        normalized = self._normalize(query)
        tokens = self._tokenize(normalized)

        # Evict oldest if at capacity
        if len(self._entries) >= self.max_entries and normalized not in self._entries:
            oldest_key = min(self._entries, key=lambda k: self._entries[k]["timestamp"])
            del self._entries[oldest_key]

        self._entries[normalized] = {
            "value": value,
            "raw_query": query,
            "tokens": tokens,
            "timestamp": time.time(),
        }

        # Update IDF
        self._doc_count = len(self._entries)
        self._rebuild_idf()

    def _normalize(self, text: str) -> str:
        """Lowercase, strip extra whitespace, remove punctuation."""
        text = text.lower().strip()
        text = re.sub(r'[^\w\s]', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def _tokenize(self, text: str) -> list[str]:
        """Split into tokens, filtering stop words."""
        stop_words = {
            'a', 'an', 'the', 'is', 'it', 'in', 'on', 'at', 'to', 'for',
            'of', 'and', 'or', 'but', 'not', 'with', 'by', 'from', 'as',
            'this', 'that', 'what', 'how', 'why', 'when', 'where', 'which',
            'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has',
            'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should',
            'may', 'might', 'can', 'shall', 'about', 'into', 'through',
        }
        tokens = text.split()
        return [t for t in tokens if t not in stop_words and len(t) > 1]

    def _tfidf_vector(self, tokens: list[str]) -> dict[str, float]:
        """Compute TF-IDF vector for a token list."""
        tf: dict[str, float] = defaultdict(float)
        for t in tokens:
            tf[t] += 1.0
        # Normalize TF
        max_tf = max(tf.values()) if tf else 1.0
        return {
            t: (freq / max_tf) * self._token_idf.get(t, 1.0)
            for t, freq in tf.items()
        }

    def _cosine_similarity(self, vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
        """Compute cosine similarity between two sparse vectors."""
        if not vec_a or not vec_b:
            return 0.0

        common_keys = set(vec_a.keys()) & set(vec_b.keys())
        if not common_keys:
            return 0.0

        dot = sum(vec_a[k] * vec_b[k] for k in common_keys)
        mag_a = math.sqrt(sum(v * v for v in vec_a.values()))
        mag_b = math.sqrt(sum(v * v for v in vec_b.values()))

        if mag_a == 0 or mag_b == 0:
            return 0.0
        return dot / (mag_a * mag_b)

    def _rebuild_idf(self) -> None:
        """Rebuild IDF scores from all stored entries."""
        doc_freq: dict[str, int] = defaultdict(int)
        for entry in self._entries.values():
            seen = set(entry["tokens"])
            for token in seen:
                doc_freq[token] += 1

        n = max(self._doc_count, 1)
        self._token_idf = {
            token: math.log((n + 1) / (freq + 1)) + 1
            for token, freq in doc_freq.items()
        }

    def stats(self) -> dict:
        total = self.semantic_hits + self.exact_hits + self.semantic_misses
        reuse_rate = (self.semantic_hits / total * 100) if total > 0 else 0
        return {
            "semantic_hits": self.semantic_hits,
            "exact_hits": self.exact_hits,
            "semantic_misses": self.semantic_misses,
            "semantic_reuse_rate": round(reuse_rate, 1),
            "cached_queries": len(self._entries),
            "similarity_threshold": self.threshold,
        }


# Global singleton
semantic_cache = SemanticCache()
