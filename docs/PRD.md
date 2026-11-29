# Product Requirements Document (PRD): VeritasRoute — Grounded Hybrid RAG + CAG Control Plane

> [!NOTE]
> **Working Name:** `VeritasRoute` (renameable at any time).  
> **Deployment Model:** Open-source, self-hosted middleware control plane with a zero-infra local test mode and a Linux GPU production profile.

---

## 1. Executive Summary & Core Thesis

Most RAG deployments in production fail on **correctness, staleness, and repeated-query cost**—not because the LLM is weak, but because:
1. **Naive semantic caches** (GPTCache, default gateway caches) match on query similarity alone and silently serve **wrong or stale answers** (15–51% Unsafe-Served Rate on multi-hop/multi-turn traffic in published benchmarks).
2. **Retrieval pipelines** re-embed, re-search, and re-generate on 40–60% repetitive queries.
3. **Pure CAG (Cache-Augmented Generation)** eliminates retrieval errors on bounded, stable knowledge bases, but breaks on large or fast-changing corpora and saturates GPU memory bandwidth if oversized.

**Product Thesis:** Do **not** build another PDF parser (RAGFlow) or workflow builder (Dify). Build an **open-source, self-hosted Control Plane** that sits in front of *any* existing RAG pipeline and LLM server, combining:
- A **4-Gate Grounded Answer Cache** with **O(1) reverse doc-version invalidation** (`doc_id -> cache_entries`).
- A **Bounded, ACL-Safe CAG Prefix Lane** for stable core domains (leveraging vLLM/SGLang prefix KV caching in production).
- A **Multi-Turn Referent Gate** that resolves pronouns before routing/caching.
- A **Shadow Mode Evaluation Harness** that proves safety (`USR`) and cost/latency savings on the user's real traffic *before* turning caching on.

---

## 2. Locked Architectural Decisions (Q3 & Q4)

Based on market gaps and the verified local environment (`Windows`, `Python 3.14.3`, `uv 0.11.19`, `RTX 3050 6GB VRAM`, no Docker installed locally):

| Decision | Choice | Why This Is the Right Engineering Call |
| :--- | :--- | :--- |
| **Q3a: Product Shape** | **Middleware Control Plane + Pluggable Adapter SDK + Minimal Reference RAG** | Plugs into existing Qdrant/pgvector/RAGFlow/Onyx setups in production, while bundling a zero-infra in-process reference RAG so anyone can `uv run` demos, tests, and shadow benchmarks immediately. |
| **Q3b: Permissions (ACLs)** | **Fail-Closed ACL Schema from Day 1 (Default `["public"]`)** | Retrofitting enterprise permissions later requires rewriting cache keys and CAG prefixes. Cache entries store `cited_sources` + `required_acl_expr` evaluated at read time (`user_acls ⊇ required_acls`). Zero friction when uniform; enterprise-safe when enabled. |
| **Q4a: v1 Scope Priority** | **2-Milestone Phased Build (Core Wedge First, CAG Lane Second)** | **M1** ships Proxy + Shadow Mode + 4-Gate Grounded Cache + Reverse Invalidation + Multi-Turn Referent Gate + Eval CLI. **M2** adds the Bounded CAG Prefix Compiler + vLLM/SGLang KV-cache router. Prevents building 6 half-finished layers at once. |
| **Q4b: Runtime Profiles** | **Dual Profile: Local Dev (No Docker, 6GB GPU/CPU) + Prod (Linux/Docker/vLLM/Redis)** | Local dev uses SQLite + in-memory/local vector index + small local LLM (Ollama/`llama.cpp`) or remote OpenAI-compatible API. Production uses Docker Compose with Redis/Valkey + Qdrant + vLLM/SGLang APC. |

---

## 3. Target Users & Non-Goals

### Target Users
1. **AI Platform / Backend Engineers** running custom RAG (LlamaIndex, LangChain, FastAPI + Qdrant/pgvector) who want 40–60% lower LLM cost/latency **without** risking silent stale/hallucinated cache hits.
2. **Self-Hosted Enterprise Teams** operating vLLM/SGLang + internal docs (SharePoint/Confluence/Wiki) who need auditability, ACL-safe caching, and CI regression gates.

