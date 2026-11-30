"""FastAPI application entrypoint for VeritasRoute proxy, webhooks, and Demo UI."""

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from veritasroute import __version__
from veritasroute.adapters.llm_base import InferenceBackend
from veritasroute.adapters.local_rag import LocalHybridRetriever, default_sample_documents
from veritasroute.adapters.openai_compat import DeterministicMockLLM, OpenAICompatBackend
from veritasroute.adapters.qdrant_rag import QdrantRetrieverAdapter
from veritasroute.adapters.retriever_base import RetrieverAdapter
from veritasroute.api.rate_limit import SlidingWindowRateLimiter
from veritasroute.cache.interfaces import CacheStore
from veritasroute.cache.redis_store import RedisCacheStore
from veritasroute.cache.sqlite_store import SQLiteCacheStore
from veritasroute.config import Settings, get_settings
from veritasroute.domain.models import ChatMessage, DocUpdateEvent, QueryRequest, QueryResponse
from veritasroute.engine import VeritasEngine
from veritasroute.eval.metrics import summarize_shadow_report

logger = logging.getLogger("veritasroute")
_UI_PATH = Path(__file__).resolve().parent.parent / "ui" / "index.html"


class OpenAIChatRequest(BaseModel):
    """Subset of OpenAI `/v1/chat/completions` payload for drop-in compatibility."""

    model: str = "veritasroute"
    messages: list[ChatMessage]
    domain: str = "general"
    user_id: str = "openai-sdk-user"
    acl_tokens: list[str] = Field(default_factory=lambda: ["public"])
    tenant_id: str = "default"
    enable_cag: bool = False


class CagDomainToggle(BaseModel):
    """Enable or disable the bounded CAG prefix lane for a domain."""

    domain: str
    enabled: bool = True


def _build_store(settings: Settings) -> CacheStore:
    if settings.cache_backend == "redis":
        return RedisCacheStore(redis_url=settings.redis_url)
    return SQLiteCacheStore(db_path=settings.sqlite_path)


def _build_retriever(settings: Settings) -> RetrieverAdapter:
    if settings.retriever_backend == "qdrant":
        return QdrantRetrieverAdapter(
            base_url=settings.qdrant_url,
            collection=settings.qdrant_collection,
            api_key=settings.qdrant_api_key,
        )
    return LocalHybridRetriever()


