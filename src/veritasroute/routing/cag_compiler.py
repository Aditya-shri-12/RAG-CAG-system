"""Pure, deterministic CAG prefix compiler and retrieval-gap detector."""

import hashlib
import re
from collections.abc import Sequence
from typing import Protocol

from veritasroute.domain.models import CagPack

_NEED_RETRIEVAL_RE = re.compile(r"\[NEED_RETRIEVAL:\s*(?P<query>[^\]]+)\]", re.IGNORECASE)


class CagDocumentLike(Protocol):
    """Structural contract for documents eligible to compile into a CAG prefix pack."""

    doc_id: str
    title: str
    domain: str
    version_hash: str
    acl_tokens: list[str]
    text: str


def estimate_tokens(text: str) -> int:
    """Fast deterministic token count approximation (~1.35 tokens/word)."""
    words = len(text.split())
    return max(1, int(words * 1.35)) if words else 0


def compile_cag_pack(
    domain: str,
    documents: Sequence[CagDocumentLike],
    allowed_pack_acl: str = "public",
    max_tokens: int = 32_000,
    tenant_id: str = "default",
) -> CagPack | None:
    """Compile a byte-deterministic, ACL-uniform CAG prefix block for a bounded domain.

    Invariants enforced:
    1. Uniform-ACL isolation: excludes any document lacking ``allowed_pack_acl``.
    2. Deterministic sorting by ``doc_id`` so vLLM/SGLang prefix KV caches never bust on reorder.
    3. Token ceiling: returns ``None`` if compiled prefix exceeds ``max_tokens``.
    """
    if max_tokens <= 0:
        return None

    eligible = [
        doc
        for doc in documents
        if doc.domain == domain and allowed_pack_acl in doc.acl_tokens and doc.text.strip()
    ]
    if not eligible:
        return None

    eligible.sort(key=lambda d: d.doc_id)

    lines = [f"[CAG_PACK domain={domain}]"]
    doc_ids: list[str] = []
    doc_versions: dict[str, str] = {}
    required_acls: list[list[str]] = []

    for doc in eligible:
        clean_title = " ".join(doc.title.split())
        clean_text = " ".join(doc.text.split())
        lines.append(f"[{doc.doc_id}@{doc.version_hash}] {clean_title}: {clean_text}")
        doc_ids.append(doc.doc_id)
        doc_versions[doc.doc_id] = doc.version_hash
        required_acls.append(list(doc.acl_tokens))

    prefix_text = "\n".join(lines)
    token_est = estimate_tokens(prefix_text)
    if token_est > max_tokens:
        return None

    pack_hash = hashlib.sha256(prefix_text.encode("utf-8")).hexdigest()[:16]
    prefix_key = f"cag:{tenant_id}:{domain}:{pack_hash}"

    return CagPack(
        domain=domain,
        tenant_id=tenant_id,
        pack_hash=pack_hash,
        prefix_key=prefix_key,
        prefix_text=prefix_text,
        doc_ids=doc_ids,
        doc_versions=doc_versions,
        required_acl_tokens=required_acls,
        token_estimate=token_est,
        dirty=False,
    )


def extract_retrieval_gap(response_text: str) -> str | None:
    """Parse ``[NEED_RETRIEVAL: <distilled_query>]`` if the CAG lane detected a context gap."""
    matches = _NEED_RETRIEVAL_RE.findall(response_text)
    if not matches:
        return None
    queries = [str(m).strip() for m in matches if str(m).strip()]
    return " ".join(queries) if queries else None
