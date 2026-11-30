# Graph Report - RAG-CAG system  (2026-11-30)

## Corpus Check
- 49 files · ~23,554 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 505 nodes · 1005 edges · 32 communities (27 shown, 5 thin omitted)
- Extraction: 85% EXTRACTED · 15% INFERRED · 0% AMBIGUOUS · INFERRED: 147 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `1c5da31a`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- engine.py
- PROJECT_SUMMARY.md
- 🟡 MEDIUM Bugs
- UserContext
- VeritasRoute Deployment Guide
- LocalHybridRetriever
- Settings
- RetrieverAdapter
- QdrantRetrieverAdapter
- DeterministicMockLLM
- SQLiteCacheStore
- Interactive Counterfactual Demo UI
- CacheStore
- VeritasRoute Repository Rules & Engineering Instructions
- VeritasRoute Control Plane
- _FakeAsyncRedis
- VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.
- Adapter Boundary Discipline
- test_api_e2e.py
- InferenceBackend
- app.py
- No Unvalidated Semantic Hits Rule
- SlidingWindowRateLimiter
- vLLM OpenAI Service (veritasroute-vllm on port 8001)
- Q: What do we have to implement next in this project?
- Docker Service: veritasroute
- Mandatory Security ACL Check
- OpenAIChatRequest
- api/__init__.py
- Specification & Architecture Docs (PRD, SYSTEM_FLOW, ARCHITECTURE, DEPLOYMENT)
- Public Hosting & Rate Limiting
- veritasroute

## God Nodes (most connected - your core abstractions)
1. `VeritasEngine` - 40 edges
2. `UserContext` - 31 edges
3. `CacheStore` - 30 edges
4. `RedisCacheStore` - 30 edges
5. `SQLiteCacheStore` - 29 edges
6. `CacheEntry` - 23 edges
7. `ShadowComparison` - 23 edges
8. `create_app()` - 22 edges
9. `RetrievedChunk` - 22 edges
10. `evaluate_grounded_gates()` - 21 edges

## Surprising Connections (you probably didn't know these)
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `Multi-Turn Referent Gate`  [EXTRACTED]
  src/veritasroute/__init__.py → README.md
- `Unsafe-Served Rate (USR)` --rationale_for--> `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.`  [EXTRACTED]
  README.md → src/veritasroute/__init__.py
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `4-Gate Grounded Answer Cache`  [EXTRACTED]
  src/veritasroute/__init__.py → docs/PRD.md
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `Interactive Demo UI (/)`  [EXTRACTED]
  src/veritasroute/__init__.py → README.md
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `Hybrid Router (Pre-Retrieval Cache, 4-Gate Grounded Cache, Fallback RAG Lane)`  [EXTRACTED]
  src/veritasroute/__init__.py → README.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **4-Gate Grounded Cache Validation Sequence** — docs_system_flow_gate_query_sim, docs_system_flow_gate_source_version, docs_system_flow_gate_acl, docs_system_flow_gate_evidence_overlap, docs_system_flow_gate_fresh_support [EXTRACTED 1.00]
- **CI Quality & LLMOps USR Safety Gate** — _github_workflows_ci_quality_and_usr_gate, _github_workflows_ci_docker_build_check, agents_veritasroute_invariants, docs_prd_eval_harness [INFERRED 0.85]
- **O(1) Reverse Dependency Invalidation Mechanism** — docs_prd_reverse_invalidation, docs_architecture_reverse_dependency_index, docs_architecture_version_ledger, src_veritasroute_ui_index_update_doc_webhook [INFERRED 0.85]

## Communities (32 total, 5 thin omitted)

### Community 0 - "engine.py"
Cohesion: 0.06
Nodes (65): is_user_authorized(), Verify whether a user is permitted to view EVERY source document cited by an…, CagPack, ChatMessage, DocUpdateEvent, GateCheckResult, GateReport, NaiveCacheComparison (+57 more)

### Community 1 - "PROJECT_SUMMARY.md"
Cohesion: 0.12
Nodes (14): CI Job: docker-build-check, CI Job: quality-and-usr-gate, AGENTS.md (Repository Rules & Invariants), Eval & CI Regression Harness (FR-8), 1. Current Verified Snapshot, 2. What We Have Done, 3. Next Steps (Prioritized Roadmap), 4. Change Log (+6 more)

