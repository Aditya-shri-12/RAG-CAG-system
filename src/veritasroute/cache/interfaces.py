"""Protocol definitions for CacheStore and VersionLedger persistence."""

from typing import Protocol

from veritasroute.domain.models import CacheEntry, ShadowComparison, TraceSpan


class CacheStore(Protocol):
    """Persistence contract for grounded cache entries, reverse doc index, and traces."""

    async def ping(self) -> bool: ...

    async def store_entry(self, entry: CacheEntry) -> None: ...

    async def search_candidates(
        self,
        tenant_id: str,
        domain: str,
        query_embedding: list[float],
        top_k: int = 5,
        include_invalidated: bool = False,
    ) -> list[tuple[CacheEntry, float]]: ...

    async def invalidate_by_doc(self, tenant_id: str, doc_id: str) -> list[str]: ...

    async def increment_hit(self, entry_id: str) -> None: ...

    async def get_doc_version(self, tenant_id: str, doc_id: str) -> str | None: ...

    async def set_doc_version(self, tenant_id: str, doc_id: str, version_hash: str) -> None: ...

    async def register_domain(
        self,
        tenant_id: str,
        domain: str,
        strict_webhook_versioned: bool,
        domain_version_stamp: str,
    ) -> None: ...

    async def get_domain_config(self, tenant_id: str, domain: str) -> tuple[bool, str]: ...

    async def log_trace(self, span: TraceSpan) -> None: ...

    async def log_shadow(self, comparison: ShadowComparison) -> None: ...

    async def list_shadows(self, tenant_id: str = "default", limit: int = 200) -> list[ShadowComparison]: ...

    async def list_traces(self, tenant_id: str = "default", limit: int = 200) -> list[TraceSpan]: ...

    async def clear_all(self) -> None: ...
