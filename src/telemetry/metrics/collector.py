"""
Lightweight in-process metrics for Baby.

Records per-capability execution counts, verification-outcome counts, and
latency (count/total/min/max/avg) so the assistant's behavior can be observed
and tuned without any external service. Thread-safe and allocation-light; a
single process-wide collector is exposed via ``get_metrics()``.

This is intentionally minimal: it never blocks the command path, holds only a
short, bounded amount of state, and degrades silently if anything goes wrong.
"""
import logging
import threading

logger = logging.getLogger(__name__)


class _LatencyStat:
    __slots__ = ("count", "total_ms", "min_ms", "max_ms")

    def __init__(self):
        self.count = 0
        self.total_ms = 0.0
        self.min_ms = None
        self.max_ms = None

    def observe(self, ms: float):
        self.count += 1
        self.total_ms += ms
        self.min_ms = ms if self.min_ms is None else min(self.min_ms, ms)
        self.max_ms = ms if self.max_ms is None else max(self.max_ms, ms)

    def snapshot(self) -> dict:
        avg = (self.total_ms / self.count) if self.count else 0.0
        return {
            "count": self.count,
            "avg_ms": round(avg, 2),
            "min_ms": round(self.min_ms, 2) if self.min_ms is not None else None,
            "max_ms": round(self.max_ms, 2) if self.max_ms is not None else None,
        }


class MetricsCollector:
    def __init__(self):
        self._lock = threading.Lock()
        # capability -> {status: count}
        self._capability_status = {}
        # verification outcome -> count
        self._verification = {}
        # capability -> _LatencyStat
        self._latency = {}

    def record_execution(self, capability: str, status: str, duration_ms: float = None,
                         verification_outcome: str = None):
        """Record one capability execution. Never raises on the hot path."""
        try:
            with self._lock:
                by_status = self._capability_status.setdefault(capability, {})
                by_status[status] = by_status.get(status, 0) + 1

                if verification_outcome:
                    self._verification[verification_outcome] = (
                        self._verification.get(verification_outcome, 0) + 1
                    )

                if duration_ms is not None:
                    stat = self._latency.get(capability)
                    if stat is None:
                        stat = _LatencyStat()
                        self._latency[capability] = stat
                    stat.observe(duration_ms)
        except Exception:
            logger.debug("Metrics recording failed (non-fatal).", exc_info=True)

    def snapshot(self) -> dict:
        """Return a plain-dict snapshot of all metrics for diagnostics/tests."""
        with self._lock:
            return {
                "capabilities": {
                    cap: dict(statuses) for cap, statuses in self._capability_status.items()
                },
                "verification_outcomes": dict(self._verification),
                "latency": {cap: stat.snapshot() for cap, stat in self._latency.items()},
            }

    def reset(self):
        with self._lock:
            self._capability_status.clear()
            self._verification.clear()
            self._latency.clear()


_COLLECTOR = MetricsCollector()


def get_metrics() -> MetricsCollector:
    return _COLLECTOR