def _build_llm(settings: Settings) -> InferenceBackend:
    if settings.llm_provider == "gemini":
        key = (settings.gemini_api_key or settings.llm_api_key).strip()
        if key:
            return OpenAICompatBackend(
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                api_key=key,
                model=settings.llm_model,
                timeout_seconds=settings.llm_timeout_seconds,
                send_prefix_header=False,
                fallback_models=["gemini-flash-lite-latest", "gemini-3.5-flash-lite"],
            )
        logger.warning(
            "LLM_PROVIDER=gemini but GEMINI_API_KEY is empty; falling back to DeterministicMockLLM."
        )
        return DeterministicMockLLM()

    if settings.llm_provider == "openai_compat" and settings.llm_api_key.strip():
        return OpenAICompatBackend(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key.strip(),
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    return DeterministicMockLLM()


def create_app(
    settings: Settings | None = None,
    store: CacheStore | None = None,
    retriever: RetrieverAdapter | None = None,
    llm: InferenceBackend | None = None,
) -> FastAPI:
    """Create configured FastAPI app with injectable dependencies for tests and production."""
    cfg = settings or get_settings()
    logging.basicConfig(level=getattr(logging, cfg.log_level.upper(), logging.INFO))

    active_store = store or _build_store(cfg)
    active_retriever = retriever or _build_retriever(cfg)
    active_llm = llm or _build_llm(cfg)
    corpus_provider = getattr(active_retriever, "list_documents", None)
    engine = VeritasEngine(
        store=active_store,
        retriever=active_retriever,
        llm=active_llm,
        settings=cfg,
        cag_corpus_provider=corpus_provider,
    )
    limiter = SlidingWindowRateLimiter(max_requests_per_minute=cfg.rate_limit_rpm)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if isinstance(active_retriever, LocalHybridRetriever):
            for doc in active_retriever.list_documents():
                await active_store.set_doc_version("default", doc.doc_id, doc.version_hash)
        yield

    app = FastAPI(title="VeritasRoute", version=__version__, lifespan=lifespan)
    app.state.engine = engine
    app.state.retriever = active_retriever
    app.state.limiter = limiter
    app.state.settings = cfg

    @app.middleware("http")
    async def structured_logging_middleware(request: Request, call_next: Any) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        t0 = time.perf_counter()
        response: Response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        response.headers["X-Request-ID"] = req_id
        logger.info(
            json.dumps(
                {
                    "request_id": req_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "latency_ms": elapsed_ms,
                }
            )
        )
        return response

    def _enforce_rate_limit(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        allowed, retry_after = limiter.allow(client_ip)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded for live demo protection.",
                headers={"Retry-After": str(retry_after)},
            )

    @app.get("/", response_class=HTMLResponse)
    async def demo_ui() -> HTMLResponse:
        if not _UI_PATH.exists():
            return HTMLResponse("<h1>VeritasRoute API</h1><p>UI asset not found.</p>")
        return HTMLResponse(_UI_PATH.read_text(encoding="utf-8"))

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/ready")
    async def ready() -> JSONResponse:
        try:
            ok = await active_store.ping()
        except Exception as exc:  # pragma: no cover - defensive health probe
            return JSONResponse(status_code=503, content={"status": "not_ready", "error": str(exc)})
        if not ok:
            return JSONResponse(status_code=503, content={"status": "not_ready"})
        active_llm_label = (
            "mock"
            if isinstance(active_llm, DeterministicMockLLM)
            else f"{cfg.llm_provider}:{cfg.llm_model}"
        )
        return JSONResponse(
            status_code=200,
            content={
                "status": "ready",
                "cache_backend": cfg.cache_backend,
                "retriever_backend": cfg.retriever_backend,
                "llm_provider": active_llm_label,
            },
        )

    @app.post("/v1/query", response_model=QueryResponse)
    async def query_endpoint(payload: QueryRequest, request: Request) -> QueryResponse:
        _enforce_rate_limit(request)
        try:
            return await engine.handle_query(payload)
        except httpx.HTTPStatusError as exc:
            err_msg = exc.response.text[:300]
            logger.error("Query failed due to upstream LLM status %s: %s", exc.response.status_code, err_msg)
            raise HTTPException(
                status_code=503,
                detail=f"Upstream LLM Provider Unavailable ({exc.response.status_code}): {err_msg}",
            ) from exc
        except httpx.RequestError as exc:
            logger.error("Query failed due to upstream LLM connection error: %s", exc)
            raise HTTPException(
                status_code=503,
                detail=f"Cannot reach Upstream LLM Provider: {exc}",
            ) from exc

    @app.post("/v1/chat/completions")
    async def openai_chat_completions(payload: OpenAIChatRequest, request: Request) -> JSONResponse:
        _enforce_rate_limit(request)
        if not payload.messages:
            raise HTTPException(status_code=400, detail="messages cannot be empty")
        user_query = payload.messages[-1].content
        history = payload.messages[:-1]
        try:
            res = await engine.handle_query(
                QueryRequest(
                    query=user_query,
                    domain=payload.domain,
                    history=history,
                    user_id=payload.user_id,
                    acl_tokens=payload.acl_tokens,
                    tenant_id=payload.tenant_id,
                    enable_cag=payload.enable_cag,
                )
            )
        except httpx.HTTPStatusError as exc:
            err_msg = exc.response.text[:300]
            logger.error("Chat completion failed due to upstream LLM status %s: %s", exc.response.status_code, err_msg)
            raise HTTPException(
                status_code=503,
                detail=f"Upstream LLM Provider Unavailable ({exc.response.status_code}): {err_msg}",
            ) from exc
        except httpx.RequestError as exc:
            logger.error("Chat completion failed due to upstream LLM connection error: %s", exc)
            raise HTTPException(
                status_code=503,
                detail=f"Cannot reach Upstream LLM Provider: {exc}",
            ) from exc
        body = {
            "id": f"chatcmpl-{res.request_id}",
            "object": "chat.completion",
            "model": payload.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": res.answer},
                    "finish_reason": "stop",
                }
            ],
            "veritasroute": {
                "route_taken": res.route_taken.value,
                "cache_hit": res.cache_hit,
                "latency_ms": res.latency_ms,
                "cited_sources": [s.model_dump() for s in res.cited_sources],
            },
        }
        return JSONResponse(
            content=body,
            headers={
                "X-Veritas-Route": res.route_taken.value,
                "X-Veritas-Cache-Hit": str(res.cache_hit).lower(),
            },
        )

    @app.get("/v1/docs")
    async def list_docs() -> dict[str, Any]:
        if isinstance(active_retriever, LocalHybridRetriever):
            docs = [d.model_dump() for d in active_retriever.list_documents()]
            return {"documents": docs, "backend": "local"}
        return {"documents": [], "backend": cfg.retriever_backend}

    @app.post("/v1/domains/cag")
    async def toggle_cag_domain(payload: CagDomainToggle) -> dict[str, Any]:
        if payload.enabled:
            engine.enable_cag_domain(payload.domain)
        else:
            engine.disable_cag_domain(payload.domain)
        return {"cag_domains": engine.list_cag_domains()}

    @app.post("/v1/events/doc-updated")
    async def doc_updated_webhook(event: DocUpdateEvent) -> dict[str, Any]:
        updated = (
            active_retriever.bump_document(
                doc_id=event.doc_id,
                new_text=event.new_text,
                new_version=event.new_version,
                new_acl_tokens=event.new_acl_tokens,
            )
            if isinstance(active_retriever, LocalHybridRetriever)
            else None
        )
        target_version = (
            updated.version_hash
            if updated is not None
            else (event.new_version or "v-external")
        )
        inv = await engine.handle_doc_update(
            doc_id=event.doc_id,
            new_version=target_version,
            tenant_id=event.tenant_id,
        )
        return {
            "doc_id": inv.doc_id,
            "new_version": inv.new_version,
            "invalidated_count": len(inv.invalidated_entry_ids),
            "invalidated_entry_ids": inv.invalidated_entry_ids,
        }

    @app.get("/v1/shadow/report")
    async def shadow_report(tenant_id: str = "default", limit: int = 100) -> dict[str, Any]:
        comparisons = await active_store.list_shadows(tenant_id=tenant_id, limit=limit)
        summary = summarize_shadow_report(comparisons)
        return {
            "summary": summary.model_dump(),
            "recent": [c.model_dump() for c in comparisons[:15]],
        }

    @app.post("/v1/demo/reset")
    async def demo_reset() -> dict[str, str]:
        await active_store.clear_all()
        if isinstance(active_retriever, LocalHybridRetriever):
            for doc in default_sample_documents():
                active_retriever.upsert_document(doc)
                await active_store.set_doc_version("default", doc.doc_id, doc.version_hash)
        return {"status": "reset_complete"}

    return app


app = create_app()
