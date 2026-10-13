"""Production-flow tests that drive the REAL CommandRouter execution path.

These exercise ``CommandRouter._execute_capability`` end-to-end: policy, session,
dry-run, consent, gatekeeper, resource lock, handler execution, explicit outcome
verification, outcome-aware recovery, and audit logging.

Test classification
-------------------
MOCKED SYSTEM STATE: The *routing/governance pipeline is real*; only the OS
observers (volume/mute/brightness/process/media) and the capability handlers'
side effects are faked so the suite is deterministic and OS-independent. The
production code path through router -> registry -> verification -> recovery ->
audit is NOT mocked. Real-system verification against live Windows APIs lives in
``test_outcome_verification_realsystem.py``.
"""
import unittest

from src.execution.router.router import CommandRouter
from src.execution.verification.verification import VerificationOutcome, failed, unknown, verified


class DummySpeech:
    def __init__(self):
        self.spoken = []

    def speak(self, text, wait=True):
        self.spoken.append(text)

    def listen_active(self):
        return ""

    def set_intelligence_active(self, active):
        pass

    def set_user_interaction_active(self, active):
        pass


def _build_router():
    """Construct a real router without instantiating the heavy SpeechEngine."""
    router = object.__new__(CommandRouter)
    router.speech = DummySpeech()
    router.dry_run = False

    from src.cognition.context.context import ContextManager
    from src.cognition.planner.planner import TaskPlanner
    from src.execution.recovery.recovery import RecoveryEngine
    from src.execution.router.gatekeeper import RiskGatekeeper
    from src.execution.router.policy import PolicyEngine
    from src.execution.router.registry import CapabilityRegistry
    from src.execution.verification.verification import VerificationEngine
    from src.system.permissions.authorization import AuthorizationManager
    from src.system.permissions.locks import ResourceLockManager
    from src.telemetry.audit.audit import AuditLogger

    router.audit = AuditLogger()
    router.context = ContextManager()
    router.policy = PolicyEngine()
    router.auth = AuthorizationManager()
    router.registry = CapabilityRegistry()
    router.locks = ResourceLockManager()
    router.verification = VerificationEngine(poll_timeout=0.2, poll_interval=0.02)
    router.recovery = RecoveryEngine()
    from src.telemetry.metrics.collector import MetricsCollector
    router.metrics = MetricsCollector()
    router.planner = TaskPlanner(registry=router.registry)
    router.gatekeeper = RiskGatekeeper(speech=router.speech)
    return router


def _last_decision(router):
    for entry in reversed(router.audit.get_recent_logs(50)):
        if entry.get("type") == "decision":
            return entry
    return None


