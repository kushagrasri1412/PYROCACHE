"""Bloom filter implementation using hashlib (no external dependencies)."""

from __future__ import annotations

import hashlib


class BloomFilter:
    """Probabilistic set membership data structure.

    Uses double hashing with md5 and sha256 to generate multiple hash positions.
    """

    def __init__(self, size: int = 10000, num_hashes: int = 7) -> None:
        self._size = size
        self._num_hashes = num_hashes
        self._bit_array = bytearray(size)
        self._count = 0

    def _get_hashes(self, item: str) -> list[int]:
        """Generate hash positions using double hashing technique with hashlib."""
        encoded = item.encode("utf-8")
        h1 = int(hashlib.md5(encoded).hexdigest(), 16)
        h2 = int(hashlib.sha256(encoded).hexdigest(), 16)
        return [(h1 + i * h2) % self._size for i in range(self._num_hashes)]

    def add(self, item: str) -> None:
        """Add item to the filter."""
        for pos in self._get_hashes(item):
            self._bit_array[pos] = 1
        self._count += 1

    def exists(self, item: str) -> bool:
        """Check if item might exist (probabilistic). False means definitely not."""
        return all(self._bit_array[pos] for pos in self._get_hashes(item))

    @property
    def count(self) -> int:
        """Number of items added to the filter."""
        return self._count