### Community 2 - "🟡 MEDIUM Bugs"
Cohesion: 0.05
Nodes (43): BUG-001: `RetrieverAdapter` Protocol Missing 3 Methods → `AttributeError` at Runtime (Qdrant path), BUG-002: `QdrantRetrieverAdapter` Missing `upsert_document()` → `AttributeError` on Demo Reset, BUG-002 (REVISED): CAG Lane Silently Disabled for Qdrant with No Warning, BUG-003: `estimate_tokens()` Returns 0 for Empty String, Causing Division-by-Zero Risk in Token Budget, BUG-004: ACL `is_user_authorized` Called with Wrong Argument Shape in `QdrantRetrieverAdapter`, BUG-005: `SlidingWindowRateLimiter` — Wall-Clock Race in Test, BUG-006: `is_user_authorized` Returns `False` for `required_acls_per_doc=[]` (Empty List → Deny), BUG-007: `Gate 4` Polarity-Flip Test Has Stemming Interaction Bug (+35 more)

### Community 3 - "UserContext"
Cohesion: 0.14
Nodes (29): Fail-closed Access Control List (ACL) evaluation for grounded caching., compute_evidence_overlap(), compute_fresh_evidence_support(), _content_tokens(), evaluate_grounded_gates(), _numeric_tokens(), Pure, deterministic 4-Gate Grounded Cache Validator., Measure how strongly fresh retrieval covers the candidate answer's cited… (+21 more)

### Community 4 - "VeritasRoute Deployment Guide"
Cohesion: 0.29
Nodes (8): Containerized Run (Docker Compose + Redis Healthcheck), Google Gemini Setup (gemini-3.8-flash), VeritasRoute Deployment Guide, Linux VPS Deployment behind Caddy HTTPS, Local Development (Zero Docker / Offline SQLite + Mock Mode), OpenAI-Compatible Providers (Groq, OpenRouter, Ollama, vLLM), Public Free-Tier Deploy (Render / Hugging Face Docker Spaces), RATE_LIMIT_RPM=30 Quota Protection for Public Traffic

### Community 5 - "LocalHybridRetriever"
Cohesion: 0.07
Nodes (31): ndarray, parametrize, Adapters package exports., default_sample_documents(), EnterpriseDocument, LocalHybridRetriever, BaseModel, Built-in hybrid BM25 + dense reference RAG retriever for zero-infra demos &… (+23 more)

### Community 6 - "Settings"
Cohesion: 0.19
Nodes (9): BaseSettings, field_validator, get_settings(), Application configuration for VeritasRoute (12-factor environment settings)., Runtime configuration supporting local SQLite dev and Redis/Qdrant production…, Create a fresh Settings instance from environment variables., Settings, Unit tests for Gemini provider configuration and safe fallback. (+1 more)

### Community 7 - "RetrieverAdapter"
Cohesion: 0.29
Nodes (4): Protocol, Protocol for pluggable RAG retrievers., Contract any external or built-in RAG retriever must satisfy., RetrieverAdapter

### Community 8 - "QdrantRetrieverAdapter"
Cohesion: 0.18
Nodes (8): AsyncClient, Any, QdrantRetrieverAdapter, Fetch live ``version_hash`` values for ``doc_ids`` via Qdrant scroll., Async Qdrant REST adapter implementing RetrieverAdapter using httpx. Enforces…, Query Qdrant with mandatory tenant + ACL payload pre-filtering., Unit tests for QdrantRetrieverAdapter using httpx.MockTransport., test_qdrant_adapter_enforces_acl_filter_and_parses_points()

### Community 9 - "DeterministicMockLLM"
Cohesion: 0.17
Nodes (11): GenerationResult, BaseModel, Protocol and models for pluggable LLM inference backends., Normalized LLM generation output with token usage telemetry., DeterministicMockLLM, OpenAICompatBackend, Deterministic offline LLM backend and OpenAI-compatible HTTP client., OpenAI-compatible client supporting Gemini, Groq, OpenRouter, Ollama, and vLLM. (+3 more)

