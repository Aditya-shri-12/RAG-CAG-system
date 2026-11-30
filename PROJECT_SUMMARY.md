# VeritasRoute — Living Project Summary & Roadmap

> **Auto-Update Policy:** Per [AGENTS.md](AGENTS.md) Rule 10, this report **must** be updated after every non-trivial code, config, architecture, or DevOps change once verification passes.

---

## 1. Current Verified Snapshot

- **Last Updated:** `2026-11-30`
- **Current Stage:** **Milestone 3 Core & Security Hardening Complete** (Gemini API Provider + Qdrant REST Adapter + 30-Query Benchmark + Comprehensive Bug Fixes Across Domain, Storage, and UI)
- **Quality & Safety Baseline:**
  - `uv run ruff check .` — `All checks passed!`
  - `uv run pyright` — `0 errors, 0 warnings, 0 informations`
  - `uv run pytest -v` — `24 passed` (including upstream 503 status translation, empty hash rejection, contraction polarity flips, extended number mapping, multi-gap extraction, and threshold validation)
  - `uv run python -m veritasroute.eval.runner --dataset tests/benchmarks/drift_and_multiturn.json --max-usr 0.01` *(offline deterministic benchmark)* — `Total Queries: 30`, `Naive Hits: 15 (Unsafe: 10, USR: 66.67%)`, `Grounded Hits: 6 (Unsafe: 0, USR: 0.00%)`, `Unsafe Blocked: 10`, `VERDICT: PASS`
  - Knowledge Graph (`graphify-out/`): `GRAPH_REPORT.md`, `graph.json`, `graph.html`

---

## 2. What We Have Done

### Architecture & Specifications
- Locked dual-profile architecture ([docs/PRD.md](docs/PRD.md), [docs/SYSTEM_FLOW.md](docs/SYSTEM_FLOW.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)) and mandatory invariants in [AGENTS.md](AGENTS.md).

### Implemented Core Modules (`src/veritasroute/`)
- **Pure Domain Core:**
  - `domain/models.py` — `RetrievedChunk`, `UserContext`, `SourceRef`, `CacheEntry`, `CagPack`, `GateReport`, `TraceSpan`, `ShadowComparison`.
  - `domain/acl.py` — Fail-closed per-cited-document ACL verification.
  - `domain/gates.py` — 4-Gate Grounded Validator with rank-aware evidence overlap (`top1_match`), number-word normalization (`fourteen` ↔ `14`), light inflection stemming, and polarity-flip blocking.
- **Hybrid Routing & Bounded CAG Prefix Lane:**
  - `routing/referent_gate.py`, `routing/cag_compiler.py`, `routing/router.py`.
- **Dual Cache Stores & $O(1)$ Invalidation:**
  - `cache/embedder.py`, `cache/interfaces.py`, `cache/sqlite_store.py`, `cache/redis_store.py`, `cache/invalidator.py`.
- **Adapters (Local, Qdrant & Gemini/OpenAI-Compat):**
  - `adapters/local_rag.py` (fixed negative-IDF BM25 floor on small ACL-filtered corpora).
  - `adapters/qdrant_rag.py` (`QdrantRetrieverAdapter` via `httpx` REST `/points/query` & `/points/scroll` with fail-closed tenant + ACL payload pre-filtering).
  - `adapters/openai_compat.py` (`DeterministicMockLLM` + `OpenAICompatBackend` supporting `LLM_PROVIDER=gemini` with `GEMINI_API_KEY` and safe fallback when key is unset).
- **Eval, FastAPI Proxy & Demo UI:**
  - `eval/metrics.py`, `eval/shadow.py`, `eval/runner.py`, `api/app.py`, `api/rate_limit.py`, and `ui/index.html`.
  - Expanded `tests/benchmarks/drift_and_multiturn.json` to 34 steps (28 queries + 6 drift/ACL updates).

### DevOps Basics & GPU Profile
- Multi-stage non-root [Dockerfile](Dockerfile), [docker-compose.yml](docker-compose.yml), [deploy/docker-compose.gpu.yml](deploy/docker-compose.gpu.yml), [.github/workflows/ci.yml](.github/workflows/ci.yml), [.env.example](.env.example), and local gitignored `.env`.

