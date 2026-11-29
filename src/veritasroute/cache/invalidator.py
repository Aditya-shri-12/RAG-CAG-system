"""Reverse dependency document invalidation handler."""

from dataclasses import dataclass

from veritasroute.cache.interfaces import CacheStore


@dataclass(frozen=True)
class InvalidationResult:
    """Summary returned when a source document updates or revokes ACLs."""

    doc_id: str
    new_version: str
    invalidated_entry_ids: list[str]


class DocInvalidator:
    """Propagates source-document edits and ACL revocations to dependent cache entries."""

    def __init__(self, store: CacheStore) -> None:
        self.store = store

    async def handle_doc_update(
        self,
        doc_id: str,
        new_version: str,
        tenant_id: str = "default",
    ) -> InvalidationResult:
        """Update live VersionLedger and invalidate only entries citing ``doc_id``."""
        await self.store.set_doc_version(tenant_id, doc_id, new_version)
        invalidated = await self.store.invalidate_by_doc(tenant_id, doc_id)
        return InvalidationResult(
            doc_id=doc_id,
            new_version=new_version,
            invalidated_entry_ids=invalidated,
        )
