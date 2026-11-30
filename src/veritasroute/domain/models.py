"""Core Pydantic models for VeritasRoute control plane."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class CacheStatus(StrEnum):
    """Lifecycle state of a grounded cache entry."""

    ACTIVE = "active"
    INVALIDATED = "invalidated"


class RouteType(StrEnum):
    """Execution lane selected by the hybrid router."""

    PRE_CACHE = "pre_cache"
    POST_GROUNDED_CACHE = "post_grounded_cache"
    CAG_LANE = "cag_lane"
    RAG_LANE = "rag_lane"


class SourceRef(BaseModel):
    """Exact provenance of one chunk cited by a cached answer."""

    doc_id: str
    version_hash: str
    chunk_id: str
    chunk_hash: str = ""


class RetrievedChunk(BaseModel):
    """Normalized chunk returned by any RetrieverAdapter."""

    chunk_id: str
    doc_id: str
    version_hash: str
    acl_tokens: list[str]
    text: str
    score: float = 0.0


class UserContext(BaseModel):
    """Authenticated caller identity and permission tokens."""

    user_id: str
    acl_tokens: set[str] = Field(default_factory=set)
    tenant_id: str = "default"


class CacheEntry(BaseModel):
    """Grounded answer cache entry with provenance and ACL constraints."""

    entry_id: str
    tenant_id: str = "default"
    domain: str = "general"
    canonical_query: str
    query_embedding: list[float]
    answer_text: str
    cited_sources: list[SourceRef]
    required_acl_tokens: list[list[str]]
    status: CacheStatus = CacheStatus.ACTIVE
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    hit_count: int = 0


class GateThresholds(BaseModel):
    """Thresholds controlling the 4-gate grounded validator."""

    query_sim: float = 0.82
    evidence_overlap: float = 0.50
    fresh_support: float = 0.35


class GateCheckResult(BaseModel):
    """Outcome of an individual validation gate."""

    passed: bool
    score: float = 0.0
    detail: str = ""


class GateReport(BaseModel):
    """Complete audit report across all 4 grounded cache gates plus ACL security."""

    passed: bool
    gate_query_sim: GateCheckResult
    gate_source_version: GateCheckResult
    gate_acl: GateCheckResult
    gate_evidence_overlap: GateCheckResult
    gate_fresh_support: GateCheckResult
    fail_reason: str | None = None


class ReferentResolution(BaseModel):
    """Output of the multi-turn referent & cache-eligibility gate."""

    original_query: str
    canonical_query: str
    was_rewritten: bool = False
    cache_eligible: bool = True
    reason: str = "standalone_query"


class RouteDecision(BaseModel):
    """Router decision with domain volatility classification."""

    route: RouteType
    domain: str
    strict_webhook_versioned: bool = False
    reason: str


class TraceSpan(BaseModel):
    """Per-request observability trace record."""

    request_id: str
    tenant_id: str
    domain: str
    route_taken: RouteType
    cache_hit: bool
    latency_ms: float
    estimated_tokens_saved: int = 0
    cited_doc_ids: list[str] = Field(default_factory=list)
    gate_report: GateReport | None = None
    cag_prefix_key: str | None = None
    cag_fallback_triggered: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CagPack(BaseModel):
    """Deterministic, ACL-uniform preloaded context block for the CAG KV-cache lane."""

    domain: str
    tenant_id: str = "default"
    pack_hash: str
    prefix_key: str
    prefix_text: str
    doc_ids: list[str]
    doc_versions: dict[str, str]
    required_acl_tokens: list[list[str]]
    token_estimate: int
    dirty: bool = False


class ShadowComparison(BaseModel):
    """Counterfactual comparison between a naive semantic cache and VeritasRoute."""

    request_id: str
    tenant_id: str = "default"
    query: str
    naive_would_hit: bool
    naive_is_unsafe: bool
    naive_unsafe_reason: str | None = None
    grounded_would_hit: bool
    grounded_is_unsafe: bool
    gate_report: GateReport | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ChatMessage(BaseModel):
    """Single conversation turn."""

    role: str
    content: str


class QueryRequest(BaseModel):
    """API payload for `/v1/query`."""

    query: str
    domain: str = "general"
    history: list[ChatMessage] = Field(default_factory=list)
    user_id: str = "demo-user"
    acl_tokens: list[str] = Field(default_factory=lambda: ["public"])
    tenant_id: str = "default"
    shadow_mode: bool | None = None
    compare_naive: bool = True
    enable_cag: bool = False


class NaiveCacheComparison(BaseModel):
    """Side-by-side counterfactual result showing what a naive semantic cache would do."""

    would_hit: bool
    candidate_answer: str | None = None
    query_similarity: float = 0.0
    is_stale_or_unsafe: bool = False
    unsafe_reason: str | None = None


class QueryResponse(BaseModel):
    """Structured response returned by `/v1/query`."""

    request_id: str
    answer: str
    canonical_query: str
    was_rewritten: bool
    cache_eligible: bool
    route_taken: RouteType
    cache_hit: bool
    latency_ms: float
    cited_sources: list[SourceRef]
    gate_report: GateReport | None = None
    naive_comparison: NaiveCacheComparison | None = None
    cag_prefix_key: str | None = None
    cag_fallback_triggered: bool = False


class DocUpdateEvent(BaseModel):
    """Webhook event signalling a document edit or ACL change."""

    doc_id: str
    new_version: str | None = None
    new_text: str | None = None
    new_acl_tokens: list[str] | None = None
    tenant_id: str = "default"
