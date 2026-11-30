"""Production Qdrant REST RetrieverAdapter with fail-closed ACL pre-filtering."""

from typing import Any

import httpx

from veritasroute.cache.embedder import DeterministicEmbedder
from veritasroute.domain.acl import is_user_authorized
from veritasroute.domain.models import RetrievedChunk, UserContext


class QdrantRetrieverAdapter:
    """Async Qdrant REST adapter implementing RetrieverAdapter using httpx.

    Enforces fail-closed ACL filtering both via Qdrant payload filters and locally on
    returned payloads so missing ACL metadata can never leak across tenants or roles.
    """

    def __init__(
        self,
        base_url: str = "http://localhost:6333",
        collection: str = "veritasroute_docs",
        api_key: str = "",
        embedder: DeterministicEmbedder | None = None,
        timeout_seconds: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.collection = collection
        self.api_key = api_key
        self.embedder = embedder or DeterministicEmbedder()
        self.timeout_seconds = timeout_seconds
        self._client = client

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["api-key"] = self.api_key
        return headers

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        if self._client is not None:
            resp = await self._client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            return dict(resp.json())
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            return dict(resp.json())

    async def retrieve(
        self,
        query: str,
        user_ctx: UserContext,
        top_k: int = 4,
    ) -> list[RetrievedChunk]:
        """Query Qdrant with mandatory tenant + ACL payload pre-filtering."""
        if not user_ctx.user_id.strip():
            return []

        allowed_acls = sorted({t.strip() for t in user_ctx.acl_tokens if t.strip()} | {"public"})
        q_vec = self.embedder.embed(query)
        body: dict[str, Any] = {
            "query": q_vec,
            "limit": top_k,
            "with_payload": True,
            "filter": {
                "must": [
                    {"key": "tenant_id", "match": {"value": user_ctx.tenant_id}},
                    {"key": "acl_tokens", "match": {"any": allowed_acls}},
                ]
            },
        }
        data = await self._post(f"/collections/{self.collection}/points/query", body)
        result = data.get("result", {})
        points = result.get("points", []) if isinstance(result, dict) else result

        chunks: list[RetrievedChunk] = []
        for pt in points:
            payload = pt.get("payload") or {}
            doc_id = str(payload.get("doc_id", "")).strip()
            version_hash = str(payload.get("version_hash", "")).strip()
            text = str(payload.get("text", "")).strip()
            acl_tokens = [str(tok) for tok in payload.get("acl_tokens", []) if str(tok).strip()]
            chunk_id = str(payload.get("chunk_id") or pt.get("id") or "").strip()

            if not doc_id or not version_hash or not text or not chunk_id:
                continue
            ok, _ = is_user_authorized(user_ctx, [acl_tokens])
            if not ok:
                continue

            chunks.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    doc_id=doc_id,
                    version_hash=version_hash,
                    acl_tokens=acl_tokens,
                    text=text,
                    score=float(pt.get("score", 0.0)),
                )
            )
        return chunks

    async def get_doc_versions(self, doc_ids: list[str]) -> dict[str, str]:
        """Fetch live ``version_hash`` values for ``doc_ids`` via Qdrant scroll."""
        unique_ids = sorted({d for d in doc_ids if d})
        if not unique_ids:
            return {}

        body: dict[str, Any] = {
            "filter": {"must": [{"key": "doc_id", "match": {"any": unique_ids}}]},
            "limit": max(len(unique_ids) * 4, 16),
            "with_payload": ["doc_id", "version_hash"],
            "with_vector": False,
        }
        data = await self._post(f"/collections/{self.collection}/points/scroll", body)
        result = data.get("result", {})
        points = result.get("points", []) if isinstance(result, dict) else (result if isinstance(result, list) else [])

        versions: dict[str, str] = {}
        for pt in points:
            payload = pt.get("payload") or {}
            doc_id = str(payload.get("doc_id", "")).strip()
            version_hash = str(payload.get("version_hash", "")).strip()
            if doc_id and version_hash:
                versions[doc_id] = version_hash
        return versions
