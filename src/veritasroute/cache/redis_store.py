"""Production Redis/Valkey CacheStore with O(1) reverse doc_id invalidation sets."""

import json
from typing import Any

from redis.asyncio import Redis

from veritasroute.cache.embedder import cosine_similarity
from veritasroute.domain.models import CacheEntry, CacheStatus, ShadowComparison, TraceSpan


class RedisCacheStore:
    """Async Redis-backed grounded cache store for containerized production deployments."""

    def __init__(self, redis_url: str = "redis://localhost:6379/0", client: Any | None = None) -> None:
        self._redis: Any = client if client is not None else Redis.from_url(redis_url, decode_responses=True)

    @staticmethod
    def _entry_key(entry_id: str) -> str:
        return f"vr:entry:{entry_id}"

    @staticmethod
    def _domain_entries_key(tenant_id: str, domain: str) -> str:
        return f"vr:domain_entries:{tenant_id}:{domain}"

    @staticmethod
    def _reverse_key(tenant_id: str, doc_id: str) -> str:
        return f"vr:rev:{tenant_id}:{doc_id}"

    @staticmethod
    def _doc_ver_key(tenant_id: str, doc_id: str) -> str:
        return f"vr:docver:{tenant_id}:{doc_id}"

    @staticmethod
    def _domain_cfg_key(tenant_id: str, domain: str) -> str:
        return f"vr:domain_cfg:{tenant_id}:{domain}"

    async def ping(self) -> bool:
        return bool(await self._redis.ping())

    async def store_entry(self, entry: CacheEntry) -> None:
        await self._redis.set(self._entry_key(entry.entry_id), entry.model_dump_json())
        await self._redis.sadd(self._domain_entries_key(entry.tenant_id, entry.domain), entry.entry_id)
        for doc_id in {src.doc_id for src in entry.cited_sources}:
            await self._redis.sadd(self._reverse_key(entry.tenant_id, doc_id), entry.entry_id)

    async def search_candidates(
        self,
        tenant_id: str,
        domain: str,
        query_embedding: list[float],
        top_k: int = 5,
        include_invalidated: bool = False,
    ) -> list[tuple[CacheEntry, float]]:
        entry_ids = await self._redis.smembers(self._domain_entries_key(tenant_id, domain))
        if not entry_ids:
            return []

        raw_entries = await self._redis.mget([self._entry_key(eid) for eid in entry_ids])
        scored: list[tuple[CacheEntry, float]] = []
        for raw in raw_entries:
            if not raw:
                continue
            entry = CacheEntry.model_validate_json(raw)
            if not include_invalidated and entry.status != CacheStatus.ACTIVE:
                continue
            sim = cosine_similarity(query_embedding, entry.query_embedding)
            scored.append((entry, sim))

        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]

    async def invalidate_by_doc(self, tenant_id: str, doc_id: str) -> list[str]:
        rev_key = self._reverse_key(tenant_id, doc_id)
        entry_ids = list(await self._redis.smembers(rev_key))
        if not entry_ids:
            return []

        invalidated: list[str] = []
        for eid in entry_ids:
            raw = await self._redis.get(self._entry_key(eid))
            if not raw:
                continue
            entry = CacheEntry.model_validate_json(raw)
            entry.status = CacheStatus.INVALIDATED
            await self._redis.set(self._entry_key(eid), entry.model_dump_json())
            invalidated.append(eid)
        return invalidated

    async def increment_hit(self, entry_id: str) -> None:
        raw = await self._redis.get(self._entry_key(entry_id))
        if not raw:
            return
        entry = CacheEntry.model_validate_json(raw)
        entry.hit_count += 1
        await self._redis.set(self._entry_key(entry_id), entry.model_dump_json())

    async def get_doc_version(self, tenant_id: str, doc_id: str) -> str | None:
        val = await self._redis.get(self._doc_ver_key(tenant_id, doc_id))
        return str(val) if val is not None else None

    async def set_doc_version(self, tenant_id: str, doc_id: str, version_hash: str) -> None:
        await self._redis.set(self._doc_ver_key(tenant_id, doc_id), version_hash)

    async def register_domain(
        self,
        tenant_id: str,
        domain: str,
        strict_webhook_versioned: bool,
        domain_version_stamp: str,
    ) -> None:
        payload = json.dumps(
            {
                "strict_webhook_versioned": strict_webhook_versioned,
                "domain_version_stamp": domain_version_stamp,
            }
        )
        await self._redis.set(self._domain_cfg_key(tenant_id, domain), payload)

    async def get_domain_config(self, tenant_id: str, domain: str) -> tuple[bool, str]:
        raw = await self._redis.get(self._domain_cfg_key(tenant_id, domain))
        if not raw:
            return False, ""
        data = json.loads(raw)
        return bool(data.get("strict_webhook_versioned", False)), str(data.get("domain_version_stamp", ""))

    async def log_trace(self, span: TraceSpan) -> None:
        key = f"vr:traces:{span.tenant_id}"
        await self._redis.lpush(key, span.model_dump_json())
        await self._redis.ltrim(key, 0, 999)

    async def log_shadow(self, comparison: ShadowComparison) -> None:
        key = f"vr:shadows:{comparison.tenant_id}"
        await self._redis.lpush(key, comparison.model_dump_json())
        await self._redis.ltrim(key, 0, 999)

    async def list_shadows(
        self, tenant_id: str = "default", limit: int = 200
    ) -> list[ShadowComparison]:
        items = await self._redis.lrange(f"vr:shadows:{tenant_id}", 0, limit - 1)
        return [ShadowComparison.model_validate_json(item) for item in items]

    async def list_traces(self, tenant_id: str = "default", limit: int = 200) -> list[TraceSpan]:
        items = await self._redis.lrange(f"vr:traces:{tenant_id}", 0, limit - 1)
        return [TraceSpan.model_validate_json(item) for item in items]

    async def clear_all(self) -> None:
        await self._redis.flushdb()
