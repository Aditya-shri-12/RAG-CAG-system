"""Cache layer exports."""

from veritasroute.cache.embedder import DeterministicEmbedder, cosine_similarity
from veritasroute.cache.interfaces import CacheStore
from veritasroute.cache.invalidator import DocInvalidator
from veritasroute.cache.redis_store import RedisCacheStore
from veritasroute.cache.sqlite_store import SQLiteCacheStore

__all__ = [
    "CacheStore",
    "DeterministicEmbedder",
    "DocInvalidator",
    "RedisCacheStore",
    "SQLiteCacheStore",
    "cosine_similarity",
]
