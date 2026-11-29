"""Routing layer exports."""

from veritasroute.routing.cag_compiler import compile_cag_pack, extract_retrieval_gap
from veritasroute.routing.referent_gate import resolve_referents
from veritasroute.routing.router import decide_route

__all__ = ["compile_cag_pack", "decide_route", "extract_retrieval_gap", "resolve_referents"]
