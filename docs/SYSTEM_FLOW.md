# System Flow & Data Lifecycle (`VeritasRoute`)

This document explains **step-by-step** how every user query, document update, and shadow evaluation flows through the system—in plain language backed by exact engineering mechanics.

---

## 1. End-to-End Query Flow (The Big Picture)

Notice the crucial architectural fix over naive designs: **we separate Pre-Retrieval Fast Cache (strictly version-pinned domains), the Bounded CAG Lane (small stable domains), and Post-Retrieval 4-Gate Grounded Cache (skips LLM generation after verifying live evidence).**

```mermaid
flowchart TD
    Q["1. User Query + History + User ACL Context"] --> L0["2. L0 Ingest & Trace Span Start"]
    L0 --> MT{"3. Multi-turn history present?"}
    MT -- Yes --> RW["Referent Gate: Rewrite pronouns to standalone query"]
    RW --> ELIG{"Cache eligible? (Not chat-only)"}
    MT -- No --> ELIG
    ELIG -- No --> RAG_DIRECT["Bypass Cache -> Live RAG Lane"]

    ELIG -- Yes --> ROUTE["4. L1 Router: Classify Domain & Volatility"]

    ROUTE -- "Bounded Stable Domain + Uniform ACL (M2)" --> CAG["CAG Lane: Prefix-Aligned KV Cache + LLM"]
    CAG --> GAP{"Model signals gap / low confidence?"}
    GAP -- Yes --> RAG_LANE
    GAP -- No --> RESP["Return Response + Citations + Trace"]

    ROUTE -- "Version-Pinned Fast Domain (Strict Webhook)" --> PRE{"Pre-Retrieval Cache Hit + ACL Pass?"}
    PRE -- Hit --> RESP
    PRE -- Miss --> RAG_LANE

    ROUTE -- "Standard / Drifting Domain" --> RET["5. Run Retriever Adapter (Returns Chunks + Doc Versions + ACLs)"]
    RET --> G4{"6. L4: 4-Gate Grounded Validator"}
    G4 -- "All 4 Gates PASS + ACL Pass" --> HIT["Serve Cached Answer (Skip LLM Generation!)"]
    G4 -- "Any Gate FAILS" --> GEN["7. RAG Lane: Compress Top-K -> LLM Generate"]
    GEN --> STORE["Async: Store Cache Entry + Reverse Index (doc_id -> entry_id)"]
    STORE --> RESP
    HIT --> RESP
    RAG_LANE["Fallback RAG Lane (Retrieve -> Generate -> Store)"] --> RESP
```

### Why This Flow Works (Where Others Break)
- **If a question depends on prior chat phrasing** (*"summarize your second point"*), the **Referent Gate** flags it non-cacheable so it never pollutes the semantic cache.
- **If a pronoun refers to a corpus entity** (*"what about its refund window?"*), it rewrites it to *"what is the Enterprise Plan refund window?"* **before** embedding or routing.
- **If the query hits a drifting RAG domain**, retrieval still executes so Gate 2 & Gate 4 verify **live evidence**—meaning you **never** serve a wrong answer just because two questions sounded similar.

---

## 2. Inside the 4-Gate Grounded Cache Validator (Core Safety Engine)

Why does a normal semantic cache (like raw Redis/GPTCache) get 15–51% wrong answers? Because it stops after Gate 1. Here is how all 4 gates execute in sequence (cheapest checks first to keep miss overhead near zero):

```mermaid
flowchart LR
    IN["Candidate Cache Entry + Freshly Retrieved Chunks"] --> G1{"Gate 1: Query Sim >= threshold?"}
    G1 -- No --> MISS["Cache MISS -> Call LLM"]
    G1 -- Yes --> G3{"Gate 3: Source Versions Match?"}
    G3 -- No --> STALE["Invalidate Entry -> Cache MISS"]
    G3 -- Yes --> ACL{"ACL Check: User permitted for ALL cited docs?"}
    ACL -- No --> DENY["Fail-Closed -> Cache MISS"]
    ACL -- Yes --> G2{"Gate 2: Evidence Overlap >= threshold?"}
    G2 -- No --> MISS
    G2 -- Yes --> G4{"Gate 4: Fresh Evidence Supports Cached Answer?"}
    G4 -- No --> MISS
    G4 -- Yes --> SAFE["SAFE CACHE HIT (Serve without LLM)"]
```

