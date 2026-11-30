"""Unit tests for QdrantRetrieverAdapter using httpx.MockTransport."""

import json

import httpx

from veritasroute.adapters.qdrant_rag import QdrantRetrieverAdapter
from veritasroute.domain.models import UserContext


async def test_qdrant_adapter_enforces_acl_filter_and_parses_points() -> None:
    captured_requests: list[tuple[str, dict[str, object], str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append((request.url.path, body, request.headers.get("api-key", "")))
        if request.url.path.endswith("/points/query"):
            return httpx.Response(
                200,
                json={
                    "result": {
                        "points": [
                            {
                                "id": "pt-1",
                                "score": 0.91,
                                "payload": {
                                    "doc_id": "sec-incident",
                                    "version_hash": "v3",
                                    "chunk_id": "sec-incident:v3:0",
                                    "acl_tokens": ["dept:sec"],
                                    "text": "Report P1 breaches in 30 minutes.",
                                },
                            },
                            {
                                "id": "pt-leaked",
                                "score": 0.89,
                                "payload": {
                                    "doc_id": "hr-comp",
                                    "version_hash": "v1",
                                    "chunk_id": "hr-comp:v1:0",
                                    "acl_tokens": ["dept:hr"],
                                    "text": "Confidential salary band.",
                                },
                            },
                        ]
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "result": {
                    "points": [
                        {"id": "pt-1", "payload": {"doc_id": "sec-incident", "version_hash": "v3"}}
                    ]
                }
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = QdrantRetrieverAdapter(
        base_url="http://qdrant.local:6333",
        collection="docs",
        api_key="secret-qdrant-key",
        client=client,
    )

    # Empty user_id must fail closed without issuing any HTTP request
    assert await adapter.retrieve("breach", UserContext(user_id=" ", acl_tokens={"dept:sec"})) == []
    assert len(captured_requests) == 0

    chunks = await adapter.retrieve(
        "P1 breach deadline",
        UserContext(user_id="sec-1", acl_tokens={"dept:sec"}, tenant_id="acme"),
        top_k=4,
    )
    assert len(chunks) == 1
    assert chunks[0].doc_id == "sec-incident"
    assert chunks[0].version_hash == "v3"

    path, req_body, api_key = captured_requests[0]
    assert path == "/collections/docs/points/query"
    assert api_key == "secret-qdrant-key"
    must_clauses = req_body["filter"]["must"]  # type: ignore[index]
    assert {"key": "tenant_id", "match": {"value": "acme"}} in must_clauses
    assert {"key": "acl_tokens", "match": {"any": ["dept:sec", "public"]}} in must_clauses

    versions = await adapter.get_doc_versions(["sec-incident"])
    assert versions == {"sec-incident": "v3"}
    assert captured_requests[1][0] == "/collections/docs/points/scroll"
