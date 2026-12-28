"""A small in-process sliding-window limiter for login attempts and public links.

It is per process (state is lost on restart and not shared between workers): good protection for the single-process
deployment NexaBI targets today, documented as a limitation for multi-worker setups.
"""

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit, self.window = limit, window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, q: deque[float], now: float) -> None:
        while q and now - q[0] > self.window:
            q.popleft()

    def allow(self, key: str) -> bool:
        """Record one hit; False when the key is over the limit."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            self._trim(q, now)
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._hits) > 10_000:  # bound memory: drop idle keys
                for k in [k for k, v in self._hits.items() if not v or now - v[-1] > self.window]:
                    self._hits.pop(k, None)
            return True

    def blocked(self, key: str) -> bool:
        """True when the key is already at the limit (does not record a hit)."""
        now = time.monotonic()
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                return False
            self._trim(q, now)
            return len(q) >= self.limit

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)
