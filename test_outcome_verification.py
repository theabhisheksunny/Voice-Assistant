"""Focused unit tests for the outcome-verification model, verifiers, and recovery.

Test classification
-------------------
MOCKED: All tests in this file inject fake observers / fake system state. They
do NOT touch real audio, brightness, or process APIs, so they are deterministic
and run on any OS/CI. Real-system behavior is covered separately in
``test_outcome_verification_realsystem.py`` and is skipped off Windows.
"""
import threading
import time
import unittest

from src.execution.recovery.recovery import RecoveryEngine
from src.execution.verification import verifiers
from src.execution.verification.verification import (
    VerificationEngine,
    VerificationOutcome,
    _poll_until,
    failed,
    not_applicable,
    unknown,
    verified,
)


class VerificationResultModelTests(unittest.TestCase):
    """MOCKED: pure model semantics."""

    def test_is_success_only_for_verified_and_not_applicable(self):
        self.assertTrue(verified().is_success)
        self.assertTrue(not_applicable().is_success)
        self.assertFalse(failed().is_success)
        self.assertFalse(unknown().is_success)

    def test_unknown_is_never_verified(self):
        result = unknown("cannot observe")
        self.assertFalse(result.is_verified)
        self.assertTrue(result.is_unknown)
        self.assertFalse(bool(result))

    def test_bool_matches_is_success(self):
        self.assertTrue(bool(verified()))
        self.assertFalse(bool(failed()))

    def test_to_audit_shape(self):
        audit = failed("wrong state").to_audit()
        self.assertEqual(audit["outcome"], "failed")
        self.assertEqual(audit["detail"], "wrong state")


class PollingTests(unittest.TestCase):
    """MOCKED: bounded polling timing and cancellation."""

    def test_poll_returns_immediately_when_true(self):
        start = time.monotonic()
        result = _poll_until(lambda: True, timeout=5.0, interval=0.1)
        self.assertTrue(result)
        self.assertLess(time.monotonic() - start, 0.5)

    def test_poll_times_out_bounded(self):
        start = time.monotonic()
        result = _poll_until(lambda: False, timeout=0.3, interval=0.05)
        elapsed = time.monotonic() - start
        self.assertFalse(result)
        # Must be bounded by roughly the timeout, never indefinite.
        self.assertLess(elapsed, 1.0)
        self.assertGreaterEqual(elapsed, 0.25)

    def test_poll_respects_cancel_event(self):
        cancel = threading.Event()
        cancel.set()
        start = time.monotonic()
        result = _poll_until(lambda: False, timeout=5.0, interval=0.05, cancel_event=cancel)
        self.assertFalse(result)
        self.assertLess(time.monotonic() - start, 0.5)


def _engine_with(observers):
    """Build an engine with observer methods overridden by ``observers``."""
    engine = VerificationEngine(poll_timeout=0.2, poll_interval=0.02)
    for name, fn in observers.items():
        setattr(engine, name, fn)
    return engine


class VolumeVerifierTests(unittest.TestCase):
    """MOCKED: volume read-back via injected observer."""

    def test_verified_when_volume_matches(self):
        engine = _engine_with({"observe_volume": lambda: 55})
        result = verifiers.verify_volume_set(engine, {"cmd": "set volume to 55 percent"}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.VERIFIED)

    def test_failed_when_volume_wrong(self):
        engine = _engine_with({"observe_volume": lambda: 20})
        result = verifiers.verify_volume_set(engine, {"cmd": "set volume to 55 percent"}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.FAILED)

    def test_unknown_when_volume_unobservable(self):
        engine = _engine_with({"observe_volume": lambda: None})
        result = verifiers.verify_volume_set(engine, {"cmd": "set volume to 55 percent"}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)

    def test_unknown_when_no_target_in_command(self):
        engine = _engine_with({"observe_volume": lambda: 55})
        result = verifiers.verify_volume_set(engine, {"cmd": "set volume"}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)


class MuteVerifierTests(unittest.TestCase):
    """MOCKED: mute state via injected observer."""

    def test_toggle_verified_when_state_flips(self):
        engine = _engine_with({"observe_mute": lambda: True})
        result = verifiers.verify_mute_toggle(engine, {}, {}, {"mute_before": False})
        self.assertEqual(result.outcome, VerificationOutcome.VERIFIED)

    def test_toggle_failed_when_state_unchanged(self):
        engine = _engine_with({"observe_mute": lambda: False})
        result = verifiers.verify_mute_toggle(engine, {}, {}, {"mute_before": False})
        self.assertEqual(result.outcome, VerificationOutcome.FAILED)

    def test_toggle_unknown_without_baseline(self):
        engine = _engine_with({"observe_mute": lambda: True})
        result = verifiers.verify_mute_toggle(engine, {}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)

    def test_toggle_unknown_when_unobservable_after(self):
        engine = _engine_with({"observe_mute": lambda: None})
        result = verifiers.verify_mute_toggle(engine, {}, {}, {"mute_before": False})
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)


class BrightnessVerifierTests(unittest.TestCase):
    """MOCKED: brightness read-back via injected observer."""

    def test_verified_within_tolerance(self):
        engine = _engine_with({"observe_brightness": lambda client=None: 48, "_wmi_client": lambda: object()})
        result = verifiers.verify_brightness_set(engine, {"cmd": "set brightness to 50 percent"}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.VERIFIED)

    def test_failed_outside_tolerance(self):
        engine = _engine_with({"observe_brightness": lambda client=None: 10, "_wmi_client": lambda: object()})
        result = verifiers.verify_brightness_set(engine, {"cmd": "set brightness to 50 percent"}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.FAILED)

    def test_unknown_when_unobservable(self):
        engine = _engine_with({"observe_brightness": lambda client=None: None, "_wmi_client": lambda: object()})
        result = verifiers.verify_brightness_set(engine, {"cmd": "set brightness to 50 percent"}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)


