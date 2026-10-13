"""Tests for the lightweight telemetry metrics collector.

MOCKED: deterministic, no system state. Includes one integration check that
metrics are recorded through the real CommandRouter execution path.
"""
import unittest

from src.telemetry.metrics.collector import MetricsCollector


class MetricsCollectorTests(unittest.TestCase):
    def test_counts_and_statuses(self):
        m = MetricsCollector()
        m.record_execution("open_app", "success", duration_ms=12.0, verification_outcome="verified")
        m.record_execution("open_app", "success", duration_ms=8.0, verification_outcome="verified")
        m.record_execution("open_app", "failed_execution", duration_ms=5.0, verification_outcome="failed")

        snap = m.snapshot()
        self.assertEqual(snap["capabilities"]["open_app"]["success"], 2)
        self.assertEqual(snap["capabilities"]["open_app"]["failed_execution"], 1)
        self.assertEqual(snap["verification_outcomes"]["verified"], 2)
        self.assertEqual(snap["verification_outcomes"]["failed"], 1)

    def test_latency_aggregation(self):
        m = MetricsCollector()
        for ms in (10.0, 20.0, 30.0):
            m.record_execution("set_volume", "success", duration_ms=ms)
        lat = m.snapshot()["latency"]["set_volume"]
        self.assertEqual(lat["count"], 3)
        self.assertEqual(lat["avg_ms"], 20.0)
        self.assertEqual(lat["min_ms"], 10.0)
        self.assertEqual(lat["max_ms"], 30.0)

    def test_record_is_resilient_to_bad_input(self):
        m = MetricsCollector()
        # None duration/outcome must not raise and must still count the status.
        m.record_execution("noop", "success")
        self.assertEqual(m.snapshot()["capabilities"]["noop"]["success"], 1)

    def test_reset(self):
        m = MetricsCollector()
        m.record_execution("x", "success", duration_ms=1.0)
        m.reset()
        snap = m.snapshot()
        self.assertEqual(snap["capabilities"], {})
        self.assertEqual(snap["latency"], {})


class MetricsRouterIntegrationTests(unittest.TestCase):
    """Metrics are recorded through the real router execution path."""

    def test_router_records_metrics(self):
        # Reuse the production-flow router builder.
        from test_outcome_verification_flow import _build_router
        from src.execution.verification.verification import verified

        router = _build_router()
        router.registry.register(
            "demo", lambda cmd="": True,
            {"risk_tier": "Low", "parameters": {"cmd": "string"},
             "verifier": lambda e, p, m, c: verified("ok")},
        )
        router._execute_capability("demo", {"cmd": "x"})

        snap = router.metrics.snapshot()
        self.assertIn("demo", snap["capabilities"])
        self.assertEqual(snap["capabilities"]["demo"].get("success"), 1)
        self.assertEqual(snap["verification_outcomes"].get("verified"), 1)
        self.assertEqual(snap["latency"]["demo"]["count"], 1)


if __name__ == "__main__":
    unittest.main()
