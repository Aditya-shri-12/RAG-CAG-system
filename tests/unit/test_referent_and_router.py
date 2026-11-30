"""Unit tests for multi-turn referent resolution, router decisions, and rate limiter."""

from veritasroute.api.rate_limit import SlidingWindowRateLimiter
from veritasroute.domain.models import ChatMessage, RouteType
from veritasroute.routing.referent_gate import resolve_referents
from veritasroute.routing.router import decide_route


def test_referent_gate_rewrites_pronouns_and_blocks_chat_meta() -> None:
    history = [ChatMessage(role="user", content="Tell me about Enterprise Plan refund policy")]

    rewritten = resolve_referents("What is its window?", history)
    assert rewritten.cache_eligible
    assert rewritten.was_rewritten
    assert "Enterprise" in rewritten.canonical_query
    assert not rewritten.canonical_query.endswith("??")

    one_query = resolve_referents("What is the uptime for one Enterprise plan?", history)
    assert not one_query.was_rewritten

    chat_meta = resolve_referents("Can you summarize your previous answer?", history)
    assert not chat_meta.cache_eligible
    route = decide_route(chat_meta, domain="general")
    assert route.route == RouteType.RAG_LANE


def test_router_lanes() -> None:
    standalone = resolve_referents("What is the SLA?", [])
    assert decide_route(standalone, "general", strict_webhook_versioned=True).route == RouteType.PRE_CACHE
    assert decide_route(standalone, "general", strict_webhook_versioned=False).route == RouteType.POST_GROUNDED_CACHE
    assert decide_route(standalone, "faq", cag_enabled_domains={"faq"}).route == RouteType.CAG_LANE


def test_sliding_window_rate_limiter() -> None:
    limiter = SlidingWindowRateLimiter(max_requests_per_minute=2)
    assert limiter.allow("1.2.3.4", now=100.0) == (True, 0)
    assert limiter.allow("1.2.3.4", now=110.0) == (True, 0)
    allowed, retry = limiter.allow("1.2.3.4", now=120.0)
    assert not allowed
    assert retry >= 1
    assert limiter.allow("1.2.3.4", now=161.0) == (True, 0)
