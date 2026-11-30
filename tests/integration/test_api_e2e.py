"""End-to-end integration tests for FastAPI proxy, Demo UI, webhooks, ACLs, and Shadow Report."""

from typing import Any

import httpx
from fastapi.testclient import TestClient

from veritasroute.adapters.local_rag import LocalHybridRetriever
from veritasroute.adapters.openai_compat import DeterministicMockLLM
from veritasroute.api.app import create_app
from veritasroute.cache.sqlite_store import SQLiteCacheStore
from veritasroute.config import Settings


def _test_client(rate_limit_rpm: int = 60) -> TestClient:
    settings = Settings(
        cache_backend="sqlite",
        sqlite_path=":memory:",
        llm_provider="mock",
        rate_limit_rpm=rate_limit_rpm,
    )
    app = create_app(
        settings=settings,
        store=SQLiteCacheStore(":memory:"),
        retriever=LocalHybridRetriever(),
        llm=DeterministicMockLLM(),
    )
    return TestClient(app)


def test_health_ready_and_demo_ui() -> None:
    with _test_client() as client:
        assert client.get("/").status_code == 200
        assert "VeritasRoute" in client.get("/").text
        assert client.get("/health").json()["status"] == "ok"
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"


def test_end_to_end_cache_hit_drift_invalidation_and_acl_isolation() -> None:
    with _test_client() as client:
        # 1. Cold query -> RAG miss -> caches 14-day answer
        r1 = client.post(
            "/v1/query",
            json={"query": "What is the refund window for the Enterprise Plan?", "domain": "general"},
        ).json()
        assert not r1["cache_hit"]
        assert "14 days" in r1["answer"]

        # 2. Paraphrased repeat -> Grounded cache hit (LLM skipped)
        r2 = client.post(
            "/v1/query",
            json={"query": "Enterprise Plan refund window?", "domain": "general"},
        ).json()
        assert r2["cache_hit"]
        assert r2["route_taken"] == "post_grounded_cache"
        assert "14 days" in r2["answer"]

        # 3. Document edit via webhook -> O(1) reverse invalidation
        inv = client.post(
            "/v1/events/doc-updated",
            json={
                "doc_id": "policy-refund",
                "new_text": "Enterprise Plan customers now get a 30-day refund window.",
            },
        ).json()
        assert inv["invalidated_count"] >= 1

        # 4. Repeat query -> Grounded cache blocks stale 14-day answer and serves fresh 30-day answer
        r3 = client.post(
            "/v1/query",
            json={"query": "What is the refund window for the Enterprise Plan?", "domain": "general"},
        ).json()
        assert not r3["cache_hit"]
        assert "30-day" in r3["answer"]
        assert r3["naive_comparison"]["would_hit"] is True
        assert r3["naive_comparison"]["is_stale_or_unsafe"] is True

        # 5. ACL check: admin gets restricted security runbook; guest must NOT get cached admin answer
        sec_admin = client.post(
            "/v1/query",
            json={
                "query": "How fast must P1 data breaches be reported?",
                "domain": "security",
                "user_id": "sec-admin",
                "acl_tokens": ["dept:sec", "role:admin"],
            },
        ).json()
        assert "30 minutes" in sec_admin["answer"]

        guest = client.post(
            "/v1/query",
            json={
                "query": "How fast must P1 data breaches be reported?",
                "domain": "security",
                "user_id": "guest",
                "acl_tokens": ["public"],
            },
        ).json()
        assert not guest["cache_hit"]
        assert "30 minutes" not in guest["answer"]

        # 6. Shadow report confirms Naive USR > 0 while Grounded USR == 0
        report = client.get("/v1/shadow/report").json()["summary"]
        assert report["naive_usr"] > 0.0
        assert report["grounded_usr"] == 0.0
        assert report["unsafe_hits_blocked"] >= 1


def test_openai_compat_and_rate_limiter() -> None:
    with _test_client(rate_limit_rpm=2) as client:
        r = client.post(
            "/v1/chat/completions",
            json={
                "model": "veritasroute",
                "messages": [{"role": "user", "content": "What is the Enterprise uptime SLA?"}],
            },
        )
        assert r.status_code == 200
        assert "99.95%" in r.json()["choices"][0]["message"]["content"]
        assert r.headers["X-Veritas-Cache-Hit"] == "false"

        r2 = client.post(
            "/v1/chat/completions",
            json={
                "model": "veritasroute",
                "messages": [{"role": "user", "content": "Enterprise uptime SLA?"}],
            },
        )
        assert r2.status_code == 200
        assert r2.headers["X-Veritas-Cache-Hit"] == "true"

        r3 = client.post(
            "/v1/query",
            json={"query": "Should be rate limited"},
        )
        assert r3.status_code == 429


def test_cag_lane_prefix_hit_gap_fallback_and_doc_rebuild() -> None:
    with _test_client() as client:
        tog = client.post("/v1/domains/cag", json={"domain": "general", "enabled": True})
        assert tog.status_code == 200
        assert "general" in tog.json()["cag_domains"]

        # 1. CAG hit inside preloaded general domain pack (no retrieval)
        cag_hit = client.post(
            "/v1/query",
            json={"query": "What is the Enterprise uptime SLA?", "domain": "general"},
        ).json()
        assert cag_hit["route_taken"] == "cag_lane"
        assert cag_hit["cag_fallback_triggered"] is False
        assert cag_hit["cag_prefix_key"].startswith("cag:default:general:")
        assert "99.95%" in cag_hit["answer"]
        initial_prefix = cag_hit["cag_prefix_key"]

        # 2. Cross-domain gap -> CAG signals [NEED_RETRIEVAL] -> falls back to RAG lane
        gap = client.post(
            "/v1/query",
            json={
                "query": "What CI checks are required before production deployment?",
                "domain": "general",
            },
        ).json()
        assert gap["route_taken"] == "rag_lane"
        assert gap["cag_fallback_triggered"] is True
        assert gap["cag_prefix_key"] == initial_prefix
        assert "CI lint" in gap["answer"]

        # 3. Updating a doc inside CAG domain marks pack dirty and updates prefix_key cleanly
        client.post(
            "/v1/events/doc-updated",
            json={
                "doc_id": "policy-sla",
                "new_text": "Enterprise Plan guarantees 99.99% uptime SLA.",
            },
        )
        rebuilt = client.post(
            "/v1/query",
            json={"query": "What is the Enterprise uptime SLA?", "domain": "general"},
        ).json()
        assert rebuilt["route_taken"] == "cag_lane"
        assert rebuilt["cag_prefix_key"] != initial_prefix
        assert "99.99%" in rebuilt["answer"]


def test_upstream_llm_error_translation_returns_503() -> None:
    from veritasroute.adapters.llm_base import GenerationResult

    class FailingLLM:
        async def generate(self, *args: Any, **kwargs: Any) -> GenerationResult:
            req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
            resp = httpx.Response(503, text='{"error": "high demand spike"}', request=req)
            raise httpx.HTTPStatusError("503 Service Unavailable", request=req, response=resp)

    app = create_app(llm=FailingLLM())  # type: ignore[arg-type]
    with TestClient(app) as client:
        r = client.post(
            "/v1/query",
            json={"query": "Uncached new question?", "domain": "general", "acl_tokens": ["public"]},
        )
        assert r.status_code == 503
        assert "Upstream LLM Provider Unavailable" in r.json()["detail"]
