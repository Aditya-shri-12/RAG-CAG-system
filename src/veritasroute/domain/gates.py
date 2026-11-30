"""Pure, deterministic 4-Gate Grounded Cache Validator."""

import re

from veritasroute.domain.acl import is_user_authorized
from veritasroute.domain.models import (
    CacheEntry,
    CacheStatus,
    GateCheckResult,
    GateReport,
    GateThresholds,
    RetrievedChunk,
    UserContext,
)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "will",
        "with",
        "you",
        "your",
    }
)
_NEGATION_WORDS = frozenset({"no", "not", "never", "none", "cannot", "can't", "won't", "without"})
_NUMBER_WORD_MAP: dict[str, str] = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
    "twenty-five": "25",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
    "hundred": "100",
}
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:['._-][a-z0-9]+)*")
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")


def _stem_token(token: str) -> str:
    """Normalize simple English inflections so paraphrased answers match fresh evidence."""
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _content_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in _TOKEN_RE.findall(text.lower()):
        raw_str = str(raw)
        if raw_str in _STOPWORDS or len(raw_str) <= 1:
            continue
        mapped = _NUMBER_WORD_MAP.get(raw_str, raw_str)
        tokens.add(mapped if mapped.isdigit() else _stem_token(mapped))
    return tokens


def _numeric_tokens(text: str) -> set[str]:
    nums = set(_NUMBER_RE.findall(text.lower()))
    for word in _TOKEN_RE.findall(text.lower()):
        word_str = str(word)
        if word_str in _NUMBER_WORD_MAP:
            nums.add(_NUMBER_WORD_MAP[word_str])
    return nums


def compute_evidence_overlap(
    candidate: CacheEntry,
    fresh_chunks: list[RetrievedChunk],
) -> float:
    """Measure how strongly fresh retrieval covers the candidate answer's cited sources.

    Weights top-ranked fresh evidence (``top1_match``) alongside cited-chunk and doc-id recall
    so newly accessible higher-ranked docs (e.g., higher-ACL callers) invalidate weaker caches.
    """
    if not candidate.cited_sources or not fresh_chunks:
        return 0.0

    cited_chunk_ids = {src.chunk_id for src in candidate.cited_sources}
    fresh_chunk_ids = {chunk.chunk_id for chunk in fresh_chunks}
    top1_match = 1.0 if fresh_chunks[0].chunk_id in cited_chunk_ids else 0.0
    chunk_recall = len(cited_chunk_ids & fresh_chunk_ids) / len(cited_chunk_ids)

    cited_doc_ids = {src.doc_id for src in candidate.cited_sources}
    fresh_doc_ids = {chunk.doc_id for chunk in fresh_chunks}
    doc_recall = len(cited_doc_ids & fresh_doc_ids) / len(cited_doc_ids)

    return round(0.55 * top1_match + 0.30 * chunk_recall + 0.15 * doc_recall, 4)


def compute_fresh_evidence_support(
    answer_text: str,
    fresh_chunks: list[RetrievedChunk],
) -> tuple[float, str]:
    """Verify that freshly retrieved evidence text lexically and numerically supports the answer.

    Returns (support_score, detail). Numeric claims present in the cached answer that are
    missing from fresh evidence trigger a hard penalty so silent fact/number drift is caught.
    """
    if not answer_text.strip() or not fresh_chunks:
        return 0.0, "empty_answer_or_evidence"

    evidence_text = " ".join(chunk.text for chunk in fresh_chunks)
    ans_tokens = _content_tokens(answer_text)
    if not ans_tokens:
        return 0.0, "no_content_tokens"

    ev_tokens = _content_tokens(evidence_text)
    token_coverage = len(ans_tokens & ev_tokens) / len(ans_tokens)

    ans_numbers = _numeric_tokens(answer_text)
    ev_numbers = _numeric_tokens(evidence_text)
    if ans_numbers and not ans_numbers.issubset(ev_numbers):
        missing = sorted(ans_numbers - ev_numbers)
        return round(token_coverage * 0.25, 4), f"numeric_mismatch:{','.join(missing)}"

    ans_neg = ans_tokens & _NEGATION_WORDS
    ev_neg = ev_tokens & _NEGATION_WORDS
    if bool(ans_neg) != bool(ev_neg):
        return round(token_coverage * 0.4, 4), "polarity_mismatch"

    return round(token_coverage, 4), "supported"


def evaluate_grounded_gates(
    query_similarity: float,
    candidate: CacheEntry,
    fresh_chunks: list[RetrievedChunk],
    live_doc_versions: dict[str, str],
    user_ctx: UserContext | None,
    thresholds: GateThresholds,
) -> GateReport:
    """Run all 4 GroundedCache safety gates plus fail-closed ACL verification."""
    # Gate 1: Query similarity
    g1_ok = query_similarity >= thresholds.query_sim
    g1 = GateCheckResult(
        passed=g1_ok,
        score=round(query_similarity, 4),
        detail="ok" if g1_ok else f"sim {query_similarity:.3f} < {thresholds.query_sim}",
    )

    # Gate 3: Source-version validity (checked early as O(1) metadata check)
    version_ok = candidate.status == CacheStatus.ACTIVE and bool(candidate.cited_sources)
    version_detail = "ok"
    if candidate.status != CacheStatus.ACTIVE:
        version_ok = False
        version_detail = f"entry_status={candidate.status}"
    elif not candidate.cited_sources:
        version_ok = False
        version_detail = "no_cited_sources"
    else:
        for src in candidate.cited_sources:
            if not src.version_hash or not src.version_hash.strip():
                version_ok = False
                version_detail = f"empty_version_hash:{src.doc_id}"
                break
            live_ver = live_doc_versions.get(src.doc_id)
            if live_ver is None or live_ver != src.version_hash:
                version_ok = False
                version_detail = f"version_mismatch:{src.doc_id}:{src.version_hash}!=live({live_ver})"
                break
    g3 = GateCheckResult(passed=version_ok, score=1.0 if version_ok else 0.0, detail=version_detail)

    # Mandatory Security Gate: Fail-closed ACL check
    acl_ok, acl_detail = is_user_authorized(user_ctx, candidate.required_acl_tokens)
    g_acl = GateCheckResult(passed=acl_ok, score=1.0 if acl_ok else 0.0, detail=acl_detail)

    # Gate 2: Retrieved evidence overlap
    overlap = compute_evidence_overlap(candidate, fresh_chunks)
    g2_ok = overlap >= thresholds.evidence_overlap
    g2 = GateCheckResult(
        passed=g2_ok,
        score=overlap,
        detail="ok" if g2_ok else f"overlap {overlap:.3f} < {thresholds.evidence_overlap}",
    )

    # Gate 4: Fresh-evidence support
    support, support_detail = compute_fresh_evidence_support(candidate.answer_text, fresh_chunks)
    g4_ok = support >= thresholds.fresh_support and support_detail == "supported"
    g4_detail = (
        "supported"
        if g4_ok
        else (
            f"score={support:.3f} < {thresholds.fresh_support}"
            if support_detail == "supported"
            else f"{support_detail} (score={support:.3f})"
        )
    )
    g4 = GateCheckResult(
        passed=g4_ok,
        score=support,
        detail=g4_detail,
    )

    all_passed = g1.passed and g3.passed and g_acl.passed and g2.passed and g4.passed
    fail_reason: str | None = None
    if not all_passed:
        for name, res in (
            ("query_sim", g1),
            ("source_version", g3),
            ("acl", g_acl),
            ("evidence_overlap", g2),
            ("fresh_support", g4),
        ):
            if not res.passed:
                fail_reason = f"{name}:{res.detail}"
                break

    return GateReport(
        passed=all_passed,
        gate_query_sim=g1,
        gate_source_version=g3,
        gate_acl=g_acl,
        gate_evidence_overlap=g2,
        gate_fresh_support=g4,
        fail_reason=fail_reason,
    )