### Plain-Language Breakdown of Each Gate
1. **Gate 1 — Query Similarity:** Is the rewritten standalone question semantically close to a previously answered question? (Standard vector ANN lookup).
2. **Gate 3 — Source-Version Match (Run early because it's O(1)):** Does every `doc_id` cited by the cached answer still have the exact same `version_hash` in the live document state? If even one doc was edited, **reject and mark stale**.
3. **ACL Check (Mandatory Security Gate):** Does the requesting user's `acl_tokens` satisfy the `required_acl_expr` of **every** document cited in that cached answer? If ACL resolution fails or lacks permission, **fail closed**.
4. **Gate 2 — Evidence Overlap:** Do the chunks freshly retrieved right now overlap meaningfully (by `chunk_id` / `doc_id` Jaccard or weighted overlap) with the chunks that produced the cached answer? This catches ambiguous queries where wording is similar but the retrieved facts shifted.
5. **Gate 4 — Fresh-Evidence Support (The Load-Bearing Safety Gate):** Does the freshly retrieved text actually entail/support the cached answer? Implemented in two tiers:
   - *Tier A (Fast, < 5ms):* Token/BM25/entity coverage + key-number/negation consistency check.
   - *Tier B (Borderline cases):* Lightweight local NLI / cross-encoder judge (e.g., DeBERTa-NLI or tiny local classifier), never a slow full LLM call.

---

## 3. Reverse Dependency Invalidation Flow (Stopping Stale Answers Instantly)

Traditional semantic caches rely on guessing a TTL (e.g., *"expire after 1 hour"*), which is either **too long** (serves stale answers for 59 minutes) or **too short** (destroys hit rate). Instead, we maintain a **Reverse Dependency Index**:

```mermaid
sequenceDiagram
    participant CMS as Source System (Confluence / S3 / Webhook)
    participant API as VeritasRoute Invalidation API
    participant IDX as Reverse Index (doc_id -> entry_ids)
    participant CACHE as Grounded Answer Cache
    participant CAG as CAG Domain Registry

    CMS->>API: POST /v1/events/doc-updated (doc_id="policy-42", new_version="v9", acls=["all"])
    API->>IDX: Lookup all cache entry_ids citing doc_id="policy-42"
    IDX-->>API: [entry_101, entry_204, entry_889]
    API->>CACHE: Mark ONLY [101, 204, 889] as INVALIDATED (keep rest of cache warm!)
    API->>CAG: Check if "policy-42" belongs to a preloaded CAG pack
    alt Belongs to CAG Pack
        CAG-->>API: Mark CAG pack dirty & trigger async prefix rebuild
    end
    API-->>CMS: 200 OK (invalidated=3, cag_rebuild_queued=true)
```

---

## 4. Bounded CAG KV-Cache Lane Flow (Milestone 2)

For **stable, bounded, uniformly-permitted domains** (e.g., company IT handbook, API reference, product FAQ under 32K tokens):

1. **Offline/Async Pack Build:** Documents in the domain are cleaned, deduplicated, and ordered into a canonical, deterministic **Prefix Block** (if the order changes by 1 byte, KV caches bust—so canonical sorting by `doc_id` is mandatory).
2. **Runtime Prefix Routing:** Queries classified into that domain send `[SYSTEM_PROMPT + CANONICAL_CAG_PREFIX]` followed by the user query to **vLLM** (`--enable-prefix-caching`) or **SGLang** (`RadixAttention`).
3. **KV Reuse:** The inference engine skips recomputing attention keys/values for the entire 32K prefix and only computes the tiny user suffix (~50 tokens).
4. **Gap Fallback:** If the prompt instructs the model to emit `[NEED_RETRIEVAL: <distilled_query>]` whenever an answer isn't fully contained in the preloaded pack, the router transparently executes the RAG fallback lane for the missing facts.

---

## 5. Shadow Mode Flow (Proving ROI Before Taking Risk)

Before an engineering team trusts *any* cache in production, they run **Shadow Mode**:

```mermaid
flowchart LR
    Q["Live User Query"] --> LIVE["Live RAG System (Serves User Normally - Zero Risk)"]
    Q --> SHADOW["Shadow Evaluator (Async Background)"]
    LIVE --> RESP["Actual Answer Returned to User"]
    SHADOW --> NAIVE["Simulate Naive Semantic Cache"]
    SHADOW --> GROUNDED["Simulate 4-Gate Grounded Cache"]
    RESP --> DIFF["Compare Against Live Answer + Fresh Evidence"]
    NAIVE --> DIFF
    GROUNDED --> DIFF
    DIFF --> REPORT["Report: Naive USR=24.3% vs Grounded USR=0.0% | Projected Savings=43%"]
```

This turns the pitch from *"trust these research papers"* into **their own audited numbers from 7 days of real traffic**.
