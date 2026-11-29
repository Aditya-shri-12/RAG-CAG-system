# VeritasRoute

**Grounded Hybrid RAG + CAG Control Plane** — stop silent wrong/stale answers from naive semantic caches while cutting repetitive RAG generation cost and latency.

```text
User Query ─► Referent Gate ─► Hybrid Router ─┬─► Pre-Retrieval Cache (strict version-pinned domains)
                                              ├─► Live Retriever ─► 4-Gate Grounded Cache (Skip LLM safely)
                                              └─► Fallback RAG Lane ─► Store + Reverse Index (doc_id -> entries)
```

## Why This Exists (The Market Loophole)

Most semantic caching proxies (**GPTCache**, gateway similarity caches) match on **query embedding similarity alone**. In real RAG systems, that causes **15–51% Unsafe-Served Rate (USR)** when:
- Two similar questions need different evidence chunks
- A source document is updated or deleted while the old answer stays cached
- Multi-turn pronouns (*"what about the updated policy?"*) collide with prior answers
- User permissions (ACLs) change and cached answers leak restricted docs

**VeritasRoute** solves this as a drop-in control plane with:
- **4-Gate Grounded Answer Cache:** Query Similarity + Source-Version Match + Fail-Closed ACL Check + Evidence Overlap + Fresh-Evidence Support.
- **$O(1)$ Reverse Dependency Invalidation:** `POST /v1/events/doc-updated` marks *only* cache entries citing that `doc_id` invalid—no blind cache flushes or TTL guesswork.
- **Multi-Turn Referent Gate:** Resolves conversational pronouns before routing and prevents chat-ephemeral turns from polluting the cache.
- **Shadow Mode & USR Eval Harness:** Measures `Naive USR` vs. `Grounded USR` side-by-side before serving cached answers to users.
- **Built-in Interactive Demo UI (`/`):** Test cache hits, live doc edits, multi-turn drift, and ACL enforcement in your browser.
- **Production DevOps Ready:** Multi-stage non-root `Dockerfile`, `docker-compose.yml` (`app` + `redis`), `/health` & `/ready` probes, IP rate limiting, and GitHub Actions CI with an automated LLMOps USR safety gate.

---

## Quickstart (Zero Docker)

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --all-groups
uv run pytest -v
uv run python -m veritasroute.eval.runner --dataset tests/benchmarks/drift_and_multiturn.json --max-usr 0.01
uv run uvicorn veritasroute.api.app:app --reload
```

Open **`http://localhost:8000/`** to run the Interactive Demo UI.

## Quickstart (Docker + Redis)

```bash
docker compose up --build
```

See [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) for current verified status and next steps, [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for live hosting instructions, [docs/PRD.md](docs/PRD.md), [docs/SYSTEM_FLOW.md](docs/SYSTEM_FLOW.md), and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
