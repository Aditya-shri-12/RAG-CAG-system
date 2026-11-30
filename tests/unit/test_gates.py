"""Unit tests for the pure 4-Gate Grounded Cache Validator."""

from veritasroute.domain.gates import evaluate_grounded_gates
from veritasroute.domain.models import (
    CacheEntry,
    CacheStatus,
    GateThresholds,
    RetrievedChunk,
    SourceRef,
    UserContext,
)


def _sample_entry() -> CacheEntry:
    return CacheEntry(
        entry_id="e1",
        canonical_query="What is the Enterprise refund window?",
        query_embedding=[1.0, 0.0],
        answer_text="Enterprise Plan customers have a 14 day refund window.",
        cited_sources=[SourceRef(doc_id="policy-refund", version_hash="v1", chunk_id="c1")],
        required_acl_tokens=[["public"]],
        status=CacheStatus.ACTIVE,
    )


def _sample_chunks(
    text: str = "Enterprise Plan customers have a 14 day refund window.",
    chunk_id: str = "c1",
    doc_id: str = "policy-refund",
    version_hash: str = "v1",
) -> list[RetrievedChunk]:
    return [
        RetrievedChunk(
            chunk_id=chunk_id,
            doc_id=doc_id,
            version_hash=version_hash,
            acl_tokens=["public"],
            text=text,
            score=0.95,
        )
    ]


def test_all_gates_pass_when_evidence_and_versions_match() -> None:
    report = evaluate_grounded_gates(
        query_similarity=0.92,
        candidate=_sample_entry(),
        fresh_chunks=_sample_chunks(),
        live_doc_versions={"policy-refund": "v1"},
        user_ctx=UserContext(user_id="u1", acl_tokens={"public"}),
        thresholds=GateThresholds(),
    )
    assert report.passed
    assert report.fail_reason is None


def test_each_gate_blocks_independently() -> None:
    thresholds = GateThresholds()
    user = UserContext(user_id="u1", acl_tokens={"public"})

    # Gate 1: low query similarity
    r1 = evaluate_grounded_gates(0.40, _sample_entry(), _sample_chunks(), {"policy-refund": "v1"}, user, thresholds)
    assert not r1.passed and not r1.gate_query_sim.passed

    # Gate 3: stale doc version
    r3 = evaluate_grounded_gates(0.95, _sample_entry(), _sample_chunks(), {"policy-refund": "v2"}, user, thresholds)
    assert not r3.passed and not r3.gate_source_version.passed

    # ACL gate: restricted doc with unprivileged user
    restricted = _sample_entry().model_copy(update={"required_acl_tokens": [["dept:sec"]]})
    r_acl = evaluate_grounded_gates(0.95, restricted, _sample_chunks(), {"policy-refund": "v1"}, user, thresholds)
    assert not r_acl.passed and not r_acl.gate_acl.passed

    # Gate 2: zero evidence overlap
    r2 = evaluate_grounded_gates(
        0.95,
        _sample_entry(),
        _sample_chunks(chunk_id="other-chunk", doc_id="other-doc"),
        {"policy-refund": "v1"},
        user,
        thresholds,
    )
    assert not r2.passed and not r2.gate_evidence_overlap.passed

    # Gate 4: numeric drift ("14" cached vs "30" live)
    r4 = evaluate_grounded_gates(
        0.95,
        _sample_entry(),
        _sample_chunks(text="Enterprise Plan customers have a 30 day refund window."),
        {"policy-refund": "v1"},
        user,
        thresholds,
    )
    assert not r4.passed and not r4.gate_fresh_support.passed
    assert "numeric_mismatch" in r4.gate_fresh_support.detail


def test_gate4_blocks_polarity_flip() -> None:
    cand = _sample_entry().model_copy(update={"answer_text": "Refunds are allowed for annual plans."})
    chunks = _sample_chunks(text="Refunds are not allowed for annual plans.")
    report = evaluate_grounded_gates(
        0.95,
        cand,
        chunks,
        {"policy-refund": "v1"},
        UserContext(user_id="u1", acl_tokens={"public"}),
        GateThresholds(),
    )
    assert not report.passed
    assert not report.gate_fresh_support.passed


def test_gate4_supports_number_word_and_inflection_paraphrases() -> None:
    cand = _sample_entry().model_copy(
        update={"answer_text": "Enterprise customers receive refunds within fourteen days."}
    )
    chunks = _sample_chunks(text="Enterprise Plan customer is eligible for a refund within 14 days.")
    report = evaluate_grounded_gates(
        0.93,
        cand,
        chunks,
        {"policy-refund": "v1"},
        UserContext(user_id="u1", acl_tokens={"public"}),
        GateThresholds(),
    )
    assert report.passed
    assert report.gate_fresh_support.passed


def test_gate2_rejects_empty_or_blank_version_hash() -> None:
    cand = _sample_entry().model_copy(
        update={"cited_sources": [SourceRef(doc_id="policy-refund", version_hash="", chunk_id="c1")]}
    )
    chunks = _sample_chunks()
    report = evaluate_grounded_gates(
        0.95,
        cand,
        chunks,
        {"policy-refund": ""},
        UserContext(user_id="u1", acl_tokens={"public"}),
        GateThresholds(),
    )
    assert not report.passed
    assert not report.gate_source_version.passed
    assert "empty_version_hash" in report.gate_source_version.detail


def test_gate4_contraction_polarity_flip_blocks() -> None:
    cand = _sample_entry().model_copy(update={"answer_text": "Refunds won't be provided for renewals."})
    chunks = _sample_chunks(text="Refunds will be provided for renewals.")
    report = evaluate_grounded_gates(
        0.95,
        cand,
        chunks,
        {"policy-refund": "v1"},
        UserContext(user_id="u1", acl_tokens={"public"}),
        GateThresholds(),
    )
    assert not report.passed
    assert not report.gate_fresh_support.passed
    assert "polarity_mismatch" in report.gate_fresh_support.detail


def test_gate4_supports_extended_number_words() -> None:
    cand = _sample_entry().model_copy(
        update={"answer_text": "Cancellations allowed within sixteen days."}
    )
    chunks = _sample_chunks(text="Cancellations allowed within 16 days.")
    report = evaluate_grounded_gates(
        0.95,
        cand,
        chunks,
        {"policy-refund": "v1"},
        UserContext(user_id="u1", acl_tokens={"public"}),
        GateThresholds(),
    )
    assert report.passed
    assert report.gate_fresh_support.passed
