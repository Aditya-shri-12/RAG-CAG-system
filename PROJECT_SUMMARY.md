# VeritasRoute — Living Project Summary & Roadmap

> **Auto-Update Policy:** Per [AGENTS.md](AGENTS.md) Rule 10, this report **must** be updated after every non-trivial code, config, architecture, or DevOps change once verification passes.

---

## 1. Current Verified Snapshot

- **Last Updated:** `2026-11-29`
- **Current Stage:** **Milestone 2 Complete** (Full Hybrid RAG + Grounded Cache + Bounded CAG Prefix Lane + Demo UI + Production Basics DevOps Pack)
- **Quality & Safety Baseline:**
  - `uv run ruff check .` — `All checks passed!`
  - `uv run pyright` — `0 errors, 0 warnings, 0 informations`
  - `uv run pytest -v` — `16 passed` (unit + E2E integration tests including deterministic CAG prefix packing, ACL isolation, gap-triggered RAG fallback, and dirty pack rebuild; `RedisCacheStore` tested with `_FakeAsyncRedis`)
  - `uv run python -m veritasroute.eval.runner --dataset tests/benchmarks/drift_and_multiturn.json --max-usr 0.01` *(offline deterministic benchmark)* — `Naive USR: 66.67%` vs. `Grounded USR: 0.00%`, `Unsafe Blocked: 2`, `VERDICT: PASS`
  - Knowledge Graph (`graphify-out/`): `GRAPH_REPORT.md`, `graph.json`, `graph.html`

---

## 2. What We Have Done

### Architecture & Specifications
- Locked dual-profile architecture ([docs/PRD.md](docs/PRD.md), [docs/SYSTEM_FLOW.md](docs/SYSTEM_FLOW.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)):
  - **Profile A (Local Dev / CI):** Zero-Docker `uv` + `SQLite (WAL)` + NumPy cosine index + `DeterministicMockLLM` / optional Ollama or OpenAI-compatible API.
  - **Profile B (Production Containerized):** Docker Compose (`veritasroute` + `redis:7-alpine`) + Linux GPU override (`deploy/docker-compose.gpu.yml` with `vLLM --enable-prefix-caching`).
- Locked repository engineering and safety invariants in [AGENTS.md](AGENTS.md).

### Implemented Core Modules (`src/veritasroute/`)
- **Pure Domain Core:**
  - `domain/models.py` — `RetrievedChunk`, `UserContext`, `SourceRef`, `CacheEntry`, `CagPack`, `GateReport`, `TraceSpan`, `ShadowComparison`.
  - `domain/acl.py` — Fail-closed per-cited-document ACL verification.
  - `domain/gates.py` — 4-Gate Grounded Validator (Query Similarity, Source-Version Match, Fail-Closed ACLs, Evidence Overlap, and Lexical/Numeric/Polarity Support).
- **Hybrid Routing & Bounded CAG Prefix Lane:**
  - `routing/referent_gate.py` — Rewrites conversational pronouns against prior user topic anchors and marks chat-meta turns `cache_eligible=False`.
  - `routing/cag_compiler.py` — Pure deterministic CAG domain packer (`compile_cag_pack`) with uniform-ACL isolation, token ceiling enforcement, and `[NEED_RETRIEVAL: ...]` gap extractor.
  - `routing/router.py` — Routes across `PRE_CACHE`, `CAG_LANE`, `POST_GROUNDED_CACHE`, and `RAG_LANE`.
- **Dual Cache Stores & $O(1)$ Invalidation:**
  - `cache/embedder.py`, `cache/interfaces.py`, `cache/sqlite_store.py`, `cache/redis_store.py`, and `cache/invalidator.py` supporting $O(1)$ `doc_id -> entry_ids` invalidation and CAG pack dirty-marking on document edits.
