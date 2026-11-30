"""Multi-turn pronoun/referent resolution and cache-eligibility gate."""

import re

from veritasroute.domain.models import ChatMessage, ReferentResolution

_CHAT_META_PATTERNS = (
    re.compile(r"\b(your|previous|last|earlier)\s+(answer|response|message|point|bullet)\b", re.I),
    re.compile(r"\b(what\s+did\s+you\s+just\s+say|summarize\s+that|repeat\s+that|rephrase\s+that)\b", re.I),
)
_PRONOUN_RE = re.compile(r"\b(it|its|it's|that|this|they|their|them|those|same)\b", re.I)
_TOPIC_STOPWORDS = frozenset(
    {
        "what",
        "is",
        "are",
        "the",
        "a",
        "an",
        "for",
        "of",
        "in",
        "on",
        "to",
        "about",
        "how",
        "many",
        "much",
        "does",
        "do",
        "can",
        "you",
        "tell",
        "me",
        "explain",
        "it",
        "its",
        "that",
        "this",
        "they",
        "their",
        "now",
    }
)
_WORD_RE = re.compile(r"[A-Za-z0-9_-]+")


def _extract_topic_anchor(history: list[ChatMessage]) -> str:
    """Extract salient subject tokens from the most recent user turn in conversation history."""
    for msg in reversed(history):
        if msg.role.lower() == "user":
            tokens = [
                tok
                for tok in _WORD_RE.findall(msg.content)
                if tok.lower() not in _TOPIC_STOPWORDS and len(tok) > 1
            ]
            if tokens:
                return " ".join(tokens[:6])
    return ""


def resolve_referents(query: str, history: list[ChatMessage]) -> ReferentResolution:
    """Resolve conversational pronouns into a standalone canonical query or disable caching.

    - Chat-meta turns referencing assistant wording are marked ``cache_eligible=False``.
    - Multi-turn queries containing pronouns/anaphora rewrite against the prior user topic;
      if no anchor can be extracted, caching is disabled safely (fail-closed).
    """
    cleaned = query.strip()
    if not history:
        return ReferentResolution(
            original_query=cleaned,
            canonical_query=cleaned,
            was_rewritten=False,
            cache_eligible=True,
            reason="standalone_query",
        )

    for pattern in _CHAT_META_PATTERNS:
        if pattern.search(cleaned):
            return ReferentResolution(
                original_query=cleaned,
                canonical_query=cleaned,
                was_rewritten=False,
                cache_eligible=False,
                reason="depends_on_prior_assistant_turn",
            )

    if not _PRONOUN_RE.search(cleaned):
        return ReferentResolution(
            original_query=cleaned,
            canonical_query=cleaned,
            was_rewritten=False,
            cache_eligible=True,
            reason="self_contained_followup",
        )

    anchor = _extract_topic_anchor(history)
    if not anchor:
        return ReferentResolution(
            original_query=cleaned,
            canonical_query=cleaned,
            was_rewritten=False,
            cache_eligible=False,
            reason="unresolved_referent_no_anchor",
        )

    stripped = _PRONOUN_RE.sub("", cleaned)
    stripped = re.sub(r"\s+", " ", stripped).strip(" ?.,:")
    canonical = f"{anchor} {stripped}".strip()
    if not canonical.endswith("?"):
        canonical += "?"
    return ReferentResolution(
        original_query=cleaned,
        canonical_query=canonical,
        was_rewritten=True,
        cache_eligible=True,
        reason="rewritten_with_prior_topic_anchor",
    )
