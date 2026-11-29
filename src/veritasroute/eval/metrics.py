"""Quantitative safety and efficiency metrics for Shadow Mode and CI gates."""

from pydantic import BaseModel

from veritasroute.domain.models import ShadowComparison


class ShadowReportSummary(BaseModel):
    """Aggregated comparison between a naive semantic cache and VeritasRoute."""

    total_evaluated: int
    naive_hits: int
    naive_unsafe_hits: int
    naive_usr: float
    grounded_hits: int
    grounded_unsafe_hits: int
    grounded_usr: float
    safe_hit_rate: float
    unsafe_hits_blocked: int


def summarize_shadow_report(comparisons: list[ShadowComparison]) -> ShadowReportSummary:
    """Compute Naive USR vs. Grounded USR and safe hit rates from shadow logs."""
    total = len(comparisons)
    if total == 0:
        return ShadowReportSummary(
            total_evaluated=0,
            naive_hits=0,
            naive_unsafe_hits=0,
            naive_usr=0.0,
            grounded_hits=0,
            grounded_unsafe_hits=0,
            grounded_usr=0.0,
            safe_hit_rate=0.0,
            unsafe_hits_blocked=0,
        )

    naive_hits = sum(1 for c in comparisons if c.naive_would_hit)
    naive_unsafe = sum(1 for c in comparisons if c.naive_would_hit and c.naive_is_unsafe)
    grounded_hits = sum(1 for c in comparisons if c.grounded_would_hit)
    grounded_unsafe = sum(1 for c in comparisons if c.grounded_would_hit and c.grounded_is_unsafe)

    naive_usr = round(naive_unsafe / naive_hits, 4) if naive_hits else 0.0
    grounded_usr = round(grounded_unsafe / grounded_hits, 4) if grounded_hits else 0.0
    safe_hit_rate = round((grounded_hits - grounded_unsafe) / total, 4)

    return ShadowReportSummary(
        total_evaluated=total,
        naive_hits=naive_hits,
        naive_unsafe_hits=naive_unsafe,
        naive_usr=naive_usr,
        grounded_hits=grounded_hits,
        grounded_unsafe_hits=grounded_unsafe,
        grounded_usr=grounded_usr,
        safe_hit_rate=safe_hit_rate,
        unsafe_hits_blocked=max(0, naive_unsafe - grounded_unsafe),
    )