class _FakeController:
    def __init__(self, source):
        self._source = source

    def get_active_media_source(self):
        return self._source


class MediaVerifierTests(unittest.TestCase):
    """MOCKED: media session controller via fake controller in context."""

    def test_playing_verified_when_source_present(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)
        ctx = {"media_controller": _FakeController({"process": "spotify", "peak": 0.5})}
        result = verifiers.verify_media_playing(engine, {}, {}, ctx)
        self.assertEqual(result.outcome, VerificationOutcome.VERIFIED)

    def test_playing_unknown_when_no_source(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)
        ctx = {"media_controller": _FakeController(None)}
        result = verifiers.verify_media_playing(engine, {}, {}, ctx)
        # Absence of audible source is UNKNOWN, never silently VERIFIED.
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)

    def test_paused_verified_when_no_source(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)
        ctx = {"media_controller": _FakeController(None)}
        result = verifiers.verify_media_paused(engine, {}, {}, ctx)
        self.assertEqual(result.outcome, VerificationOutcome.VERIFIED)

    def test_track_changed_verified_on_identity_change(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)
        ctx = {
            "media_before": {"display_name": "Song A", "process": "spotify"},
            "media_controller": _FakeController({"display_name": "Song B", "process": "spotify"}),
        }
        result = verifiers.verify_track_changed(engine, {}, {}, ctx)
        self.assertEqual(result.outcome, VerificationOutcome.VERIFIED)

    def test_track_changed_unknown_when_identity_same(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)
        ctx = {
            "media_before": {"display_name": "Song A", "process": "spotify"},
            "media_controller": _FakeController({"display_name": "Song A", "process": "spotify"}),
        }
        result = verifiers.verify_track_changed(engine, {}, {}, ctx)
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)


class ExpectedStateVerificationTests(unittest.TestCase):
    """MOCKED: declarative expected_state path."""

    def test_empty_expected_state_is_not_applicable(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)
        result = engine.verify("x", {}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.NOT_APPLICABLE)

    def test_failed_takes_precedence_over_unknown(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)
        engine.observe_volume = lambda: 10                       # wrong -> FAILED
        engine._wmi_client = lambda: object()                    # avoid real WMI
        engine.observe_brightness = lambda client=None: None     # unobservable -> UNKNOWN
        result = engine.verify_expected_state({"volume": 90, "brightness": 50})
        self.assertEqual(result.outcome, VerificationOutcome.FAILED)

    def test_verifier_exception_is_unknown(self):
        engine = VerificationEngine(poll_timeout=0.1, poll_interval=0.02)

        def boom(engine_, params, metadata, context):
            raise RuntimeError("sensor exploded")

        result = engine.verify("x", {"verifier": boom}, {}, {})
        self.assertEqual(result.outcome, VerificationOutcome.UNKNOWN)


class RecoverySafetyTests(unittest.TestCase):
    """MOCKED: recovery decision logic and unsafe-retry prevention."""

    def test_high_risk_capability_is_not_recoverable(self):
        rec = RecoveryEngine()
        rec.register_rollback("create_file", {"path": "nope"})
        self.assertFalse(rec.is_recoverable("shutdown", {"risk_tier": "High"}))

    def test_non_recoverable_capability_blocklist(self):
        rec = RecoveryEngine()
        rec.register_rollback("create_file", {"path": "nope"})
        for cap in ["shutdown", "restart", "kill_process", "empty_recycle_bin", "wifi_off"]:
            self.assertFalse(rec.is_recoverable(cap, {"risk_tier": "Low"}), cap)

    def test_metadata_recoverable_false_blocks_recovery(self):
        rec = RecoveryEngine()
        rec.register_rollback("create_file", {"path": "nope"})
        self.assertFalse(rec.is_recoverable("open_app", {"recoverable": False}))

    def test_recoverable_only_with_a_hook_or_recovery(self):
        rec = RecoveryEngine()
        self.assertFalse(rec.is_recoverable("open_app", {"risk_tier": "Low"}))
        rec.register_rollback("create_file", {"path": "nope"})
        self.assertTrue(rec.is_recoverable("open_app", {"risk_tier": "Low"}))

    def test_recover_skips_non_recoverable_and_does_not_run_rollback(self):
        rec = RecoveryEngine()
        ran = []
        rec.register_rollback("create_file", {"path": "nope"})
        # Monkeypatch execute_rollback to detect invocation.
        rec.execute_rollback = lambda speech: ran.append(True) or True
        record = rec.recover("kill_process", {"risk_tier": "High"})
        self.assertFalse(record["attempted"])
        self.assertEqual(ran, [])

    def test_recover_runs_compensating_action_for_recoverable(self):
        rec = RecoveryEngine()
        ran = []
        rec.register_rollback("create_file", {"path": "nope"})
        rec.execute_rollback = lambda speech: ran.append(True) or True
        record = rec.recover("open_app", {"risk_tier": "Low"})
        self.assertTrue(record["attempted"])
        self.assertTrue(record["succeeded"])
        self.assertEqual(ran, [True])


if __name__ == "__main__":
    unittest.main()
