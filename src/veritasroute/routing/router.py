"""Pure hybrid router selecting execution lane without network or DB side effects."""

from veritasroute.domain.models import ReferentResolution, RouteDecision, RouteType


def decide_route(
    referent: ReferentResolution,
    domain: str,
    strict_webhook_versioned: bool = False,
    cag_enabled_domains: set[str] | None = None,
) -> RouteDecision:
    """Select the safest and lowest-latency lane for the current request."""
    if not referent.cache_eligible:
        return RouteDecision(
            route=RouteType.RAG_LANE,
            domain=domain,
            strict_webhook_versioned=strict_webhook_versioned,
            reason=f"bypass_cache:{referent.reason}",
        )

    if cag_enabled_domains and domain in cag_enabled_domains:
        return RouteDecision(
            route=RouteType.CAG_LANE,
            domain=domain,
            strict_webhook_versioned=strict_webhook_versioned,
            reason="bounded_stable_cag_domain",
        )

    if strict_webhook_versioned:
        return RouteDecision(
            route=RouteType.PRE_CACHE,
            domain=domain,
            strict_webhook_versioned=True,
            reason="strict_webhook_versioned_domain",
        )

    return RouteDecision(
        route=RouteType.POST_GROUNDED_CACHE,
        domain=domain,
        strict_webhook_versioned=False,
        reason="standard_grounded_post_retrieval",
    )