### Explicit Non-Goals (What We Will NOT Build in v1)
- **No heavy OCR/PDF layout engine** (users keep RAGFlow, Unstructured, or Docling for ingestion).
- **No drag-and-drop no-code agent builder UI** (Dify/n8n own that space).
- **No proprietary cloud SaaS wrapper** for closed tools like M365 Copilot or Glean (they do not expose chunk IDs, doc versions, or KV state).

---

## 4. Functional Requirements

| ID | Requirement | Milestone | Acceptance Criterion (Testable) |
| :--- | :--- | :---: | :--- |
| **FR-1** | **OpenAI-Compatible Proxy & Trace Ingress** | M1 | Exposes `/v1/chat/completions` + `/v1/query` with structured span tracing (`route_taken`, `cache_status`, `cited_docs`, `latency_ms`, `tokens_saved`). |
| **FR-2** | **Multi-Turn Referent Resolution Gate** | M1 | Rewrites follow-ups (e.g., *"what about the new version?"*) into standalone canonical queries before cache lookup; marks chat-ephemeral turns as `cache_eligible=false`. |
| **FR-3** | **4-Gate Grounded Answer Cache (Post-Retrieval)** | M1 | Serves cached answer **only** when all 4 gates pass: (1) query cosine sim $\ge \tau_q$, (2) retrieved chunk/doc overlap $\ge \tau_e$, (3) all cited `doc_id` versions match live index, (4) lexical/NLI support score $\ge \tau_s$. |
| **FR-4** | **Pre-Retrieval Fast Cache (Opt-In Strict Mode)** | M1 | Allowed **only** on domains registered with real-time version webhooks; skips embedding + retrieval when domain version stamp is unchanged and ACL check passes. |
| **FR-5** | **O(1) Reverse Dependency Invalidation** | M1 | Webhook `POST /v1/events/doc-updated` (`doc_id`, `new_version`, `new_acl`) immediately marks all dependent cache entries stale via `doc_id -> entry_ids` reverse index. |
| **FR-6** | **Fail-Closed ACL Enforcement** | M1 | If `user_ctx` is missing, malformed, or ACL verification errors, cache and CAG bypass fail closed (zero unauthorized chunks or cached answers served). |
| **FR-7** | **Shadow Mode & Counterfactual Logger** | M1 | Runs passively in front of live RAG without serving cached answers; logs what a naive semantic cache *would* have served vs. what the 4-gate validator blocked (`Naive USR` vs. `Grounded USR`). |
| **FR-8** | **Eval & CI Regression Harness** | M1 | CLI runner evaluating datasets (synthetic drift, multi-turn, multi-hop) for `USR`, `Safe Hit Rate`, `TTFT`, `Context/Answer Relevance`, and `Groundedness`. |
| **FR-9** | **Bounded CAG Prefix Compiler & Router** | M2 | Packs ACL-uniform stable domains ($\le$ configurable token ceiling, default 32K) into prefix-aligned prompts for vLLM APC / SGLang RadixAttention; falls back to RAG lane on gap/uncertainty. |

---

## 5. Non-Functional Requirements & Target Metrics

- **Safety (Primary KPI):** `Unsafe-Served Rate (USR) <= 1.0%` under multi-hop and document-drift test suites (target `~0%` with all 4 gates active).
- **Overhead on Cache Miss:** Added router + gate validation latency **$\le 1.08\times$** of baseline no-cache RAG p50 latency (fast lexical/BM25/mini-cross-encoder gate, no extra heavy LLM call on hot path).
- **Security:** **Zero** cross-tenant or cross-ACL leakage under adversarial permission tests (fail-closed on any ambiguity).
- **Portability:** Core test suite runs completely offline/locally in `< 30s` with `uv run pytest` using deterministic mocks + SQLite/local index—no Docker or paid API keys required for CI.

---

## 6. Phased Delivery Roadmap

```mermaid
flowchart LR
    M0["M0: Repo, Specs & Contracts"] --> M1A["M1a: Proxy, Adapters & Reverse Index"]
    M1A --> M1B["M1b: 4-Gate Cache, Referent Gate & ACLs"]
    M1B --> M1C["M1c: Shadow Mode & Eval Harness"]
    M1C --> M2["M2: Bounded CAG KV Lane & vLLM/SGLang Prod Profile"]
```
