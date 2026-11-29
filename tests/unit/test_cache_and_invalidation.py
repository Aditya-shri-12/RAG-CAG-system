"""Unit tests for SQLiteCacheStore, RedisCacheStore, and O(1) reverse invalidation."""

import builtins
from collections import defaultdict

import pytest

from veritasroute.cache.embedder import DeterministicEmbedder
from veritasroute.cache.invalidator import DocInvalidator
from veritasroute.cache.redis_store import RedisCacheStore
from veritasroute.cache.sqlite_store import SQLiteCacheStore
from veritasroute.domain.models import CacheEntry, CacheStatus, SourceRef


class _FakeAsyncRedis:
    """Minimal async Redis test double verifying RedisCacheStore key/set contracts."""

    def __init__(self) -> None:
        self.kv: dict[str, str] = {}
        self.sets: dict[str, set[str]] = defaultdict(set)
        self.lists: dict[str, list[str]] = defaultdict(list)

    async def ping(self) -> bool:
        return True

    async def set(self, key: str, value: str) -> None:
        self.kv[key] = value

    async def get(self, key: str) -> str | None:
        return self.kv.get(key)

    async def mget(self, keys: list[str]) -> list[str | None]:
        return [self.kv.get(k) for k in keys]

    async def sadd(self, key: str, value: str) -> None:
        self.sets[key].add(value)

    async def smembers(self, key: str) -> builtins.set[str]:
        return set(self.sets.get(key, set()))

    async def lpush(self, key: str, value: str) -> None:
        self.lists[key].insert(0, value)

    async def ltrim(self, key: str, start: int, end: int) -> None:
        self.lists[key] = self.lists[key][start : end + 1]

    async def lrange(self, key: str, start: int, end: int) -> list[str]:
        return self.lists[key][start : end + 1]

    async def flushdb(self) -> None:
        self.kv.clear()
        self.sets.clear()
        self.lists.clear()


@pytest.mark.parametrize("backend", ["sqlite", "redis"])
async def test_reverse_invalidation_only_retires_affected_doc_entries(backend: str) -> None:
    store = SQLiteCacheStore(":memory:") if backend == "sqlite" else RedisCacheStore(client=_FakeAsyncRedis())
    emb = DeterministicEmbedder()
    invalidator = DocInvalidator(store)

    e1 = CacheEntry(
        entry_id="entry-refund",
        canonical_query="Enterprise refund window",
        query_embedding=emb.embed("Enterprise refund window"),
        answer_text="14 days",
        cited_sources=[SourceRef(doc_id="policy-refund", version_hash="v1", chunk_id="c1")],
        required_acl_tokens=[["public"]],
    )
    e2 = CacheEntry(
        entry_id="entry-sla",
        canonical_query="Enterprise uptime SLA",
        query_embedding=emb.embed("Enterprise uptime SLA"),
        answer_text="99.95% uptime",
        cited_sources=[SourceRef(doc_id="policy-sla", version_hash="v1", chunk_id="c2")],
        required_acl_tokens=[["public"]],
    )

    await store.store_entry(e1)
    await store.store_entry(e2)

    res = await invalidator.handle_doc_update(doc_id="policy-refund", new_version="v2")
    assert res.invalidated_entry_ids == ["entry-refund"]
    assert await store.get_doc_version("default", "policy-refund") == "v2"

    active_refund = await store.search_candidates(
        "default", "general", emb.embed("Enterprise refund window"), include_invalidated=False
    )
    assert [e.entry_id for e, _ in active_refund] == ["entry-sla"]

    all_refund = await store.search_candidates(
        "default", "general", emb.embed("Enterprise refund window"), include_invalidated=True
    )
    statuses = {e.entry_id: e.status for e, _ in all_refund}
    assert statuses["entry-refund"] == CacheStatus.INVALIDATED
    assert statuses["entry-sla"] == CacheStatus.ACTIVE
