"""CLI benchmark & CI LLMOps safety gate runner."""

import argparse
import asyncio
import sys

from veritasroute.eval.shadow import run_benchmark_dataset


async def _run(dataset: str, max_usr: float) -> int:
    summary, _ = await run_benchmark_dataset(dataset)
    print("=== VeritasRoute Offline Deterministic Benchmark ===")
    print(f"Dataset          : {dataset}")
    print(f"Total Queries    : {summary.total_evaluated}")
    print(f"Naive Cache Hits : {summary.naive_hits} (Unsafe: {summary.naive_unsafe_hits}, USR: {summary.naive_usr:.2%})")
    print(f"Grounded Hits    : {summary.grounded_hits} (Unsafe: {summary.grounded_unsafe_hits}, USR: {summary.grounded_usr:.2%})")
    print(f"Safe Hit Rate    : {summary.safe_hit_rate:.2%}")
    print(f"Unsafe Blocked   : {summary.unsafe_hits_blocked}")

    if summary.grounded_usr > max_usr:
        print(
            f"VERDICT: FAIL -- grounded_usr={summary.grounded_usr:.4f} exceeds max_usr={max_usr:.4f}",
            file=sys.stderr,
        )
        return 1

    print("VERDICT: PASS")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run VeritasRoute Shadow & USR safety benchmark.")
    parser.add_argument(
        "--dataset",
        default="tests/benchmarks/drift_and_multiturn.json",
        help="Path to benchmark scenario JSON file.",
    )
    parser.add_argument(
        "--max-usr",
        type=float,
        default=0.01,
        help="Maximum allowed Grounded Unsafe-Served Rate (default: 0.01).",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_run(args.dataset, args.max_usr)))


if __name__ == "__main__":
    main()
