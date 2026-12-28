"""Small in-process operational counters (no external monitoring needed; optional Prometheus text view).

Only counts and timings per route TEMPLATE are kept (never paths with ids, users, query strings or bodies).
With several worker processes each process has its own numbers; see docs/ADMINISTRATION.md.
"""

import threading
import time
from collections import defaultdict

BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started = time.time()
        self.by_class: dict[str, int] = defaultdict(int)  # "2xx" -> n
        self.latency_buckets = [0] * (len(BUCKETS) + 1)
        self.latency_sum = 0.0
        self.requests = 0
        self.by_route: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])  # template -> [count, seconds]

    def observe(self, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self.requests += 1
            self.by_class[f"{status // 100}xx"] += 1
            self.latency_sum += seconds
            for i, b in enumerate(BUCKETS):
                if seconds <= b:
                    self.latency_buckets[i] += 1
                    break
            else:
                self.latency_buckets[-1] += 1
            r = self.by_route[route]
            r[0] += 1
            r[1] += seconds

    def snapshot(self) -> dict:
        with self._lock:
            n = self.requests or 1
            errs = self.by_class.get("5xx", 0)
            slow = sorted(((k, v[0], v[1] / v[0]) for k, v in self.by_route.items() if v[0]), key=lambda x: -x[2])[:5]
            return {
                "uptime_seconds": int(time.time() - self.started),
                "requests": self.requests,
                "by_status_class": dict(self.by_class),
                "server_error_rate": round(errs / n, 4),
                "mean_latency_ms": round(self.latency_sum / n * 1000, 1),
                "slowest_routes": [{"route": r, "count": int(c), "mean_ms": round(m * 1000, 1)} for r, c, m in slow],
            }

    def prometheus(self) -> str:
        s = self.snapshot()
        lines = [
            "# TYPE nexabi_requests_total counter",
            *[f'nexabi_requests_total{{status="{k}"}} {v}' for k, v in sorted(s["by_status_class"].items())],
            "# TYPE nexabi_uptime_seconds gauge",
            f"nexabi_uptime_seconds {s['uptime_seconds']}",
            "# TYPE nexabi_request_latency_seconds_sum counter",
            f"nexabi_request_latency_seconds_sum {self.latency_sum:.6f}",
            "# TYPE nexabi_request_latency_seconds_count counter",
            f"nexabi_request_latency_seconds_count {self.requests}",
        ]
        return "\n".join(lines) + "\n"


metrics = Metrics()
