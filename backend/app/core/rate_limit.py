"""Simple in-memory sliding-window rate limiter (per-process; sufficient for the demo)."""

import time
from collections import defaultdict, deque
from threading import Lock


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:
                for stale in [k for k, v in self._hits.items() if not v]:
                    self._hits.pop(stale, None)
            return True

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


login_ip_limiter = RateLimiter(limit=10, window_seconds=300)
login_email_limiter = RateLimiter(limit=5, window_seconds=300)
vapi_ip_limiter = RateLimiter(limit=240, window_seconds=60)
admin_ip_limiter = RateLimiter(limit=600, window_seconds=60)
