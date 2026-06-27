"""
Recovery Engine - manages retry configurations, failure classifications, and transactional rollbacks.
"""
import logging

logger = logging.getLogger(__name__)


class RecoveryEngine:
    def __init__(self):
        # Keeps track of resources to roll back in case of transaction failure
        self.rollback_registry = []

    def register_rollback(self, action_type: str, undo_data: dict):
        """Registers a reverse action to execute on failure (transaction boundary)."""
        self.rollback_registry.append((action_type, undo_data))
        logger.info(f"Registered rollback action for: {action_type}")

    def execute_rollback(self, speech_engine) -> bool:
        """Runs the rollback pipeline to clean up state upon execution failure."""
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
                        logger.info(f"Rollback: Removed temporary file {path}")
                elif action == "launch_process":
                    import psutil
                    pid = data.get("pid")
                    if pid:
                        proc = psutil.Process(pid)
                        proc.kill()
                        logger.info(f"Rollback: Terminated process PID {pid}")
                elif action == "audio_mute":
                    # Restore previous mute state
                    previous_state = data.get("muted", False)
                    import pythoncom
                    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
                    from comtypes import CLSCTX_ALL
                    from ctypes import cast, POINTER
                    
                    pythoncom.CoInitialize()
                    devices = AudioUtilities.GetSpeakers()
                    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                    volume = cast(interface, POINTER(IAudioEndpointVolume))
                    volume.SetMute(previous_state, None)
                    logger.info(f"Rollback: Restored audio mute state to {previous_state}")
            except Exception as e:
                logger.error(f"Rollback action '{action}' failed: {e}")
                success = False
                
        if speech_engine:
            speech_engine.speak("An error occurred. I have restored the previous settings.")
        return success

    def clear(self):
        self.rollback_registry.clear()
