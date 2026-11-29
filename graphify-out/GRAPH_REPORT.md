# Graph Report - RAG-CAG system  (2026-11-29)

## Corpus Check
- 48 files · ~17,260 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 433 nodes · 794 edges · 25 communities (19 shown, 6 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 106 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Control Plane & Adapters
- Domain Gates & Referent Routing
- Architecture, CI & Safety Rules
- FastAPI Proxy & Rate Limiting
- Local Hybrid RAG Retriever
- Redis Cache Store
- SQLite Cache Store
- Deterministic Dense Embedder
- CacheStore Protocol Interface
- Redis Test Double
- Reverse Dependency Invalidator
- Request Trace Telemetry
- Cache Entry & Invalidation Tests
- Core Adapter Contracts
- Document Update Handling
- Docker & Deployment Profiles
- Four-Gate Grounded Validator
- Fail-Closed ACL Enforcement
- API Package Init
- Pure Domain Logic Rule
- Public Hosting & Rate Limiting
- VeritasRoute Package Root
- Community 22
- Community 23
- Community 24

## God Nodes (most connected - your core abstractions)
1. `VeritasEngine` - 33 edges
2. `RedisCacheStore` - 28 edges
3. `SQLiteCacheStore` - 26 edges
4. `CacheStore` - 24 edges
5. `UserContext` - 23 edges
6. `CacheEntry` - 23 edges
7. `ShadowComparison` - 22 edges
8. `RetrievedChunk` - 18 edges
9. `TraceSpan` - 18 edges
10. `LocalHybridRetriever` - 16 edges

## Surprising Connections (you probably didn't know these)
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `Multi-Turn Referent Gate`  [EXTRACTED]
  src/veritasroute/__init__.py → README.md
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `Shadow Mode & USR Eval Harness`  [EXTRACTED]
  src/veritasroute/__init__.py → README.md
- `Unsafe-Served Rate (USR)` --rationale_for--> `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.`  [EXTRACTED]
  README.md → src/veritasroute/__init__.py
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `4-Gate Grounded Answer Cache`  [EXTRACTED]
  src/veritasroute/__init__.py → docs/PRD.md
- `VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.` --conceptually_related_to--> `Interactive Demo UI (/)`  [EXTRACTED]
  src/veritasroute/__init__.py → README.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **4-Gate Grounded Cache Validation Sequence** — docs_system_flow_gate_query_sim, docs_system_flow_gate_source_version, docs_system_flow_gate_acl, docs_system_flow_gate_evidence_overlap, docs_system_flow_gate_fresh_support [EXTRACTED 1.00]
- **CI Quality & LLMOps USR Safety Gate** — _github_workflows_ci_quality_and_usr_gate, _github_workflows_ci_docker_build_check, agents_veritasroute_invariants, docs_prd_eval_harness [INFERRED 0.85]
- **O(1) Reverse Dependency Invalidation Mechanism** — docs_prd_reverse_invalidation, docs_architecture_reverse_dependency_index, docs_architecture_version_ledger, src_veritasroute_ui_index_update_doc_webhook [INFERRED 0.85]

## Communities (25 total, 6 thin omitted)

### Community 0 - "Control Plane & Adapters"
Cohesion: 0.07
Nodes (48): Protocol, CagPack, GateReport, NaiveCacheComparison, BaseModel, QueryRequest, QueryResponse, Core Pydantic models for VeritasRoute control plane. (+40 more)

### Community 1 - "Domain Gates & Referent Routing"
Cohesion: 0.06
Nodes (26): ndarray, parametrize, cosine_similarity(), DeterministicEmbedder, Lightweight deterministic text embedder and cosine similarity helpers., Compute cosine similarity between two dense float vectors., Zero-dependency deterministic dense embedder using word + char-trigram hashing.…, Embed text into an L2-normalized dense vector of size ``self.dim``. (+18 more)

### Community 2 - "Architecture, CI & Safety Rules"
Cohesion: 0.06
Nodes (37): Keep Pure Logic Pure Rule, Adapters package exports., GenerationResult, InferenceBackend, BaseModel, Protocol, Protocol and models for pluggable LLM inference backends., Contract for mock, local (Ollama/llama.cpp), API, or vLLM/SGLang inference. (+29 more)

### Community 3 - "FastAPI Proxy & Rate Limiting"
Cohesion: 0.07
Nodes (36): BaseSettings, FastAPI, GenerationResult, LocalHybridRetriever, DeterministicMockLLM, OpenAICompatBackend, Deterministic offline LLM backend and OpenAI-compatible HTTP client., OpenAI-compatible client supporting Groq, Gemini, OpenRouter, Ollama, and vLLM. (+28 more)

### Community 4 - "Local Hybrid RAG Retriever"
Cohesion: 0.08
Nodes (18): Path, Local file/in-memory cache store with O(1) reverse doc_id -> entry_id…, SQLiteCacheStore, Counterfactual comparison between a naive semantic cache and VeritasRoute., ShadowComparison, Evaluation and Shadow Mode reporting package., BaseModel, Quantitative safety and efficiency metrics for Shadow Mode and CI gates. (+10 more)

### Community 5 - "Redis Cache Store"
Cohesion: 0.11
Nodes (27): DeterministicEmbedder, RetrieverAdapter, compute_evidence_overlap(), compute_fresh_evidence_support(), _content_tokens(), evaluate_grounded_gates(), _numeric_tokens(), Pure, deterministic 4-Gate Grounded Cache Validator. (+19 more)

### Community 6 - "SQLite Cache Store"
Cohesion: 0.18
Nodes (3): Any, Async Redis-backed grounded cache store for containerized production…, RedisCacheStore

### Community 7 - "Deterministic Dense Embedder"
Cohesion: 0.14
Nodes (14): Sliding-window IP rate limiter to protect public demo deployments., Return (allowed, retry_after_seconds) for ``client_ip``., In-memory per-IP request rate limiter., SlidingWindowRateLimiter, ChatMessage, Single conversation turn., _extract_topic_anchor(), Multi-turn pronoun/referent resolution and cache-eligibility gate. (+6 more)

### Community 9 - "Redis Test Double"
Cohesion: 0.20
Nodes (12): NVIDIA GPU Device Reservation (count: 1, capabilities: [gpu]), vLLM Automatic Prefix Caching (--enable-prefix-caching, max-model-len 32768), Linux GPU Production Compose Override (docker-compose.gpu.yml), VeritasRoute Service Override (LLM_PROVIDER=openai_compat -> http://vllm:8001/v1), vLLM OpenAI Service (veritasroute-vllm on port 8001), CAG Compiler (routing/cag_compiler.py: compile_cag_pack), Bounded CAG Prefix Lane & Gap-Triggered RAG Fallback, Milestone 2 (Hybrid RAG + Grounded Cache + Bounded CAG Lane + Demo UI + GPU Compose) (+4 more)

### Community 10 - "Reverse Dependency Invalidator"
Cohesion: 0.20
Nodes (4): CI Job: docker-build-check, CI Job: quality-and-usr-gate, AGENTS.md (Repository Rules & Invariants), Eval & CI Regression Harness (FR-8)

### Community 11 - "Request Trace Telemetry"
Cohesion: 0.36
Nodes (9): O(1) Reverse Dependency Invalidation (FR-5), Interactive Counterfactual Demo UI, loadSelectedDoc(), refreshDocs(), refreshReport(), resetDemo(), runPreset(), sendQuery() (+1 more)

### Community 12 - "Cache Entry & Invalidation Tests"
Cohesion: 0.25
Nodes (9): Fail-Closed ACL Rule (Zero Leakage), Gravitas Verification & Evidence Rules, Living Summary & Knowledge Graph Sync Rule, No Unvalidated Semantic Hits Invariant, VeritasRoute Repository Rules & Engineering Instructions, VersionLedger, Fail-Closed ACL Enforcement (FR-6), 4-Gate Grounded Answer Cache (+1 more)

### Community 13 - "Core Adapter Contracts"
Cohesion: 0.22
Nodes (9): 4-Gate Grounded Validator & Fail-Closed ACLs, AGENTS.md Repository Rules & Rule 10 Auto-Update Policy, VeritasRoute Living Project Summary, Architecture & Specification Docs (PRD, SYSTEM_FLOW, ARCHITECTURE, DEPLOYMENT), Pure Domain Core (models.py, acl.py, gates.py), Multi-Turn Referent Gate (routing/referent_gate.py), Offline Drift & Multi-Turn USR Benchmark (Naive 66.67% vs Grounded 0.00%), Shadow Mode & USR Eval Harness (+1 more)

### Community 14 - "Document Update Handling"
Cohesion: 0.25
Nodes (8): Multi-Turn Isolation Rule, Bounded CAG Prefix Lane (FR-9 / M2), Multi-Turn Referent Resolution Gate (FR-2), Shadow Mode & Counterfactual Logger (FR-7), VeritasRoute Control Plane, Canonical CAG Prefix & [NEED_RETRIEVAL] Fallback, Shadow Mode Counterfactual Flow, Multi-Turn Referent Gate

### Community 15 - "Docker & Deployment Profiles"
Cohesion: 0.25
Nodes (7): Interactive Demo UI (/), Specification & Architecture Docs (PRD, SYSTEM_FLOW, ARCHITECTURE, DEPLOYMENT), GPTCache (Naive Semantic Caching Baseline), Hybrid Router (Pre-Retrieval Cache, 4-Gate Grounded Cache, Fallback RAG Lane), O(1) Reverse Dependency Invalidation (doc_id -> entries), Unsafe-Served Rate (USR), VeritasRoute: Grounded Hybrid RAG + CAG Control Plane.

### Community 16 - "Four-Gate Grounded Validator"
Cohesion: 0.33
Nodes (7): Adapter Boundary Discipline, RetrieverAdapter, CacheStore, InferenceBackend Protocols, Hybrid Router (L1), InferenceBackend Protocol, RetrievedChunk Model, RetrieverAdapter Protocol, UserContext Model

### Community 17 - "Fail-Closed ACL Enforcement"
Cohesion: 0.40
Nodes (5): No Unvalidated Semantic Hits Rule, CacheEntry Provenance Schema, Reverse Dependency Index, VersionLedger, Pre-Retrieval Fast Cache (Version-Pinned)

### Community 18 - "API Package Init"
Cohesion: 0.40
Nodes (5): Docker Service: redis (redis:7-alpine), Docker Service: veritasroute, Dual Deployment Profiles (Dev vs Prod), Containerized Docker + Redis Deployment, Local Zero-Docker Deployment

### Community 19 - "Pure Domain Logic Rule"
Cohesion: 0.40
Nodes (5): Mandatory Security ACL Check, Gate 2: Evidence Overlap, Gate 4: Fresh-Evidence Support, Gate 1: Query Similarity, Gate 3: Source-Version Match

## Knowledge Gaps
- **24 isolated node(s):** `veritasroute`, `CI Job: docker-build-check`, `Eval & CI Regression Harness (FR-8)`, `RetrievedChunk Model`, `UserContext Model` (+19 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 194 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Multi-Turn Isolation Rule` connect `Document Update Handling` to `Cache Entry & Invalidation Tests`, `Deterministic Dense Embedder`?**
  _High betweenness centrality (0.158) - this node is a cross-community bridge._
- **Why does `VeritasRoute Repository Rules & Engineering Instructions` connect `Cache Entry & Invalidation Tests` to `Four-Gate Grounded Validator`, `Architecture, CI & Safety Rules`, `Document Update Handling`?**
  _High betweenness centrality (0.154) - this node is a cross-community bridge._
- **Why does `VeritasEngine` connect `Control Plane & Adapters` to `Domain Gates & Referent Routing`, `Architecture, CI & Safety Rules`, `FastAPI Proxy & Rate Limiting`, `Local Hybrid RAG Retriever`, `Redis Cache Store`, `Public Hosting & Rate Limiting`?**
  _High betweenness centrality (0.147) - this node is a cross-community bridge._
- **Are the 16 inferred relationships involving `VeritasEngine` (e.g. with `CacheEntry` and `CacheStatus`) actually correct?**
  _`VeritasEngine` has 16 INFERRED edges - model-reasoned connections that need verification._
- **Are the 5 inferred relationships involving `RedisCacheStore` (e.g. with `CacheEntry` and `CacheStatus`) actually correct?**
  _`RedisCacheStore` has 5 INFERRED edges - model-reasoned connections that need verification._
- **Are the 5 inferred relationships involving `SQLiteCacheStore` (e.g. with `CacheEntry` and `CacheStatus`) actually correct?**
  _`SQLiteCacheStore` has 5 INFERRED edges - model-reasoned connections that need verification._
- **Are the 4 inferred relationships involving `CacheStore` (e.g. with `CacheEntry` and `ShadowComparison`) actually correct?**
  _`CacheStore` has 4 INFERRED edges - model-reasoned connections that need verification._