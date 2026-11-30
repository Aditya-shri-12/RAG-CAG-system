"""Built-in hybrid BM25 + dense reference RAG retriever for zero-infra demos & tests."""

import hashlib
import re

from pydantic import BaseModel, Field
from rank_bm25 import BM25Okapi

from veritasroute.cache.embedder import DeterministicEmbedder, cosine_similarity
from veritasroute.domain.acl import is_user_authorized
from veritasroute.domain.models import RetrievedChunk, UserContext

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class EnterpriseDocument(BaseModel):
    """Mutable source document in the local reference corpus."""

    doc_id: str
    title: str
    domain: str = "general"
    version_hash: str = "v1"
    acl_tokens: list[str] = Field(default_factory=lambda: ["public"])
    text: str


def default_sample_documents() -> list[EnterpriseDocument]:
    """Sample enterprise corpus demonstrating multi-doc, drift, and ACL scenarios."""
    return [
        EnterpriseDocument(
            doc_id="policy-refund",
            title="Enterprise Refund Policy",
            domain="general",
            version_hash="v1",
            acl_tokens=["public"],
            text=(
                "Enterprise Plan customers are eligible for a full refund within 14 days of "
                "annual billing. Starter Plan customers have a 7-day refund window. "
                "Refund requests must be submitted to billing@veritas.local."
            ),
        ),
        EnterpriseDocument(
            doc_id="policy-sla",
            title="Enterprise SLA & Support",
            domain="general",
            version_hash="v1",
            acl_tokens=["public"],
            text=(
                "Enterprise Plan guarantees a 99.95% uptime SLA with a 1-hour P1 incident "
                "response time and dedicated Slack support. Starter Plan guarantees 99.5% uptime."
            ),
        ),
        EnterpriseDocument(
            doc_id="eng-deploy",
            title="Production Deployment Standard",
            domain="engineering",
            version_hash="v1",
            acl_tokens=["public"],
            text=(
                "All production services must pass CI lint, type checks, automated USR safety "
                "gates, and /ready health checks before receiving live traffic."
            ),
        ),
        EnterpriseDocument(
            doc_id="sec-incident",
            title="Security Incident Runbook",
            domain="security",
            version_hash="v1",
            acl_tokens=["dept:sec", "role:admin"],
            text=(
                "Restricted Security Runbook: All P1 data breaches must be reported to the "
                "Security Officer within 30 minutes and compromised tokens rotated in Vault."
            ),
        ),
        EnterpriseDocument(
            doc_id="hr-comp",
            title="Executive Compensation Bands",
            domain="hr",
            version_hash="v1",
            acl_tokens=["dept:hr", "role:exec"],
            text=(
                "Confidential HR Band Guide: Staff Engineer base salary spans $185,000 to "
                "$220,000 with a 15% annual performance bonus target."
            ),
        ),
    ]


class LocalHybridRetriever:
    """In-process hybrid BM25 + cosine retriever with strict fail-closed ACL pre-filtering."""

    def __init__(
        self,
        documents: list[EnterpriseDocument] | None = None,
        embedder: DeterministicEmbedder | None = None,
    ) -> None:
        self.embedder = embedder or DeterministicEmbedder()
        self._docs: dict[str, EnterpriseDocument] = {}
        self._chunk_vecs: dict[str, list[float]] = {}
        for doc in documents if documents is not None else default_sample_documents():
            self.upsert_document(doc)

    @staticmethod
    def _chunk_id(doc: EnterpriseDocument) -> str:
        return f"{doc.doc_id}:{doc.version_hash}:0"

    def upsert_document(self, doc: EnterpriseDocument) -> EnterpriseDocument:
        """Insert or update a document, recomputing its chunk vector."""
        self._docs[doc.doc_id] = doc
        self._chunk_vecs[doc.doc_id] = self.embedder.embed(f"{doc.title} {doc.text}")
        return doc

    def list_documents(self) -> list[EnterpriseDocument]:
        """Return all documents currently indexed."""
        return list(self._docs.values())

    def get_document(self, doc_id: str) -> EnterpriseDocument | None:
        """Fetch a document by ID if present."""
        return self._docs.get(doc_id)

    def bump_document(
        self,
        doc_id: str,
        new_text: str | None = None,
        new_version: str | None = None,
        new_acl_tokens: list[str] | None = None,
    ) -> EnterpriseDocument | None:
        """Update document text/version/ACLs and return updated record."""
        existing = self._docs.get(doc_id)
        if existing is None:
            return None
        updated_text = new_text if new_text is not None else existing.text
        updated_acls = new_acl_tokens if new_acl_tokens is not None else existing.acl_tokens
        if new_version is not None:
            ver = new_version
        else:
            digest = hashlib.sha256(f"{updated_text}|{'|'.join(updated_acls)}".encode()).hexdigest()[:8]
            ver = f"v-{digest}"
        updated = existing.model_copy(
            update={
                "text": updated_text,
                "version_hash": ver,
                "acl_tokens": updated_acls,
            }
        )
        return self.upsert_document(updated)

    async def retrieve(
        self,
        query: str,
        user_ctx: UserContext,
        top_k: int = 4,
    ) -> list[RetrievedChunk]:
        """Pre-filter documents by caller ACLs, then rank via BM25 + dense similarity."""
        permitted_docs: list[EnterpriseDocument] = []
        for doc in self._docs.values():
            ok, _ = is_user_authorized(user_ctx, [doc.acl_tokens])
            if ok:
                permitted_docs.append(doc)

        if not permitted_docs:
            return []

        tokenized_corpus = [_TOKEN_RE.findall(f"{d.title} {d.text}".lower()) for d in permitted_docs]
        bm25 = BM25Okapi(tokenized_corpus)
        q_tokens = _TOKEN_RE.findall(query.lower())
        bm25_scores = bm25.get_scores(q_tokens) if q_tokens else [0.0] * len(permitted_docs)
        raw_bm25 = [max(0.0, float(s)) for s in bm25_scores]
        max_bm25 = max(raw_bm25, default=0.0)

        q_vec = self.embedder.embed(query)
        ranked: list[RetrievedChunk] = []
        for idx, doc in enumerate(permitted_docs):
            dense_score = cosine_similarity(q_vec, self._chunk_vecs[doc.doc_id])
            bm25_norm = (raw_bm25[idx] / max_bm25) if max_bm25 > 1e-9 else 0.0
            hybrid_score = round(0.55 * dense_score + 0.45 * bm25_norm, 4)
            ranked.append(
                RetrievedChunk(
                    chunk_id=self._chunk_id(doc),
                    doc_id=doc.doc_id,
                    version_hash=doc.version_hash,
                    acl_tokens=list(doc.acl_tokens),
                    text=doc.text,
                    score=hybrid_score,
                )
            )

        ranked.sort(key=lambda c: c.score, reverse=True)
        return ranked[:top_k]

    async def get_doc_versions(self, doc_ids: list[str]) -> dict[str, str]:
        """Return current version hashes for requested document IDs."""
        return {doc_id: self._docs[doc_id].version_hash for doc_id in doc_ids if doc_id in self._docs}