### Community 10 - "SQLiteCacheStore"
Cohesion: 0.08
Nodes (14): Path, Local file/in-memory cache store with O(1) reverse doc_id -> entry_id…, SQLiteCacheStore, Counterfactual comparison between a naive semantic cache and VeritasRoute., ShadowComparison, BaseModel, Aggregated comparison between a naive semantic cache and VeritasRoute., ShadowReportSummary (+6 more)

### Community 11 - "Interactive Counterfactual Demo UI"
Cohesion: 0.31
Nodes (10): O(1) Reverse Dependency Invalidation (FR-5), CAG Lane Toggle (enable_cag) & Presets 6a (cagHit) / 6b (cagGap), Interactive Counterfactual Demo UI, loadSelectedDoc(), refreshDocs(), refreshReport(), resetDemo(), runPreset() (+2 more)

### Community 12 - "CacheStore"
Cohesion: 0.05
Nodes (18): CacheStore, Protocol, Protocol definitions for CacheStore and VersionLedger persistence., Persistence contract for grounded cache entries, reverse doc index, and traces., DocInvalidator, InvalidationResult, Reverse dependency document invalidation handler., Summary returned when a source document updates or revokes ACLs. (+10 more)

### Community 13 - "VeritasRoute Repository Rules & Engineering Instructions"
Cohesion: 0.20
Nodes (11): Fail-Closed ACL Rule (Zero Leakage), Gravitas Verification & Evidence Rules, Living Summary & Knowledge Graph Sync Rule, No Unvalidated Semantic Hits Invariant, Keep Pure Logic Pure Rule, VeritasRoute Repository Rules & Engineering Instructions, VersionLedger, Fail-Closed ACL Enforcement (FR-6) (+3 more)

### Community 14 - "VeritasRoute Control Plane"
Cohesion: 0.25
Nodes (8): Multi-Turn Isolation Rule, Bounded CAG Prefix Lane (FR-9 / M2), Multi-Turn Referent Resolution Gate (FR-2), Shadow Mode & Counterfactual Logger (FR-7), VeritasRoute Control Plane, Canonical CAG Prefix & [NEED_RETRIEVAL] Fallback, Shadow Mode Counterfactual Flow, Multi-Turn Referent Gate

### Community 16 - "VeritasRoute: Grounded Hybrid RAG + CAG Control Plane."
Cohesion: 0.25
Nodes (7): Interactive Demo UI (/), GPTCache (Naive Semantic Caching Baseline), Hybrid Router (Pre-Retrieval Cache, 4-Gate Grounded Cache, Fallback RAG Lane), O(1) Reverse Dependency Invalidation (doc_id -> entries), Shadow Mode & USR Eval Harness, Unsafe-Served Rate (USR), VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.

### Community 17 - "Adapter Boundary Discipline"
Cohesion: 0.33
Nodes (7): Adapter Boundary Discipline, RetrieverAdapter, CacheStore, InferenceBackend Protocols, Hybrid Router (L1), InferenceBackend Protocol, RetrievedChunk Model, RetrieverAdapter Protocol, UserContext Model

### Community 18 - "test_api_e2e.py"
Cohesion: 0.39
Nodes (7): TestClient, End-to-end integration tests for FastAPI proxy, Demo UI, webhooks, ACLs, and…, test_cag_lane_prefix_hit_gap_fallback_and_doc_rebuild(), _test_client(), test_end_to_end_cache_hit_drift_invalidation_and_acl_isolation(), test_health_ready_and_demo_ui(), test_openai_compat_and_rate_limiter()

### Community 19 - "InferenceBackend"
Cohesion: 0.50
Nodes (3): InferenceBackend, Protocol, Contract for mock, local (Ollama/llama.cpp), API, or vLLM/SGLang inference.

### Community 20 - "app.py"
Cohesion: 0.23
Nodes (10): FastAPI, _build_retriever(), _build_store(), create_app(), FastAPI application entrypoint for VeritasRoute proxy, webhooks, and Demo UI., Create configured FastAPI app with injectable dependencies for tests and…, Evaluation and Shadow Mode reporting package., Quantitative safety and efficiency metrics for Shadow Mode and CI gates. (+2 more)

### Community 21 - "No Unvalidated Semantic Hits Rule"
Cohesion: 0.40
Nodes (5): No Unvalidated Semantic Hits Rule, CacheEntry Provenance Schema, Reverse Dependency Index, VersionLedger, Pre-Retrieval Fast Cache (Version-Pinned)

