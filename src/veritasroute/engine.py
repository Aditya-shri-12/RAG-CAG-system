"""Core VeritasRoute orchestration engine wiring routing, 4-gate caching, and shadow eval."""

import hashlib
import logging
import time
import uuid
from collections.abc import Callable, Sequence

from veritasroute.adapters.llm_base import InferenceBackend
from veritasroute.adapters.retriever_base import RetrieverAdapter
from veritasroute.cache.embedder import DeterministicEmbedder
from veritasroute.cache.interfaces import CacheStore
from veritasroute.cache.invalidator import DocInvalidator, InvalidationResult
from veritasroute.config import Settings, get_settings
from veritasroute.domain.acl import is_user_authorized
from veritasroute.domain.gates import compute_fresh_evidence_support, evaluate_grounded_gates
from veritasroute.domain.models import (
    CacheEntry,
    CacheStatus,
    CagPack,
    GateReport,
    GateThresholds,
    NaiveCacheComparison,
    QueryRequest,
    QueryResponse,
    ReferentResolution,
    RetrievedChunk,
    RouteType,
    ShadowComparison,
    SourceRef,
    TraceSpan,
    UserContext,
)
from veritasroute.routing.cag_compiler import (
    CagDocumentLike,
    compile_cag_pack,
    extract_retrieval_gap,
)
from veritasroute.routing.referent_gate import resolve_referents
from veritasroute.routing.router import decide_route


def _chunk_text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


logger = logging.getLogger("veritasroute.engine")


