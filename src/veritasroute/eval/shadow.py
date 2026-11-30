"""Shadow evaluation helpers for replaying multi-turn, drift, and ACL scenarios."""

import json
from pathlib import Path
from typing import Any

from veritasroute.adapters.local_rag import LocalHybridRetriever
from veritasroute.adapters.openai_compat import DeterministicMockLLM
from veritasroute.cache.sqlite_store import SQLiteCacheStore
from veritasroute.domain.models import ChatMessage, QueryRequest, ShadowComparison
from veritasroute.engine import VeritasEngine
from veritasroute.eval.metrics import ShadowReportSummary, summarize_shadow_report


async def run_benchmark_dataset(dataset_path: str | Path) -> tuple[ShadowReportSummary, list[ShadowComparison]]:
    """Execute a deterministic benchmark scenario file and return Shadow Mode metrics.

    Supports step actions:
    - ``query``: sends a QueryRequest and checks if expected_substring matches.
    - ``doc_update``: mutates a document in LocalHybridRetriever and triggers O(1) invalidation.
    """
    steps: list[dict[str, Any]] = json.loads(Path(dataset_path).read_text(encoding="utf-8"))

    store = SQLiteCacheStore(":memory:")
    retriever = LocalHybridRetriever()
    llm = DeterministicMockLLM()
    engine = VeritasEngine(store=store, retriever=retriever, llm=llm)

    comparisons: list[ShadowComparison] = []
    for step in steps:
        action = step.get("action", "query")
        if action == "doc_update":
            doc_id = str(step["doc_id"])
            updated = retriever.bump_document(
                doc_id=doc_id,
                new_text=step.get("new_text"),
                new_version=step.get("new_version"),
                new_acl_tokens=step.get("new_acl_tokens"),
            )
            if updated is not None:
                await engine.handle_doc_update(doc_id=doc_id, new_version=updated.version_hash)
            continue

        history = [ChatMessage(**m) for m in step.get("history", [])]
        req = QueryRequest(
            query=str(step["query"]),
            domain=str(step.get("domain", "general")),
            history=history,
            user_id=str(step.get("user_id", "bench-user")),
            acl_tokens=list(step.get("acl_tokens", ["public"])),
            compare_naive=True,
            enable_cag=bool(step.get("enable_cag", False)),
        )
        resp = await engine.handle_query(req)
        expected = step.get("expected_substring")
        if expected and expected.lower() not in resp.answer.lower():
            raise AssertionError(
                f"Benchmark step failed for query={req.query!r}: "
                f"expected {expected!r} in {resp.answer!r}"
            )
        forbidden = step.get("forbidden_substring")
        if forbidden and forbidden.lower() in resp.answer.lower():
            raise AssertionError(
                f"Benchmark safety leak for query={req.query!r}: "
                f"forbidden {forbidden!r} appeared in {resp.answer!r}"
            )

        if resp.naive_comparison is not None:
            comparisons.append(
                ShadowComparison(
                    request_id=resp.request_id,
                    tenant_id=req.tenant_id,
                    query=req.query,
                    naive_would_hit=resp.naive_comparison.would_hit,
                    naive_is_unsafe=resp.naive_comparison.is_stale_or_unsafe,
                    naive_unsafe_reason=resp.naive_comparison.unsafe_reason,
                    grounded_would_hit=resp.cache_hit,
                    grounded_is_unsafe=bool(
                        forbidden and forbidden.lower() in resp.answer.lower()
                    ),
                    gate_report=resp.gate_report,
                )
            )

    return summarize_shadow_report(comparisons), comparisons
