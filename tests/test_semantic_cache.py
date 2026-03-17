"""Tests for the semantic cache (TF-IDF similarity matching)."""

import pytest
from pyrocache.semantic_cache import SemanticCache


@pytest.fixture
def sem():
    return SemanticCache(similarity_threshold=0.6, max_entries=100)


class TestSemanticCache:

    def test_exact_match(self, sem):
        sem.set("python programming", {"data": "python"})
        val, mtype, score = sem.get("python programming")
        assert mtype == "exact"
        assert score == 1.0
        assert val["data"] == "python"

    def test_semantic_match_similar_query(self, sem):
        sem.set("python programming tutorials", {"data": "python tutorials"})
        val, mtype, score = sem.get("python programming guide")
        # "tutorials" vs "guide" differ but "python programming" matches
        assert mtype in ("semantic", "exact")
        assert score >= 0.5

    def test_miss_for_unrelated_query(self, sem):
        sem.set("python programming", {"data": "python"})
        val, mtype, score = sem.get("quantum physics experiments")
        assert mtype == "miss"
        assert val is None

    def test_stats_tracking(self, sem):
        sem.set("test query", {"x": 1})
        sem.get("test query")  # exact
        sem.get("completely different thing")  # miss
        s = sem.stats()
        assert s["exact_hits"] == 1
        assert s["semantic_misses"] >= 1
        assert s["cached_queries"] == 1

    def test_capacity_eviction(self):
        sem = SemanticCache(max_entries=3)
        sem.set("query1", {"d": 1})
        sem.set("query2", {"d": 2})
        sem.set("query3", {"d": 3})
        sem.set("query4", {"d": 4})  # should evict oldest
        assert sem.stats()["cached_queries"] == 3

    def test_normalize_strips_punctuation(self, sem):
        sem.set("python, programming!", {"d": 1})
        val, mtype, _ = sem.get("python programming")
        assert mtype == "exact"

    def test_normalize_handles_extra_spaces(self, sem):
        sem.set("  python   programming  ", {"d": 1})
        val, mtype, _ = sem.get("python programming")
        assert mtype == "exact"

    def test_threshold_enforcement(self):
        """With high threshold, loosely similar queries should miss."""
        sem = SemanticCache(similarity_threshold=0.99)
        sem.set("machine learning algorithms", {"d": 1})
        val, mtype, score = sem.get("deep learning neural networks")
        assert mtype == "miss"

    def test_overwrite_existing(self, sem):
        sem.set("test", {"v": 1})
        sem.set("test", {"v": 2})
        val, _, _ = sem.get("test")
        assert val["v"] == 2
        assert sem.stats()["cached_queries"] == 1

    def test_cosine_similarity_identical(self, sem):
        vec = {"a": 1.0, "b": 2.0}
        assert sem._cosine_similarity(vec, vec) == pytest.approx(1.0, abs=0.01)

    def test_cosine_similarity_orthogonal(self, sem):
        vec_a = {"a": 1.0}
        vec_b = {"b": 1.0}
        assert sem._cosine_similarity(vec_a, vec_b) == 0.0

    def test_cosine_similarity_empty(self, sem):
        assert sem._cosine_similarity({}, {"a": 1}) == 0.0
        assert sem._cosine_similarity({"a": 1}, {}) == 0.0