- **Adapters, Shadow Eval, FastAPI Proxy & Demo UI:**
  - `adapters/local_rag.py`, `adapters/openai_compat.py` (`DeterministicMockLLM` supporting both RAG & CAG gap simulation + `OpenAICompatBackend`), `engine.py`.
  - `eval/metrics.py`, `eval/shadow.py`, `eval/runner.py`.
  - `api/app.py` (`/`, `/health`, `/ready`, `/v1/query`, `/v1/chat/completions`, `/v1/domains/cag`, `/v1/events/doc-updated`, `/v1/shadow/report`), `api/rate_limit.py`, and `ui/index.html` (including presets `1`–`6b` for Grounded Cache, Drift Trap, Multi-Turn, ACL Guard, CAG Hit, and CAG-to-RAG Gap Fallback).

### DevOps Basics & GPU Profile
- Multi-stage non-root [Dockerfile](Dockerfile), [.dockerignore](.dockerignore), [docker-compose.yml](docker-compose.yml), [deploy/docker-compose.gpu.yml](deploy/docker-compose.gpu.yml), [.github/workflows/ci.yml](.github/workflows/ci.yml), and [.env.example](.env.example).

---

## 3. Next Steps (Prioritized Roadmap)

### Immediate (Git, CI & Live Resume Deployment)
1. **Initialize Git & Push to GitHub:** Run `git init`, create initial commit, attach your GitHub remote, and push so `.github/workflows/ci.yml` (`quality-and-usr-gate` + `docker-build-check`) runs on Ubuntu runners.
2. **Wire Live LLM API & Test Browser UI:** Set `LLM_PROVIDER=openai_compat` (e.g., Groq or Gemini free tier) in `.env` and test presets `1`–`6b` live at `http://127.0.0.1:8000/`.
3. **Deploy Public Live URL:** Host via Docker on Render, Hugging Face Docker Spaces, or a Linux VPS behind Caddy HTTPS (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).

### Milestone 3 (External Adapters & Real GPU Benchmarks)
4. **External Retriever Adapters:** Add `Qdrant` / `pgvector` implementations of `RetrieverAdapter`.
5. **Ephemeral Linux GPU CAG Benchmark:** Run `deploy/docker-compose.gpu.yml` on an on-demand Linux GPU pod (`vLLM --enable-prefix-caching`) and record real TTFT latency gains vs. RAG baseline.
6. **Optional NLI Scorer for Gate 4:** Plug in a lightweight local cross-encoder/NLI option alongside lexical/numeric verification.

---

## 4. Change Log

| Date | Milestone / Scope | Summary of Changes | Verified Checks |
| :--- | :--- | :--- | :--- |
| `2026-11-29` | M0 + M1 + DevOps + UI + Graphify | Scaffolded control plane, SQLite + Redis stores, 4-gate validator, fail-closed ACLs, referent gate, shadow eval CLI, Demo UI, Dockerfile/Compose/CI, and initial `graphify` graph. | `ruff` pass, `pyright` 0 errors, `pytest` 13 passed, USR benchmark `0.00%` (`PASS`) |
| `2026-11-29` | Living Report & Governance | Created `PROJECT_SUMMARY.md`, added auto-update mandate to `AGENTS.md`, linked in `README.md`, and updated `graphify-out/`. | `ruff` pass, `pyright` 0 errors, `pytest` 13 passed, USR benchmark `0.00%` (`PASS`) |
| `2026-11-29` | Milestone 2: Bounded CAG Lane + Gap Fallback + GPU Compose | Implemented `routing/cag_compiler.py`, wired `CAG_LANE` + `[NEED_RETRIEVAL]` RAG fallback into `engine.py` and `DeterministicMockLLM`, added `/v1/domains/cag`, Demo UI presets `6a`/`6b`, `deploy/docker-compose.gpu.yml`, and `test_cag_compiler.py`. | `ruff` pass, `pyright` 0 errors, `pytest` 16 passed, USR benchmark `0.00%` (`PASS`) |