### Community 22 - "SlidingWindowRateLimiter"
Cohesion: 0.25
Nodes (5): Sliding-window IP rate limiter to protect public demo deployments., Return (allowed, retry_after_seconds) for ``client_ip``., In-memory per-IP request rate limiter., SlidingWindowRateLimiter, test_sliding_window_rate_limiter()

### Community 23 - "vLLM OpenAI Service (veritasroute-vllm on port 8001)"
Cohesion: 0.50
Nodes (5): NVIDIA GPU Device Reservation (count: 1, capabilities: [gpu]), vLLM Automatic Prefix Caching (--enable-prefix-caching, max-model-len 32768), Linux GPU Production Compose Override (docker-compose.gpu.yml), VeritasRoute Service Override (LLM_PROVIDER=openai_compat -> http://vllm:8001/v1), vLLM OpenAI Service (veritasroute-vllm on port 8001)

### Community 24 - "Q: What do we have to implement next in this project?"
Cohesion: 0.40
Nodes (4): Answer, Outcome, Q: What do we have to implement next in this project?, Source Nodes

### Community 25 - "Docker Service: veritasroute"
Cohesion: 0.40
Nodes (5): Docker Service: redis (redis:7-alpine), Docker Service: veritasroute, Dual Deployment Profiles (Dev vs Prod), Containerized Docker + Redis Deployment, Local Zero-Docker Deployment

### Community 26 - "Mandatory Security ACL Check"
Cohesion: 0.40
Nodes (5): Mandatory Security ACL Check, Gate 2: Evidence Overlap, Gate 4: Fresh-Evidence Support, Gate 1: Query Similarity, Gate 3: Source-Version Match

### Community 27 - "OpenAIChatRequest"
Cohesion: 0.40
Nodes (5): CagDomainToggle, OpenAIChatRequest, BaseModel, Subset of OpenAI `/v1/chat/completions` payload for drop-in compatibility., Enable or disable the bounded CAG prefix lane for a domain.

## Knowledge Gaps
- **70 isolated node(s):** `veritasroute`, `Executive Summary`, `BUG-001: `RetrieverAdapter` Protocol Missing 3 Methods → `AttributeError` at Runtime (Qdrant path)`, `BUG-002: `QdrantRetrieverAdapter` Missing `upsert_document()` → `AttributeError` on Demo Reset`, `BUG-002 (REVISED): CAG Lane Silently Disabled for Qdrant with No Warning` (+65 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 244 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` connect `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` to `VeritasRoute Repository Rules & Engineering Instructions`, `VeritasRoute Control Plane`?**
  _High betweenness centrality (0.198) - this node is a cross-community bridge._
- **Why does `4-Gate Grounded Answer Cache` connect `VeritasRoute Repository Rules & Engineering Instructions` to `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.`, `No Unvalidated Semantic Hits Rule`, `VeritasRoute Control Plane`?**
  _High betweenness centrality (0.171) - this node is a cross-community bridge._
- **Why does `VeritasEngine` connect `engine.py` to `UserContext`, `LocalHybridRetriever`, `Settings`, `RetrieverAdapter`, `SQLiteCacheStore`, `CacheStore`, `InferenceBackend`, `app.py`?**
  _High betweenness centrality (0.085) - this node is a cross-community bridge._
- **Are the 23 inferred relationships involving `VeritasEngine` (e.g. with `InferenceBackend` and `RetrieverAdapter`) actually correct?**
  _`VeritasEngine` has 23 INFERRED edges - model-reasoned connections that need verification._
- **Are the 16 inferred relationships involving `UserContext` (e.g. with `LocalHybridRetriever` and `QdrantRetrieverAdapter`) actually correct?**
  _`UserContext` has 16 INFERRED edges - model-reasoned connections that need verification._
- **Are the 7 inferred relationships involving `CacheStore` (e.g. with `_build_store()` and `create_app()`) actually correct?**
  _`CacheStore` has 7 INFERRED edges - model-reasoned connections that need verification._
- **Are the 5 inferred relationships involving `RedisCacheStore` (e.g. with `CacheEntry` and `CacheStatus`) actually correct?**
  _`RedisCacheStore` has 5 INFERRED edges - model-reasoned connections that need verification._