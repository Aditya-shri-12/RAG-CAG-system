# System Architecture (`VeritasRoute`)

This architecture separates **control-plane decisions** (routing, caching, invalidation, ACL enforcement, evals) from **infrastructure backends** (vector DBs, KV stores, LLM servers) via strict Python interfaces. That keeps the core fast, testable offline on a 6 GB laptop, and scalable on a Linux GPU cluster.

---

## 1. High-Level Component Architecture

```mermaid
flowchart TB
    CLIENT["Client App / OpenAI SDK / RAG UI"] --> API["L0: FastAPI Proxy + Telemetry Span Middleware"]

    subgraph CP ["VeritasRoute Control Plane"]
        API --> REF["Multi-Turn Referent Gate"]
        REF --> RTR["L1: Hybrid Router (Domain + Volatility + Uncertainty)"]
        RTR --> CAG["CAG Prefix Compiler & Dispatcher (M2)"]
        RTR --> CACHE["L4: 4-Gate Grounded Cache Engine"]
        CACHE --> GATES["Validators: Query Sim | Overlap | Version | Lexical/NLI Support"]
        CACHE --> ACL["Fail-Closed ACL Evaluator"]
        INV["L2/L3: Invalidation Webhook + Reverse Dependency Index"] --> CACHE
        INV --> CAG
        SHADOW["Shadow Mode Runner + Counterfactual Comparator"] --> CACHE
        API --> SHADOW
    end

    subgraph ADAPTERS ["Pluggable Adapters (Interfaces)"]
        RET_IF["RetrieverAdapter"]
        STORE_IF["CacheStore + VersionLedger"]
        LLM_IF["InferenceBackend"]
    end

    RTR --> RET_IF
    CACHE --> STORE_IF
    CAG --> LLM_IF
    RTR --> LLM_IF

    RET_IF --> EXT_RAG["Local Reference RAG / Qdrant / pgvector / RAGFlow"]
    STORE_IF --> EXT_CACHE["Local SQLite+NumPy (Dev) / Redis+Valkey (Prod)"]
    LLM_IF --> EXT_LLM["Ollama / llama.cpp / Mock (Dev) / vLLM APC or SGLang (Prod)"]
```

---

## 2. Core Adapter Contracts (Clean Integration Boundaries)

Every external dependency sits behind a narrow, typed interface (`Protocol` / `ABC`):

```python
class RetrievedChunk(BaseModel):
    chunk_id: str
    doc_id: str
    version_hash: str
    acl_tokens: list[str]      # e.g. ["public"] or ["dept:hr", "role:admin"]
    text: str
    score: float

class UserContext(BaseModel):
    user_id: str
    acl_tokens: set[str]       # Empty/missing -> fail-closed!
    tenant_id: str = "default"

class RetrieverAdapter(Protocol):
    async def retrieve(self, query: str, user_ctx: UserContext, top_k: int = 8) -> list[RetrievedChunk]: ...
    async def get_doc_versions(self, doc_ids: list[str]) -> dict[str, str]: ...

class InferenceBackend(Protocol):
    async def generate(
        self,
        messages: list[dict[str, str]],
        prefix_key: str | None = None,   # Used by vLLM APC / SGLang routing
        max_tokens: int = 1024,
    ) -> GenerationResult: ...
```

**Why this contract matters:** Most RAG systems return plain strings (`list[str]`) and throw away `doc_id`, `version_hash`, and `acl_tokens`. Requiring `RetrievedChunk` at the boundary makes grounded caching and ACL verification deterministic instead of guesswork.

---

## 3. Data & Cache Schema (The Moat)

Instead of storing `(query_vec -> answer_text)`, every `CacheEntry` tracks **full provenance**:

| Field | Type | Purpose |
| :--- | :--- | :--- |
| `entry_id` | `str` (UUID) | Primary cache key |
| `tenant_id` | `str` | Hard tenant partition |
| `domain` | `str` | Routing domain (e.g., `"hr_policy"`, `"api_docs"`) |
| `canonical_query` | `str` | Standalone rewritten query |
| `query_embedding` | `list[float]` | Vector for Gate 1 ANN lookup |
| `answer_text` | `str` | Cached response |
| `cited_sources` | `list[SourceRef]` | `[(doc_id, version_hash, chunk_id, chunk_hash)]` |
| `required_acl_tokens` | `list[list[str]]` | Per-cited-doc ACLs; user must satisfy **every** cited doc |
| `status` | `ACTIVE \| STALE \| INVALIDATED` | Flipped in $O(1)$ on doc-update events |
| `created_at` / `hit_count` | `datetime` / `int` | Telemetry and eviction metadata |