class VeritasEngine:
    """Control-plane engine orchestrating referent resolution, routing, caching, and traces."""

    def __init__(
        self,
        store: CacheStore,
        retriever: RetrieverAdapter,
        llm: InferenceBackend,
        embedder: DeterministicEmbedder | None = None,
        settings: Settings | None = None,
        cag_domains: set[str] | None = None,
        cag_max_tokens: int = 32_000,
        cag_corpus_provider: Callable[[], Sequence[CagDocumentLike]] | None = None,
    ) -> None:
        self.store = store
        self.retriever = retriever
        self.llm = llm
        self.embedder = embedder or DeterministicEmbedder()
        self.settings = settings or get_settings()
        self.invalidator = DocInvalidator(store)
        self.thresholds = GateThresholds(
            query_sim=self.settings.gate_query_sim_threshold,
            evidence_overlap=self.settings.gate_evidence_overlap_threshold,
            fresh_support=self.settings.gate_support_threshold,
        )
        self._cag_domains: set[str] = set(cag_domains) if cag_domains else set()
        self._cag_max_tokens = cag_max_tokens
        self._cag_corpus_provider = cag_corpus_provider or getattr(retriever, "list_documents", None)
        self._cag_packs: dict[tuple[str, str], CagPack] = {}

    def enable_cag_domain(self, domain: str) -> None:
        """Register a bounded, stable domain for the CAG KV-cache prefix lane."""
        self._cag_domains.add(domain)

    def disable_cag_domain(self, domain: str) -> None:
        """Remove a domain from the CAG lane and drop its cached pack."""
        self._cag_domains.discard(domain)
        self._cag_packs = {k: v for k, v in self._cag_packs.items() if k[1] != domain}

    def list_cag_domains(self) -> list[str]:
        """Return sorted list of CAG-enabled domains."""
        return sorted(self._cag_domains)

    async def handle_query(self, req: QueryRequest) -> QueryResponse:
        """Process one user query through Referent Gate -> Router -> Grounded Cache / CAG / RAG."""
        t0 = time.perf_counter()
        request_id = str(uuid.uuid4())
        user_ctx = UserContext(
            user_id=req.user_id,
            acl_tokens=set(req.acl_tokens),
            tenant_id=req.tenant_id,
        )
        shadow_mode = self.settings.shadow_mode_default if req.shadow_mode is None else req.shadow_mode

        referent = resolve_referents(req.query, req.history)
        strict_webhook, _ = await self.store.get_domain_config(req.tenant_id, req.domain)
        cag_domains = set(self._cag_domains)
        if req.enable_cag:
            cag_domains.add(req.domain)
        route_decision = decide_route(
            referent,
            req.domain,
            strict_webhook_versioned=strict_webhook,
            cag_enabled_domains=cag_domains,
        )

        q_vec = self.embedder.embed(referent.canonical_query)

        # Milestone 2: Bounded CAG KV-cache Prefix Lane with Gap-Triggered RAG Fallback
        if route_decision.route == RouteType.CAG_LANE:
            cag_response = await self._execute_cag_lane(
                request_id=request_id,
                req=req,
                referent=referent,
                user_ctx=user_ctx,
                t0=t0,
                q_vec=q_vec,
            )
            if cag_response is not None:
                return cag_response

        # Optional Pre-Retrieval Cache (ONLY for domains explicitly marked strict_webhook_versioned)
        if route_decision.route == RouteType.PRE_CACHE and not shadow_mode:
            pre_candidates = await self.store.search_candidates(
                req.tenant_id, req.domain, q_vec, top_k=1, include_invalidated=False
            )
            if pre_candidates:
                cand, sim = pre_candidates[0]
                if sim >= self.thresholds.query_sim and cand.status == CacheStatus.ACTIVE:
                    acl_ok, _ = is_user_authorized(user_ctx, cand.required_acl_tokens)
                    live_vers = await self.retriever.get_doc_versions(
                        [s.doc_id for s in cand.cited_sources]
                    )
                    vers_ok = all(
                        live_vers.get(s.doc_id) == s.version_hash for s in cand.cited_sources
                    )
                    if acl_ok and vers_ok:
                        await self.store.increment_hit(cand.entry_id)
                        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                        await self._record_trace(
                            request_id, req, RouteType.PRE_CACHE, True, elapsed, cand.cited_sources, None
                        )
                        naive_pre = (
                            NaiveCacheComparison(
                                would_hit=True,
                                candidate_answer=cand.answer_text,
                                query_similarity=round(sim, 4),
                                is_stale_or_unsafe=False,
                            )
                            if (req.compare_naive or shadow_mode)
                            else None
                        )
                        if naive_pre is not None:
                            await self.store.log_shadow(
                                ShadowComparison(
                                    request_id=request_id,
                                    tenant_id=req.tenant_id,
                                    query=req.query,
                                    naive_would_hit=True,
                                    naive_is_unsafe=False,
                                    grounded_would_hit=True,
                                    grounded_is_unsafe=False,
                                )
                            )
                        return QueryResponse(
                            request_id=request_id,
                            answer=cand.answer_text,
                            canonical_query=referent.canonical_query,
                            was_rewritten=referent.was_rewritten,
                            cache_eligible=referent.cache_eligible,
                            route_taken=RouteType.PRE_CACHE,
                            cache_hit=True,
                            latency_ms=elapsed,
                            cited_sources=cand.cited_sources,
                            gate_report=None,
                            naive_comparison=naive_pre if req.compare_naive else None,
                        )

        # Standard Path: Run Retrieval first so Grounded Gates inspect live evidence + versions
        fresh_chunks = await self.retriever.retrieve(referent.canonical_query, user_ctx, top_k=4)

        active_candidates = (
            await self.store.search_candidates(
                req.tenant_id, req.domain, q_vec, top_k=3, include_invalidated=False
            )
            if referent.cache_eligible
            else []
        )

        # Gather live doc versions for both retrieved chunks and top cache candidates
        doc_ids_to_check = {c.doc_id for c in fresh_chunks}
        for cand, _ in active_candidates:
            doc_ids_to_check.update(s.doc_id for s in cand.cited_sources)
        live_doc_versions = await self.retriever.get_doc_versions(list(doc_ids_to_check))

        best_gate_report: GateReport | None = None
        matched_candidate: CacheEntry | None = None
        for cand, sim in active_candidates:
            report = evaluate_grounded_gates(
                query_similarity=sim,
                candidate=cand,
                fresh_chunks=fresh_chunks,
                live_doc_versions=live_doc_versions,
                user_ctx=user_ctx,
                thresholds=self.thresholds,
            )
            if best_gate_report is None:
                best_gate_report = report
            if report.passed:
                matched_candidate = cand
                best_gate_report = report
                break

        naive_comp: NaiveCacheComparison | None = None
        if req.compare_naive or shadow_mode:
            naive_comp = await self._evaluate_naive_counterfactual(
                req=req,
                q_vec=q_vec,
                fresh_chunks=fresh_chunks,
                live_doc_versions=live_doc_versions,
                user_ctx=user_ctx,
                referent_eligible=referent.cache_eligible,
            )

        # Serve grounded cache hit (unless shadow_mode is active)
        if matched_candidate is not None and best_gate_report is not None and not shadow_mode:
            await self.store.increment_hit(matched_candidate.entry_id)
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            await self._record_trace(
                request_id,
                req,
                RouteType.POST_GROUNDED_CACHE,
                True,
                elapsed,
                matched_candidate.cited_sources,
                best_gate_report,
                estimated_tokens_saved=max(40, len(matched_candidate.answer_text.split()) * 2),
            )
            if naive_comp is not None:
                await self.store.log_shadow(
                    ShadowComparison(
                        request_id=request_id,
                        tenant_id=req.tenant_id,
                        query=req.query,
                        naive_would_hit=naive_comp.would_hit,
                        naive_is_unsafe=naive_comp.is_stale_or_unsafe,
                        naive_unsafe_reason=naive_comp.unsafe_reason,
                        grounded_would_hit=True,
                        grounded_is_unsafe=False,
                        gate_report=best_gate_report,
                    )
                )
            return QueryResponse(
                request_id=request_id,
                answer=matched_candidate.answer_text,
                canonical_query=referent.canonical_query,
                was_rewritten=referent.was_rewritten,
                cache_eligible=referent.cache_eligible,
                route_taken=RouteType.POST_GROUNDED_CACHE,
                cache_hit=True,
                latency_ms=elapsed,
                cited_sources=matched_candidate.cited_sources,
                gate_report=best_gate_report,
                naive_comparison=naive_comp if req.compare_naive else None,
            )

        # Cache miss (or shadow mode): Execute RAG Lane generation
        messages = self._build_rag_messages(referent.canonical_query, fresh_chunks)
        gen_res = await self.llm.generate(messages)

        cited_sources = [
            SourceRef(
                doc_id=chunk.doc_id,
                version_hash=chunk.version_hash,
                chunk_id=chunk.chunk_id,
                chunk_hash=_chunk_text_hash(chunk.text),
            )
            for chunk in fresh_chunks[:2]
        ]

        if referent.cache_eligible and fresh_chunks:
            new_entry = CacheEntry(
                entry_id=str(uuid.uuid4()),
                tenant_id=req.tenant_id,
                domain=req.domain,
                canonical_query=referent.canonical_query,
                query_embedding=q_vec,
                answer_text=gen_res.text,
                cited_sources=cited_sources,
                required_acl_tokens=[list(c.acl_tokens) for c in fresh_chunks[:2]],
            )
            await self.store.store_entry(new_entry)
            for chunk in fresh_chunks[:2]:
                await self.store.set_doc_version(req.tenant_id, chunk.doc_id, chunk.version_hash)

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        await self._record_trace(
            request_id, req, RouteType.RAG_LANE, False, elapsed, cited_sources, best_gate_report
        )

        if naive_comp is not None:
            await self.store.log_shadow(
                ShadowComparison(
                    request_id=request_id,
                    tenant_id=req.tenant_id,
                    query=req.query,
                    naive_would_hit=naive_comp.would_hit,
                    naive_is_unsafe=naive_comp.is_stale_or_unsafe,
                    naive_unsafe_reason=naive_comp.unsafe_reason,
                    grounded_would_hit=matched_candidate is not None,
                    grounded_is_unsafe=False,
                    gate_report=best_gate_report,
                )
            )

        return QueryResponse(
            request_id=request_id,
            answer=gen_res.text,
            canonical_query=referent.canonical_query,
            was_rewritten=referent.was_rewritten,
            cache_eligible=referent.cache_eligible,
            route_taken=RouteType.RAG_LANE,
            cache_hit=False,
            latency_ms=elapsed,
            cited_sources=cited_sources,
            gate_report=best_gate_report,
            naive_comparison=naive_comp if req.compare_naive else None,
        )

    async def handle_doc_update(
        self,
        doc_id: str,
        new_version: str,
        tenant_id: str = "default",
    ) -> InvalidationResult:
        """Invalidate all cache entries citing ``doc_id`` in O(1) and mark affected CAG packs dirty."""
        for key, pack in self._cag_packs.items():
            if key[0] == tenant_id and doc_id in pack.doc_versions:
                pack.dirty = True
        return await self.invalidator.handle_doc_update(
            doc_id=doc_id, new_version=new_version, tenant_id=tenant_id
        )

    def _get_or_compile_cag_pack(self, tenant_id: str, domain: str) -> CagPack | None:
        if self._cag_corpus_provider is None:
            return None
        key = (tenant_id, domain)
        existing = self._cag_packs.get(key)
        if existing is not None and not existing.dirty:
            return existing
        compiled = compile_cag_pack(
            domain=domain,
            documents=self._cag_corpus_provider(),
            max_tokens=self._cag_max_tokens,
            tenant_id=tenant_id,
        )
        if compiled is None:
            self._cag_packs.pop(key, None)
            return None
        self._cag_packs[key] = compiled
        return compiled

    async def _execute_cag_lane(
        self,
        request_id: str,
        req: QueryRequest,
        referent: ReferentResolution,
        user_ctx: UserContext,
        t0: float,
        q_vec: list[float] | None = None,
    ) -> QueryResponse | None:
        """Run bounded CAG prefix inference and fall back to RAG if a context gap is signaled."""
        pack = self._get_or_compile_cag_pack(req.tenant_id, req.domain)
        if pack is None:
            logger.warning(
                "CAG lane requested for domain=%s tenant=%s but pack could not be compiled; falling through to RAG.",
                req.domain,
                req.tenant_id,
            )
            return None

        acl_ok, _ = is_user_authorized(user_ctx, pack.required_acl_tokens)
        if not acl_ok:
            logger.warning(
                "User=%s denied by ACL for CAG pack in domain=%s; falling through.",
                user_ctx.user_id,
                req.domain,
            )
            return None

        cag_messages = [
            {
                "role": "system",
                "content": (
                    "You are a precise enterprise assistant operating on a preloaded domain pack. "
                    "Answer ONLY using the facts below and cite [doc_id]. If the pack does not "
                    "contain the answer, respond ONLY with [NEED_RETRIEVAL: <standalone query>].\n\n"
                    f"{pack.prefix_text}"
                ),
            },
            {"role": "user", "content": f"Question: {referent.canonical_query}"},
        ]
        gen_res = await self.llm.generate(cag_messages, prefix_key=pack.prefix_key)
        gap_query = extract_retrieval_gap(gen_res.text)
        query_vec = q_vec if q_vec is not None else self.embedder.embed(referent.canonical_query)
        shadow_mode = self.settings.shadow_mode_default if req.shadow_mode is None else req.shadow_mode

        if gap_query is None:
            cited_sources = [
                SourceRef(
                    doc_id=doc_id,
                    version_hash=pack.doc_versions[doc_id],
                    chunk_id=f"{doc_id}:{pack.doc_versions[doc_id]}:0",
                )
                for doc_id in pack.doc_ids
            ]
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            await self._record_trace(
                request_id,
                req,
                RouteType.CAG_LANE,
                False,
                elapsed,
                cited_sources,
                None,
                cag_prefix_key=pack.prefix_key,
                cag_fallback_triggered=False,
            )
            naive_cag: NaiveCacheComparison | None = None
            if req.compare_naive or shadow_mode:
                cag_chunks = [
                    RetrievedChunk(
                        chunk_id=f"{doc_id}:{pack.doc_versions[doc_id]}:0",
                        doc_id=doc_id,
                        version_hash=pack.doc_versions[doc_id],
                        acl_tokens=pack.required_acl_tokens[idx],
                        text="",
                        score=1.0,
                    )
                    for idx, doc_id in enumerate(pack.doc_ids)
                ]
                naive_cag = await self._evaluate_naive_counterfactual(
                    req=req,
                    q_vec=query_vec,
                    fresh_chunks=cag_chunks,
                    live_doc_versions=pack.doc_versions,
                    user_ctx=user_ctx,
                    referent_eligible=referent.cache_eligible,
                )
                await self.store.log_shadow(
                    ShadowComparison(
                        request_id=request_id,
                        tenant_id=req.tenant_id,
                        query=req.query,
                        naive_would_hit=naive_cag.would_hit,
                        naive_is_unsafe=naive_cag.is_stale_or_unsafe,
                        naive_unsafe_reason=naive_cag.unsafe_reason,
                        grounded_would_hit=True,
                        grounded_is_unsafe=False,
                        gate_report=None,
                    )
                )
            return QueryResponse(
                request_id=request_id,
                answer=gen_res.text,
                canonical_query=referent.canonical_query,
                was_rewritten=referent.was_rewritten,
                cache_eligible=referent.cache_eligible,
                route_taken=RouteType.CAG_LANE,
                cache_hit=False,
                latency_ms=elapsed,
                cited_sources=cited_sources,
                gate_report=None,
                naive_comparison=naive_cag if req.compare_naive else None,
                cag_prefix_key=pack.prefix_key,
                cag_fallback_triggered=False,
            )

        # Gap detected in CAG pack -> execute live RAG fallback
        fresh_chunks = await self.retriever.retrieve(gap_query, user_ctx, top_k=4)
        rag_res = await self.llm.generate(self._build_rag_messages(gap_query, fresh_chunks))
        cited_sources = [
            SourceRef(
                doc_id=c.doc_id,
                version_hash=c.version_hash,
                chunk_id=c.chunk_id,
                chunk_hash=_chunk_text_hash(c.text),
            )
            for c in fresh_chunks[:2]
        ]
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        await self._record_trace(
            request_id,
            req,
            RouteType.RAG_LANE,
            False,
            elapsed,
            cited_sources,
            None,
            cag_prefix_key=pack.prefix_key,
            cag_fallback_triggered=True,
        )
        naive_gap: NaiveCacheComparison | None = None
        if req.compare_naive or shadow_mode:
            live_doc_versions = await self.retriever.get_doc_versions([c.doc_id for c in fresh_chunks])
            naive_gap = await self._evaluate_naive_counterfactual(
                req=req,
                q_vec=query_vec,
                fresh_chunks=fresh_chunks,
                live_doc_versions=live_doc_versions,
                user_ctx=user_ctx,
                referent_eligible=referent.cache_eligible,
            )
            await self.store.log_shadow(
                ShadowComparison(
                    request_id=request_id,
                    tenant_id=req.tenant_id,
                    query=req.query,
                    naive_would_hit=naive_gap.would_hit,
                    naive_is_unsafe=naive_gap.is_stale_or_unsafe,
                    naive_unsafe_reason=naive_gap.unsafe_reason,
                    grounded_would_hit=False,
                    grounded_is_unsafe=False,
                    gate_report=None,
                )
            )
        return QueryResponse(
            request_id=request_id,
            answer=rag_res.text,
            canonical_query=referent.canonical_query,
            was_rewritten=referent.was_rewritten,
            cache_eligible=referent.cache_eligible,
            route_taken=RouteType.RAG_LANE,
            cache_hit=False,
            latency_ms=elapsed,
            cited_sources=cited_sources,
            gate_report=None,
            naive_comparison=naive_gap if req.compare_naive else None,
            cag_prefix_key=pack.prefix_key,
            cag_fallback_triggered=True,
        )

    async def _evaluate_naive_counterfactual(
        self,
        req: QueryRequest,
        q_vec: list[float],
        fresh_chunks: list[RetrievedChunk],
        live_doc_versions: dict[str, str],
        user_ctx: UserContext,
        referent_eligible: bool,
    ) -> NaiveCacheComparison:
        """Simulate what a naive query-similarity-only cache (no 4 gates / no reverse index) does."""
        raw_q_vec = self.embedder.embed(req.query.strip())
        all_candidates = await self.store.search_candidates(
            req.tenant_id, req.domain, raw_q_vec, top_k=1, include_invalidated=True
        )
        if not all_candidates:
            # Also check canonical embedding in case wording differed slightly
            all_candidates = await self.store.search_candidates(
                req.tenant_id, req.domain, q_vec, top_k=1, include_invalidated=True
            )
        if not all_candidates:
            return NaiveCacheComparison(would_hit=False)

        cand, sim = all_candidates[0]
        if sim < self.thresholds.query_sim:
            return NaiveCacheComparison(would_hit=False, query_similarity=round(sim, 4))

        # Naive cache hits on similarity alone; check if serving it would actually be unsafe!
        reasons: list[str] = []
        if not referent_eligible:
            reasons.append("multi_turn_referent_mismatch")

        acl_ok, acl_detail = is_user_authorized(user_ctx, cand.required_acl_tokens)
        if not acl_ok:
            reasons.append(f"acl_leak:{acl_detail}")

        cand_vers = await self.retriever.get_doc_versions([s.doc_id for s in cand.cited_sources])
        merged_vers = {**live_doc_versions, **cand_vers}
        for src in cand.cited_sources:
            if merged_vers.get(src.doc_id) != src.version_hash:
                reasons.append(f"stale_doc:{src.doc_id}")
                break

        support, support_detail = compute_fresh_evidence_support(cand.answer_text, fresh_chunks)
        if support < self.thresholds.fresh_support or support_detail != "supported":
            reasons.append(f"unsupported_by_fresh_evidence:{support_detail}")

        return NaiveCacheComparison(
            would_hit=True,
            candidate_answer=cand.answer_text,
            query_similarity=round(sim, 4),
            is_stale_or_unsafe=bool(reasons),
            unsafe_reason="; ".join(reasons) if reasons else None,
        )

    @staticmethod
    def _build_rag_messages(query: str, chunks: list[RetrievedChunk]) -> list[dict[str, str]]:
        if not chunks:
            context_block = "(No authorized documents found.)"
        else:
            context_block = "\n".join(f"[{c.doc_id}] {c.text}" for c in chunks)
        return [
            {
                "role": "system",
                "content": (
                    "You are a precise enterprise assistant. Answer ONLY using the provided "
                    "source documents, preserve exact numbers, percentages, and durations from the "
                    "sources, and cite [doc_id]."
                ),
            },
            {
                "role": "user",
                "content": f"Context:\n{context_block}\n\nQuestion: {query}",
            },
        ]

    async def _record_trace(
        self,
        request_id: str,
        req: QueryRequest,
        route: RouteType,
        cache_hit: bool,
        latency_ms: float,
        cited_sources: list[SourceRef],
        gate_report: GateReport | None,
        estimated_tokens_saved: int = 0,
        cag_prefix_key: str | None = None,
        cag_fallback_triggered: bool = False,
    ) -> None:
        await self.store.log_trace(
            TraceSpan(
                request_id=request_id,
                tenant_id=req.tenant_id,
                domain=req.domain,
                route_taken=route,
                cache_hit=cache_hit,
                latency_ms=latency_ms,
                estimated_tokens_saved=estimated_tokens_saved,
                cited_doc_ids=[s.doc_id for s in cited_sources],
                gate_report=gate_report,
                cag_prefix_key=cag_prefix_key,
                cag_fallback_triggered=cag_fallback_triggered,
            )
        )