---

## 3. Next Steps (Prioritized Roadmap)

### Immediate (Live Testing & Public Resume Link)
1. **Paste Your Gemini Key in `.env` & Live Test:** Add your key to `GEMINI_API_KEY=` in `.env`, run `uv run uvicorn veritasroute.api.app:app --reload`, and exercise presets `1`–`6b` at `http://127.0.0.1:8000/`.
2. **Commit & Push Updates to GitHub:** Push these Milestone 3 upgrades to `origin/main` and confirm `.github/workflows/ci.yml` passes (`quality-and-usr-gate` + `docker-build-check`).
3. **Deploy Public Live URL:** Host via Docker on Render, Hugging Face Docker Spaces, or a Linux VPS behind Caddy HTTPS (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).

### Future Enhancements (When Needed)
4. **Ephemeral Linux GPU CAG Benchmark:** Run `deploy/docker-compose.gpu.yml` (`vLLM --enable-prefix-caching`) on an on-demand Linux GPU pod and record real TTFT latency gains vs. RAG baseline.
5. **Optional Cross-Encoder/NLI Scorer for Gate 4:** Add an optional local NLI model backend behind Gate 4 for long-form semantic entailment beyond lexical/numeric matching.

---

## 4. Change Log

| Date | Milestone / Scope | Summary of Changes | Verified Checks |
| :--- | :--- | :--- | :--- |
| `2026-11-29` | M0 + M1 + DevOps + UI + Graphify | Scaffolded control plane, SQLite + Redis stores, 4-gate validator, fail-closed ACLs, referent gate, shadow eval CLI, Demo UI, Dockerfile/Compose/CI, and initial `graphify` graph. | `ruff` pass, `pyright` 0 errors, `pytest` 13 passed, USR benchmark `0.00%` (`PASS`) |
| `2026-11-29` | Living Report & Governance | Created `PROJECT_SUMMARY.md`, added auto-update mandate to `AGENTS.md`, linked in `README.md`, and updated `graphify-out/`. | `ruff` pass, `pyright` 0 errors, `pytest` 13 passed, USR benchmark `0.00%` (`PASS`) |
| `2026-11-29` | Milestone 2: Bounded CAG Lane + Gap Fallback + GPU Compose | Implemented `routing/cag_compiler.py`, wired `CAG_LANE` + `[NEED_RETRIEVAL]` RAG fallback, `/v1/domains/cag`, Demo UI presets `6a`/`6b`, and `deploy/docker-compose.gpu.yml`. | `ruff` pass, `pyright` 0 errors, `pytest` 16 passed, USR benchmark `0.00%` (`PASS`) |
| `2026-11-29` | Milestone 3: Gemini API + Qdrant Adapter + Gate 4 Hardening + 28-Query Eval | Added `LLM_PROVIDER=gemini` + `.env`, `QdrantRetrieverAdapter`, rank-aware `top1_match` & number-word/stem Gate 4 hardening, fixed `LocalHybridRetriever` negative-IDF floor, and expanded benchmark to 28 queries. | `ruff` pass, `pyright` 0 errors, `pytest` 19 passed, 28-query USR benchmark `0.00%` (`PASS`) |
| `2026-11-30` | Bug Remediation & Security Hardening (BUG-001 through BUG-030) | Multi-tenant shadow isolation (`tenant_id`), Gate 2 empty hash rejection, Gate 4 contraction polarity (`won't`/`can't`) & extended number words, CAG multi-gap extraction & zero-token ceiling, threshold bounds validation, Qdrant payload scroll compatibility, and UI XSS escaping. | `ruff` pass, `pyright` 0 errors, `pytest` 23 passed, 30-query USR benchmark `0.00%` (`PASS`) |
| `2026-11-30` | Resilience & UI Error Observability | Added automatic fallback retry (`gemini-flash-lite-latest` / `gemini-3.5-flash-lite`) for upstream 503/429 spikes, translated raw ASGI errors to clean HTTP 503, and added prominent UI Error Alert banner + scroll-to-card and button state handling. | `ruff` pass, `pyright` 0 errors, `pytest` 24 passed, 30-query USR benchmark `0.00%` (`PASS`) |
