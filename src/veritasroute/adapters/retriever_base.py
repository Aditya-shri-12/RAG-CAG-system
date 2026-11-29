"""Protocol for pluggable RAG retrievers."""

from typing import Protocol

from veritasroute.domain.models import RetrievedChunk, UserContext


class RetrieverAdapter(Protocol):
    """Contract any external or built-in RAG retriever must satisfy."""

    async def retrieve(
        self,
        query: str,
        user_ctx: UserContext,
        top_k: int = 8,
    ) -> list[RetrievedChunk]: ...

    async def get_doc_versions(self, doc_ids: list[str]) -> dict[str, str]: ...
