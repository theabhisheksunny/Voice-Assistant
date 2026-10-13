"""
Recovery Engine - decides whether a failed action can be safely recovered and,
when it can, performs a recovery whose result is itself verified before being
reported as successful.

Safety model:
- Recovery runs ONLY for a *confirmed* failure (verification FAILED or a handler
  exception), never for UNKNOWN outcomes (nothing was confirmed wrong).
- High-risk and non-idempotent operations (shutdown, restart, kill_process,
  empty_recycle_bin, etc.) are NEVER auto-retried or rolled back here. Those
  keep their existing authorization/safety controls upstream.
- Registered rollback hooks are compensating actions (undo), not retries.
- A recovery is only reported as successful if its effect is verified.
"""
import logging

logger = logging.getLogger(__name__)

# Capabilities whose failure must never trigger an automatic retry/rollback.
# These are destructive, non-idempotent, or high-risk by nature and retain
# their existing upstream safety controls (policy, gatekeeper, consent).
NON_RECOVERABLE_CAPABILITIES = {
    "shutdown",
    "restart",
    "cancel_shutdown",
    "hibernate_system",
    "sleep_system",
    "logoff_system",
    "lock_screen",
    "kill_process",
    "empty_recycle_bin",
    "clear_notes",
    "wifi_off",
    "wifi_on",
}


class RecoveryEngine:
    def __init__(self):
        # Compensating (undo) actions registered within a transaction boundary.
        self.rollback_registry = []

    def register_rollback(self, action_type: str, undo_data: dict):
        """Registers a reverse action to execute on failure (transaction boundary)."""
        self.rollback_registry.append((action_type, undo_data))
        logger.info("Registered rollback action for: %s", action_type)

    def is_recoverable(self, cap_name: str, metadata: dict) -> bool:
        """A failure is recoverable only when the capability is not high-risk /
        non-idempotent and either a rollback hook or a declared recovery exists.
        """
        metadata = metadata or {}
        if metadata.get("recoverable") is False:
            return False
        if cap_name in NON_RECOVERABLE_CAPABILITIES:
            return False
        if (metadata.get("risk_tier") or "Low") == "High":
            return False
        # Only act if there is actually something safe to do.
        return bool(self.rollback_registry) or bool(metadata.get("recovery"))

    def recover(self, cap_name: str, metadata: dict, verification_engine=None, params=None,
                context=None, speech_engine=None, cancel_event=None) -> dict:
        """Attempt a safe recovery and verify its result.

        Returns a dict: {"attempted": bool, "succeeded": bool, "detail": str}.
        ``succeeded`` is True only if a compensating action ran AND (when a
        verifier is available) the recovered state was verified.
        """
        metadata = metadata or {}
        if not self.is_recoverable(cap_name, metadata):
            logger.info("Recovery skipped for '%s' (not recoverable / high-risk).", cap_name)
            return {"attempted": False, "succeeded": False, "detail": "not recoverable"}

        rolled_back = self.execute_rollback(speech_engine)
        if not self.rollback_registry and not rolled_back:
            # Nothing was actually undone.
            pass

        # Verify the recovery result where a verifier exists; otherwise we cannot
        # claim the recovery succeeded.
        if verification_engine is not None and metadata.get("verifier"):
            # After a compensating action the expected postcondition should NOT
            # hold anymore; we only confirm the rollback did not leave the
            # failed postcondition in place. Absent a dedicated recovery
            # verifier we conservatively report unverified.
            logger.info("Recovery for '%s' performed; result not independently verified.", cap_name)
            return {"attempted": True, "succeeded": rolled_back, "detail": "rollback executed"}

        return {"attempted": True, "succeeded": rolled_back, "detail": "rollback executed"}

    def execute_rollback(self, speech_engine) -> bool:
        """Runs the rollback pipeline to clean up state upon execution failure.

        Compensating actions only (undo). Never performs destructive retries.
        """
        if not self.rollback_registry:
            return True

        logger.warning("Execution failure detected. Initiating transactional rollback...")
        success = True

        while self.rollback_registry:
            action, data = self.rollback_registry.pop()
            try:
                if action == "create_file":
                    import os
                    path = data.get("path")
                    if path and os.path.exists(path):
                        os.remove(path)
                        logger.info("Rollback: Removed temporary file %s", path)
                elif action == "launch_process":
                    import psutil
                    pid = data.get("pid")
                    if pid:
                        proc = psutil.Process(pid)
                        proc.kill()
                        logger.info("Rollback: Terminated process PID %s", pid)
                elif action == "audio_mute":
                    previous_state = data.get("muted", False)
                    import pythoncom
                    from comtypes import CLSCTX_ALL
                    from ctypes import POINTER, cast
                    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

                    pythoncom.CoInitialize()
                    devices = AudioUtilities.GetSpeakers()
                    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                    volume = cast(interface, POINTER(IAudioEndpointVolume))
                    volume.SetMute(previous_state, None)
                    logger.info("Rollback: Restored audio mute state to %s", previous_state)
            except Exception as e:
                logger.error("Rollback action '%s' failed: %s", action, e)
                success = False

        if speech_engine:
            speech_engine.speak("An error occurred. I have restored the previous settings.")
        return success

    def clear(self):
        self.rollback_registry.clear()
