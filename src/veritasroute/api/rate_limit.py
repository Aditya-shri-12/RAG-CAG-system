"""Sliding-window IP rate limiter to protect public demo deployments."""

import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """In-memory per-IP request rate limiter."""

    def __init__(self, max_requests_per_minute: int = 60) -> None:
        self.max_requests = max_requests_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_ip: str, now: float | None = None) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds) for ``client_ip``."""
        if self.max_requests <= 0:
            return True, 0

        ts = now if now is not None else time.monotonic()
        window_start = ts - 60.0
        bucket = self._hits[client_ip]

        while bucket and bucket[0] <= window_start:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(60.0 - (ts - bucket[0])) + 1)
            return False, retry_after

        bucket.append(ts)
        return True, 0
