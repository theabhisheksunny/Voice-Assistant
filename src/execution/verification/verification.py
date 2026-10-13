"""
Verification Engine - verifies action executions and outcomes against real,
observable system state.

Design goals:
- Never report an unobserved or unobservable outcome as VERIFIED.
- Distinguish VERIFIED / FAILED / UNKNOWN / NOT_APPLICABLE explicitly.
- Use bounded, non-blocking polling for time-sensitive state so the tray app
  stays responsive and command execution never blocks indefinitely.

Backward compatibility:
- ``verify_outcome(goal, expected_state)`` still accepts the legacy
  ``expected_state`` dict and still returns a truthy value for an empty
  expected state (treated as NOT_APPLICABLE). Callers that want the explicit
  outcome should use ``verify(...)`` which returns a ``VerificationResult``.
"""
import logging
import os
import time
from enum import Enum

import psutil

logger = logging.getLogger(__name__)

# Bounded polling defaults. Kept small so command execution and the tray UI
# remain responsive. Verifiers poll at most until ``timeout`` seconds elapse.
DEFAULT_POLL_TIMEOUT = 2.0
DEFAULT_POLL_INTERVAL = 0.15


class VerificationOutcome(Enum):
    """Explicit, mutually exclusive verification outcomes."""

    VERIFIED = "verified"            # Expected postcondition was observed.
    FAILED = "failed"               # A reliable check confirmed the wrong state.
    UNKNOWN = "unknown"             # State could not be inspected reliably.
    NOT_APPLICABLE = "not_applicable"  # Verification does not apply to this op.


class VerificationResult:
    """Result of a verification attempt.

    ``is_success`` is True only for VERIFIED and NOT_APPLICABLE. UNKNOWN is
    never treated as success and never as a confirmed failure.
    """

    def __init__(self, outcome: VerificationOutcome, detail: str = "", observed=None):
        self.outcome = outcome
        self.detail = detail
        self.observed = observed

    @property
    def is_verified(self) -> bool:
        return self.outcome is VerificationOutcome.VERIFIED

    @property
    def is_failed(self) -> bool:
        return self.outcome is VerificationOutcome.FAILED

    @property
    def is_unknown(self) -> bool:
        return self.outcome is VerificationOutcome.UNKNOWN

    @property
    def is_success(self) -> bool:
        """True only when the outcome is not a confirmed/unknown problem."""
        return self.outcome in (VerificationOutcome.VERIFIED, VerificationOutcome.NOT_APPLICABLE)

    def to_audit(self) -> dict:
        return {"outcome": self.outcome.value, "detail": self.detail}

    def __bool__(self) -> bool:
        return self.is_success

    def __repr__(self) -> str:
        return f"VerificationResult({self.outcome.value}, detail={self.detail!r})"


def verified(detail: str = "", observed=None) -> VerificationResult:
    return VerificationResult(VerificationOutcome.VERIFIED, detail, observed)


def failed(detail: str = "", observed=None) -> VerificationResult:
    return VerificationResult(VerificationOutcome.FAILED, detail, observed)


def unknown(detail: str = "", observed=None) -> VerificationResult:
    return VerificationResult(VerificationOutcome.UNKNOWN, detail, observed)


def not_applicable(detail: str = "") -> VerificationResult:
    return VerificationResult(VerificationOutcome.NOT_APPLICABLE, detail)


def _poll_until(predicate, timeout: float, interval: float, cancel_event=None):
    """Poll ``predicate`` until it returns a truthy value or ``timeout`` elapses.

    Returns the last predicate value. Honors an optional ``cancel_event`` so a
    shutting-down tray app can abort promptly. This never blocks longer than
    ``timeout`` seconds.
    """
    deadline = time.monotonic() + max(0.0, timeout)
    last = predicate()
    if last:
        return last
    while time.monotonic() < deadline:
        if cancel_event is not None and cancel_event.is_set():
            break
        time.sleep(interval)
        last = predicate()
        if last:
            return last
    return last


