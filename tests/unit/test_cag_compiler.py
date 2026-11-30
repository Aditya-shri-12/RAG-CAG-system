"""Unit tests for the pure Milestone 2 CAG prefix compiler and gap extractor."""

from veritasroute.adapters.local_rag import EnterpriseDocument
from veritasroute.routing.cag_compiler import compile_cag_pack, extract_retrieval_gap


def test_cag_pack_is_deterministic_and_excludes_restricted_docs() -> None:
    doc_a = EnterpriseDocument(
        doc_id="policy-a",
        title="Policy A",
        domain="general",
        version_hash="v1",
        acl_tokens=["public"],
        text="Public refund policy is 14 days.",
    )
    doc_b = EnterpriseDocument(
        doc_id="policy-b",
        title="Policy B",
        domain="general",
        version_hash="v1",
        acl_tokens=["public"],
        text="Public uptime SLA is 99.95%.",
    )
    restricted = EnterpriseDocument(
        doc_id="policy-secret",
        title="Secret Policy",
        domain="general",
        version_hash="v1",
        acl_tokens=["dept:exec"],
        text="Secret executive compensation details.",
    )

    pack1 = compile_cag_pack("general", [doc_b, restricted, doc_a])
    pack2 = compile_cag_pack("general", [doc_a, doc_b, restricted])

    assert pack1 is not None and pack2 is not None
    assert pack1.pack_hash == pack2.pack_hash
    assert pack1.prefix_text == pack2.prefix_text
    assert pack1.doc_ids == ["policy-a", "policy-b"]
    assert "Secret executive" not in pack1.prefix_text


def test_cag_pack_respects_token_ceiling_and_parses_gap_tag() -> None:
    doc = EnterpriseDocument(
        doc_id="big-doc",
        title="Big Doc",
        domain="general",
        version_hash="v1",
        acl_tokens=["public"],
        text="word " * 200,
    )
    assert compile_cag_pack("general", [doc], max_tokens=50) is None
    assert compile_cag_pack("general", [doc], max_tokens=0) is None
    assert compile_cag_pack("general", [doc], max_tokens=-1) is None
    assert extract_retrieval_gap("[NEED_RETRIEVAL: What are the CI deployment checks?]") == (
        "What are the CI deployment checks?"
    )
    assert (
        extract_retrieval_gap(
            "[NEED_RETRIEVAL: What are CI checks?] between [NEED_RETRIEVAL: What is support SLA?]"
        )
        == "What are CI checks? What is support SLA?"
    )
    assert extract_retrieval_gap("Based on CAG [policy-sla]: 99.95%") is None