### Reverse Dependency Index
- Key: `(tenant_id, doc_id)` $\to$ Value: `set[entry_id]`
- When `doc_id="policy-42"` changes or revokes an ACL:
  1. Fetch `entry_ids` in $O(1)$.
  2. Mark only those entries `INVALIDATED`.
  3. Update `VersionLedger[doc_id] = new_version_hash`.
  4. Leave 99.9% of unrelated cache entries untouched.

---

## 4. Dual Deployment Profiles (Verified Hardware Fit)

| Layer | Profile A: Local Dev & CI (Windows / 6 GB VRAM / No Docker) | Profile B: Self-Hosted Production (Linux GPU Server / Docker) |
| :--- | :--- | :--- |
| **Runtime** | `Python 3.14` via `uv`, single FastAPI process | Docker Compose / K8s, multi-worker FastAPI + async workers |
| **Cache & Reverse Index** | SQLite (WAL mode) + in-memory quantized NumPy cosine index | Redis Stack / Valkey (HNSW vector + hash sets) |
| **Version & Trace Store** | SQLite (`traces`, `shadow_diffs`, `doc_versions`) | PostgreSQL + OpenTelemetry exporter |
| **Default Retriever** | Bundled hybrid BM25 (`rank_bm25`) + dense local embeddings (`fastembed`/ONNX) | Adapter to Qdrant / pgvector / Milvus / RAGFlow / Onyx |
| **LLM Inference** | Mock deterministic backend (tests) + Ollama / `llama.cpp` (3B–4B Q4) or OpenAI-compatible remote endpoint | **vLLM** (`--enable-prefix-caching`) or **SGLang** (`RadixAttention`) + optional LMCache |
| **Support Gate (Gate 4)** | Fast lexical/entity/numeric consistency checker + optional mini cross-encoder | Local DeBERTa-NLI / cross-encoder microservice (`<15ms`) |

---

## 5. Planned Repository Layout (`a:\RAG-CAG system`)

```text
veritasroute/
├── docs/
│   ├── PRD.md
│   ├── SYSTEM_FLOW.md
│   ├── ARCHITECTURE.md
│   ├── RULES.md
│   └── DEPLOYMENT.md
├── src/veritasroute/
│   ├── __init__.py
│   ├── config.py                # Pydantic settings + dev/prod profile loader
│   ├── domain/
│   │   ├── models.py            # RetrievedChunk, UserContext, CacheEntry, TraceSpan
│   │   ├── acl.py               # Fail-closed ACL evaluator
│   │   └── gates.py             # 4-Gate Grounded Validator (pure, deterministic)
│   ├── routing/
│   │   ├── referent_gate.py     # Multi-turn pronoun resolution & eligibility check
│   │   ├── router.py            # Hybrid router (Pre-Cache / Post-Cache / CAG / RAG)
│   │   └── cag_compiler.py      # M2: Deterministic prefix packer + token budgeter
│   ├── cache/
│   │   ├── interfaces.py        # CacheStore & VersionLedger protocols
│   │   ├── sqlite_store.py      # Zero-infra local dev store + reverse index
│   │   ├── redis_store.py       # Prod Redis/Valkey store + reverse index sets
│   │   └── invalidator.py       # Doc-update / ACL-revoke event handler
│   ├── adapters/
│   │   ├── retriever_base.py    # RetrieverAdapter protocol
│   │   ├── local_rag.py         # Minimal built-in hybrid BM25+vector reference RAG
│   │   ├── llm_base.py          # InferenceBackend protocol
│   │   └── openai_compat.py     # Works with vLLM, SGLang, Ollama, Groq, Gemini, OpenAI APIs
│   ├── eval/
│   │   ├── shadow.py            # Shadow Mode counterfactual analyzer (Naive vs Grounded)
│   │   ├── metrics.py           # USR, Safe Hit Rate, Overlap, Groundedness
│   │   └── runner.py            # CLI benchmark runner (HotpotQA / drift / multi-turn)
│   ├── ui/
│   │   └── index.html           # Built-in interactive Live Demo UI (served at /)
│   └── api/
│       ├── rate_limit.py        # Sliding-window IP rate limiter for public live demo
│       └── app.py               # FastAPI server (/, /health, /ready, /v1/query, webhooks)
├── .github/workflows/ci.yml     # CI: ruff, pyright, pytest, USR eval gate, docker build
├── Dockerfile                   # Multi-stage uv build, non-root runtime user
├── docker-compose.yml           # Production Basics: app + redis with healthcheck
├── .env.example                 # 12-factor env template
├── tests/
│   ├── unit/                    # Pure gate, ACL, referent, invalidation tests
│   ├── integration/             # End-to-end proxy + local RAG + shadow mode tests
│   └── benchmarks/              # Reproducible USR & latency regression datasets
├── AGENTS.md                    # Repo-level rules & instructions for contributors/agents
├── pyproject.toml               # uv-managed dependencies, ruff, pyright, pytest
└── README.md
```