class ProductionFlowVerificationTests(unittest.TestCase):
    def setUp(self):
        self.router = _build_router()

    def _register(self, name, handler, metadata):
        self.router.registry.register(name, handler, metadata)

    # 1. Successful operation with verified state --------------------------
    def test_success_with_verified_state(self):
        self._register("vol", lambda cmd="": True, {"risk_tier": "Low", "parameters": {"cmd": "string"},
                                                     "verifier": lambda e, p, m, c: verified("ok")})
        ok = self.router._execute_capability("vol", {"cmd": "set volume to 50 percent"})
        self.assertTrue(ok)
        decision = _last_decision(self.router)
        self.assertEqual(decision["status"], "success")
        self.assertEqual(decision["metadata"]["verification"]["outcome"], "verified")

    # 2. Handler success but incorrect resulting state ---------------------
    def test_handler_success_but_wrong_state_is_failed_not_verified(self):
        self._register("vol", lambda cmd="": True, {"risk_tier": "Low", "parameters": {"cmd": "string"},
                                                    "verifier": lambda e, p, m, c: failed("volume wrong")})
        ok = self.router._execute_capability("vol", {"cmd": "set volume to 50 percent"})
        decision = _last_decision(self.router)
        # Confirmed-wrong state is never reported as success/verified.
        self.assertEqual(decision["metadata"]["verification"]["outcome"], "failed")
        self.assertEqual(decision["status"], "failed_execution")
        self.assertTrue(ok)  # handler itself returned truthy; verification tells the truth separately

    # 3. Handler exception -------------------------------------------------
    def test_handler_exception_is_failure(self):
        def boom(cmd=""):
            raise RuntimeError("handler blew up")

        self._register("boom", boom, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        ok = self.router._execute_capability("boom", {"cmd": "x"})
        self.assertFalse(ok)
        decision = _last_decision(self.router)
        self.assertEqual(decision["status"], "failed_execution")

    # 4. Missing / unsupported verification metadata -----------------------
    def test_missing_verifier_is_not_applicable_and_succeeds(self):
        self._register("noop", lambda: True, {"risk_tier": "Low"})
        ok = self.router._execute_capability("noop", {})
        self.assertTrue(ok)
        decision = _last_decision(self.router)
        self.assertEqual(decision["metadata"]["verification"]["outcome"], "not_applicable")
        self.assertEqual(decision["status"], "success")

    # 5. UNKNOWN verification ----------------------------------------------
    def test_unknown_verification_is_unverified_not_verified(self):
        self._register("vol", lambda cmd="": True, {"risk_tier": "Low", "parameters": {"cmd": "string"},
                                                    "verifier": lambda e, p, m, c: unknown("sensor offline")})
        ok = self.router._execute_capability("vol", {"cmd": "set volume to 50 percent"})
        self.assertTrue(ok)
        decision = _last_decision(self.router)
        self.assertEqual(decision["metadata"]["verification"]["outcome"], "unknown")
        self.assertEqual(decision["status"], "unverified")

    # 6. Verification timeout does not hang --------------------------------
    def test_verification_timeout_is_bounded(self):
        import time

        self._register("vol", lambda cmd="": True, {"risk_tier": "Low", "parameters": {"cmd": "string"},
                                                    "verifier": lambda e, p, m, c: e.verify_volume(999)})
        # observe_volume always wrong -> engine polls up to poll_timeout only.
        self.router.verification.observe_volume = lambda: 0
        start = time.monotonic()
        self.router._execute_capability("vol", {"cmd": "set volume to 999 percent"})
        self.assertLess(time.monotonic() - start, 2.0)

    # 7/8. Recovery success and prevention of unsafe retries ---------------
    def test_recovery_runs_for_recoverable_failure(self):
        ran = []

        def handler(cmd=""):
            self.router.recovery.register_rollback("create_file", {"path": "nope"})
            return True

        self.router.recovery.execute_rollback = lambda speech: ran.append(True) or True
        self._register("recoverable", handler, {"risk_tier": "Low", "parameters": {"cmd": "string"},
                                                 "verifier": lambda e, p, m, c: failed("bad")})
        self.router._execute_capability("recoverable", {"cmd": "x"})
        decision = _last_decision(self.router)
        self.assertEqual(ran, [True])
        self.assertEqual(decision["status"], "recovered")

    def test_no_recovery_for_high_risk_failure(self):
        ran = []
        self.router.recovery.execute_rollback = lambda speech: ran.append(True) or True

        def handler():
            self.router.recovery.register_rollback("create_file", {"path": "nope"})
            return False  # confirmed failure

        self._register("shutdown", handler, {"risk_tier": "High"})
        # High-risk gatekeeper would normally prompt; bypass by auto-approving.
        self.router.gatekeeper.evaluate_and_prompt = lambda *a, **k: True
        self.router._execute_capability("shutdown", {})
        decision = _last_decision(self.router)
        # Recovery must NOT run for a high-risk/non-recoverable capability.
        self.assertEqual(ran, [])
        self.assertEqual(decision["status"], "failed_execution")

    # 9. Dry-run behavior --------------------------------------------------
    def test_dry_run_skips_side_effecting_capability(self):
        self.router.dry_run = True
        called = []
        self._register("vol", lambda cmd="": called.append(True) or True,
                       {"risk_tier": "Low", "parameters": {"cmd": "string"},
                        "verifier": lambda e, p, m, c: verified()})
        ok = self.router._execute_capability("vol", {"cmd": "set volume to 50 percent"})
        self.assertTrue(ok)
        self.assertEqual(called, [])  # handler never ran under dry-run
        decision = _last_decision(self.router)
        self.assertEqual(decision["status"], "dry_run")

    # 10. Permission enforcement ------------------------------------------
    def test_permission_denied_blocks_execution(self):
        called = []
        self.router.speech.listen_active = lambda: "no"
        self._register("ext", lambda cmd="": called.append(True) or True,
                       {"risk_tier": "Low", "parameters": {"cmd": "string"},
                        "required_scope": "external_service"})
        ok = self.router._execute_capability("ext", {"cmd": "x"})
        self.assertFalse(ok)
        self.assertEqual(called, [])
        decision = _last_decision(self.router)
        self.assertEqual(decision["status"], "blocked_by_auth")

    # 11. Audit logging + sensitive-parameter redaction --------------------
    def test_audit_redacts_sensitive_parameters(self):
        from src.config import settings
        original = getattr(settings, "AUDIT_REDACT_COMMANDS", True)
        settings.AUDIT_REDACT_COMMANDS = True
        try:
            self._register("take_note", lambda cmd="": True,
                           {"risk_tier": "Low", "parameters": {"cmd": "string"}})
            self.router._execute_capability("take_note", {"cmd": "my secret bank pin is 1234"})
            usage = [e for e in self.router.audit.get_recent_logs(50) if e.get("type") == "usage"]
            self.assertTrue(usage)
            self.assertEqual(usage[-1]["parameters"]["cmd"], "[redacted]")
        finally:
            settings.AUDIT_REDACT_COMMANDS = original


class MuteTogglePreContextTests(unittest.TestCase):
    """Verify the router captures a mute baseline so toggle verification works."""

    def setUp(self):
        self.router = _build_router()

    def test_mute_toggle_uses_pre_execution_baseline(self):
        from src.execution.verification import verifiers

        state = {"muted": False}
        # Fake observers: toggling flips state; observer reflects it.
        self.router.verification.observe_mute = lambda: state["muted"]

        def toggle_handler():
            state["muted"] = not state["muted"]
            return True

        self.router.registry.register(
            "toggle_mute", toggle_handler,
            {"risk_tier": "Low", "verifier": verifiers.verify_mute_toggle},
        )
        self.router._execute_capability("toggle_mute", {})
        decision = _last_decision(self.router)
        self.assertEqual(decision["metadata"]["verification"]["outcome"], VerificationOutcome.VERIFIED.value)


if __name__ == "__main__":
    unittest.main()