class VerificationEngine:
    def __init__(self, poll_timeout: float = DEFAULT_POLL_TIMEOUT, poll_interval: float = DEFAULT_POLL_INTERVAL):
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval

    # ------------------------------------------------------------------
    # Low-level observers (return observed state or None when unobservable)
    # ------------------------------------------------------------------
    def observe_process_running(self, process_names) -> bool:
        """True if any of the given process names is currently running.

        ``process_names`` may be a single string or an iterable of names.
        Returns a bool (observable); raises are swallowed into None by callers.
        """
        if isinstance(process_names, str):
            names = {process_names}
        else:
            names = set(process_names or [])
        wanted = {n.lower().replace(".exe", "") for n in names if n}
        if not wanted:
            return False
        for proc in psutil.process_iter(["name"]):
            proc_name = (proc.info.get("name") or "").lower()
            proc_base = proc_name[:-4] if proc_name.endswith(".exe") else proc_name
            if proc_base in wanted or any(w in proc_base for w in wanted):
                return True
        return False

    def observe_file_exists(self, file_path: str) -> bool:
        return os.path.exists(os.path.expandvars(file_path))

    def observe_volume(self):
        """Return system volume 0-100, or None if unobservable."""
        if os.name != "nt":
            return None
        try:
            import pythoncom
            from comtypes import CLSCTX_ALL
            from ctypes import POINTER, cast
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            pythoncom.CoInitialize()
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            return int(round(volume.GetMasterVolumeLevelScalar() * 100))
        except Exception as e:
            logger.warning("Volume state could not be observed: %s", e)
            return None

    def observe_mute(self):
        """Return bool mute state, or None if unobservable."""
        if os.name != "nt":
            return None
        try:
            import pythoncom
            from comtypes import CLSCTX_ALL
            from ctypes import POINTER, cast
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            pythoncom.CoInitialize()
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            return bool(volume.GetMute())
        except Exception as e:
            logger.warning("Mute state could not be observed: %s", e)
            return None

    def observe_brightness(self, client=None):
        """Return brightness 0-100, or None if unobservable.

        A WMI client may be supplied to avoid re-creating a COM object on every
        call (repeated ``wmi.WMI`` instantiation inside a tight loop is slow and
        can destabilize COM). When omitted, a short-lived client is created.
        """
        if os.name != "nt":
            return None
        try:
            import pythoncom

            pythoncom.CoInitialize()
            if client is None:
                import wmi

                client = wmi.WMI(namespace="wmi")
            return int(client.WmiMonitorBrightness()[0].CurrentBrightness)
        except Exception as e:
            logger.warning("Brightness state could not be observed: %s", e)
            return None

    def _wmi_client(self):
        """Create a reusable WMI client, or None if unavailable."""
        if os.name != "nt":
            return None
        try:
            import pythoncom
            import wmi

            pythoncom.CoInitialize()
            return wmi.WMI(namespace="wmi")
        except Exception as e:
            logger.warning("WMI client unavailable: %s", e)
            return None

    # ------------------------------------------------------------------
    # Verifiers (return VerificationResult)
    # ------------------------------------------------------------------
    def verify_process_running(self, process_names, expected_running: bool = True, cancel_event=None) -> VerificationResult:
        try:
            observed = _poll_until(
                lambda: self.observe_process_running(process_names) == expected_running,
                self.poll_timeout,
                self.poll_interval,
                cancel_event,
            )
        except Exception as e:
            logger.warning("Process verification raised; treating as UNKNOWN: %s", e)
            return unknown(f"process check error: {e}")
        if observed:
            return verified(f"process state matched expected_running={expected_running}")
        return failed(f"process did not reach expected_running={expected_running}")

    def verify_volume(self, expected: int, tolerance: int = 3, cancel_event=None) -> VerificationResult:
        def check():
            actual = self.observe_volume()
            return actual if actual is not None and abs(actual - expected) <= tolerance else None

        observed = _poll_until(check, self.poll_timeout, self.poll_interval, cancel_event)
        if observed is not None:
            return verified(f"volume ~= {expected}", observed=observed)
        final = self.observe_volume()
        if final is None:
            return unknown("volume unobservable")
        return failed(f"volume {final} != expected {expected}", observed=final)

    def verify_mute(self, expected_muted: bool, cancel_event=None) -> VerificationResult:
        def check():
            actual = self.observe_mute()
            return True if actual is not None and actual == expected_muted else None

        matched = _poll_until(check, self.poll_timeout, self.poll_interval, cancel_event)
        if matched:
            return verified(f"mute == {expected_muted}", observed=expected_muted)
        final = self.observe_mute()
        if final is None:
            return unknown("mute unobservable")
        return failed(f"mute {final} != expected {expected_muted}", observed=final)

    def verify_brightness(self, expected: int, tolerance: int = 5, cancel_event=None) -> VerificationResult:
        # Brightness writes apply synchronously on Windows. Observe with a
        # single reused WMI client over a few low-frequency samples rather than
        # recreating a COM object in a tight loop (which is slow and can
        # destabilize COM).
        client = self._wmi_client()
        if client is None and os.name == "nt":
            # Fall back to one-shot observation if we could not build a client.
            final = self.observe_brightness()
            if final is None:
                return unknown("brightness unobservable")
            if abs(final - expected) <= tolerance:
                return verified(f"brightness ~= {expected}", observed=final)
            return failed(f"brightness {final} != expected {expected}", observed=final)

        final = None
        for attempt in range(3):
            if cancel_event is not None and cancel_event.is_set():
                break
            final = self.observe_brightness(client)
            if final is not None and abs(final - expected) <= tolerance:
                return verified(f"brightness ~= {expected}", observed=final)
            time.sleep(0.1)

        if final is None:
            return unknown("brightness unobservable")
        return failed(f"brightness {final} != expected {expected}", observed=final)

    # ------------------------------------------------------------------
    # expected_state driven verification (legacy-compatible shape)
    # ------------------------------------------------------------------
    def verify_expected_state(self, expected_state: dict, cancel_event=None) -> VerificationResult:
        """Verify a declarative expected_state dict.

        Recognized keys: process+running, file+exists, audio_muted, volume,
        brightness. Returns NOT_APPLICABLE for an empty dict. If any sub-check
        is FAILED the result is FAILED; else if any is UNKNOWN the result is
        UNKNOWN; else VERIFIED.
        """
        if not expected_state:
            return not_applicable("no expected_state declared")

        results = []
        if "process" in expected_state:
            results.append(
                self.verify_process_running(
                    expected_state["process"],
                    expected_state.get("running", True),
                    cancel_event,
                )
            )
        if "file" in expected_state:
            exists = self.observe_file_exists(expected_state["file"])
            want = expected_state.get("exists", True)
            results.append(
                verified("file state matched") if exists == want
                else failed(f"file existence {exists} != expected {want}")
            )
        if "audio_muted" in expected_state:
            results.append(self.verify_mute(bool(expected_state["audio_muted"]), cancel_event))
        if "volume" in expected_state:
            results.append(
                self.verify_volume(int(expected_state["volume"]), expected_state.get("tolerance", 3), cancel_event)
            )
        if "brightness" in expected_state:
            results.append(
                self.verify_brightness(
                    int(expected_state["brightness"]), expected_state.get("tolerance", 5), cancel_event
                )
            )

        if not results:
            return unknown("expected_state had no recognized keys")
        if any(r.is_failed for r in results):
            return failed("; ".join(r.detail for r in results if r.is_failed))
        if any(r.is_unknown for r in results):
            return unknown("; ".join(r.detail for r in results if r.is_unknown))
        return verified("all expected_state checks matched")

    def verify(self, cap_name: str, metadata: dict, params: dict, context: dict = None, cancel_event=None) -> VerificationResult:
        """Primary entry point used by the router.

        Resolution order:
        1. A capability-specific ``verifier`` callable in metadata, called as
           ``verifier(engine, params, metadata, context) -> VerificationResult``.
        2. A declarative ``expected_state`` dict.
        3. Otherwise NOT_APPLICABLE (no observable postcondition declared).
        """
        metadata = metadata or {}
        context = context or {}

        verifier = metadata.get("verifier")
        if callable(verifier):
            try:
                result = verifier(self, params or {}, metadata, context)
                if isinstance(result, VerificationResult):
                    return result
                # Tolerate a verifier returning a bare bool.
                return verified("verifier returned truthy") if result else failed("verifier returned falsy")
            except Exception as e:
                logger.warning("Custom verifier for '%s' raised; treating as UNKNOWN: %s", cap_name, e)
                return unknown(f"verifier error: {e}")

        expected_state = metadata.get("expected_state")
        if callable(expected_state):
            try:
                expected_state = expected_state(params or {}, context)
            except Exception as e:
                logger.warning("expected_state factory for '%s' raised: %s", cap_name, e)
                return unknown(f"expected_state factory error: {e}")

        return self.verify_expected_state(expected_state or {}, cancel_event)

    # ------------------------------------------------------------------
    # Legacy API (kept so existing callers/tests do not break)
    # ------------------------------------------------------------------
    def verify_process_running_bool(self, process_name: str) -> bool:
        try:
            return self.observe_process_running(process_name)
        except Exception as e:
            logger.error("Error during process verification: %s", e)
            return False

    def verify_file_created(self, file_path: str) -> bool:
        return self.observe_file_exists(file_path)

    def verify_audio_mute_state(self) -> bool:
        observed = self.observe_mute()
        return bool(observed)

    def verify_outcome(self, goal: str, expected_state: dict) -> bool:
        """Legacy boolean gate. Empty expected_state => True (NOT_APPLICABLE).

        Note: this returns a bool for backward compatibility. UNKNOWN maps to
        False here (cannot confirm), but the router now uses ``verify(...)`` and
        inspects the explicit outcome instead of this method.
        """
        result = self.verify_expected_state(expected_state or {})
        logger.info("Verification outcome for goal '%s': %s", goal, result)
        return result.is_success
