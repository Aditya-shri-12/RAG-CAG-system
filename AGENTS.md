# VeritasRoute — Repository Rules & Engineering Instructions

These rules govern every architectural decision, code change, and verification run in this repository.

## 1. Non-Negotiable Safety & Correctness Invariants

1. **Fail-Closed ACL Rule (Zero Leakage):**
   - Never serve a cached answer or CAG prefix unless `user_ctx` is present, authenticated, and explicitly satisfies **all** `acl_tokens` of every cited source document.
   - If ACL evaluation errors or `user_ctx` is missing, bypass caches and fail closed.
   - **Forbidden:** Hashing `user_id` or raw group lists into a blind cache key as a substitute for per-doc ACL verification.

2. **No Unvalidated Semantic Hits:**
   - Post-retrieval cache reuse **must** pass all 4 gates: Query Similarity, Source-Version Match, Evidence Overlap, and Fresh-Evidence Support (plus ACL pass).
   - Pre-retrieval cache reuse is **forbidden** unless the domain is explicitly registered as `strict_webhook_versioned=True` and has an active `VersionLedger` stamp.

3. **Multi-Turn Isolation:**
   - Never cache raw multi-turn prompts without passing through `referent_gate.py`.
   - If a turn depends on prior assistant text rather than corpus facts, force `cache_eligible = False`.

## 2. Engineering & Code Quality Rules

4. **Keep Pure Logic Pure:**
   - `domain/gates.py`, `domain/acl.py`, and `routing/router.py` must remain pure functions over Pydantic models with zero network or DB calls.

5. **Adapter Boundary Discipline:**
   - Core routing/caching code must depend on `Protocol` interfaces (`RetrieverAdapter`, `CacheStore`, `InferenceBackend`), never concrete DB/HTTP clients directly.

6. **Simplicity & No Duplication:**
   - Do not build speculative abstractions or duplicate gate/scoring logic across files.

## 3. Gravitas Verification & Evidence Rules

7. **Ground Before Mutating:** Read target files, interfaces, and tests before editing.
8. **Evidence Over Claims:** Report only exact command outputs observed after the final edit. Label mocked/deterministic benchmarks explicitly as offline/deterministic.
9. **Required Checks Before Completion:**
   - `uv run ruff check .` (0 errors)
   - `uv run pyright` (0 errors)
   - `uv run pytest -v` (all passing)
   - `uv run python -m veritasroute.eval.runner --dataset tests/benchmarks/drift_and_multiturn.json --max-usr 0.01`

10. **Living Summary & Knowledge Graph Sync (Mandatory):**
   - After every non-trivial code, config, architecture, or DevOps change passes verification, update [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) (Current Verified Snapshot, What We Have Done, Next Steps, and a new Change Log row with observed check outputs).
   - When files or module relationships change, refresh the persistent graph incrementally via `/graphify --update`.
