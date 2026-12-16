"""Small in-process rate limiter (sliding window per key).

Good enough for a single instance behind a reverse proxy. Multi-instance deployments should
additionally rate limit at the edge (e.g. Cloudflare rules).
"""

from __future__ import annotations

import time
from collections import deque

from starlette.requests import HTTPConnection


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0, max_keys: int = 100_000) -> None:
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}

    def hit(self, key: str, now: float | None = None) -> tuple[bool, float]:
        """Register a hit. Returns ``(allowed, retry_after_seconds)``."""
        now = time.monotonic() if now is None else now
        bucket = self._hits.get(key)
        if bucket is None:
            if len(self._hits) >= self.max_keys:
                self._evict(now)
            bucket = self._hits[key] = deque()
        cutoff = now - self.window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False, max(0.0, bucket[0] + self.window - now)
        bucket.append(now)
        return True, 0.0

    def _evict(self, now: float) -> None:
        cutoff = now - self.window
        for key in [k for k, b in self._hits.items() if not b or b[-1] <= cutoff]:
            del self._hits[key]
        if len(self._hits) >= self.max_keys:  # still full: drop oldest half
            for key in list(self._hits)[: self.max_keys // 2]:
                del self._hits[key]


def client_ip(conn: HTTPConnection, trust_forwarded: bool) -> str:
    if trust_forwarded:
        cf = conn.headers.get("cf-connecting-ip")
        if cf:
            return cf.strip()
        xff = conn.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    return conn.client.host if conn.client else "unknown"
