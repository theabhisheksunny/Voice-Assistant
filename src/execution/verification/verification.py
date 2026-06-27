"""
Verification Engine - verifies action executions, outcomes, and goal convergence.
"""
import os
import logging
import psutil

logger = logging.getLogger(__name__)


class VerificationEngine:
    def __init__(self):
        pass

    def verify_process_running(self, process_name: str) -> bool:
        """Checks if a process name is actively running in the OS scheduler."""
        p_name = process_name.lower().replace(".exe", "")
        try:
            for proc in psutil.process_iter(['name']):
                proc_name = proc.info.get('name')
                if proc_name and p_name in proc_name.lower():
                    return True
        except Exception as e:
            logger.error(f"Error during process verification: {e}")
        return False

    def verify_file_created(self, file_path: str) -> bool:
        """Verifies if a target file exists on disk."""
        resolved = os.path.expandvars(file_path)
        return os.path.exists(resolved)

    def verify_audio_mute_state(self) -> bool:
        """Verifies current audio mute state on Windows using pycaw."""
        if os.name == 'nt':
            try:
                import pythoncom
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
                from comtypes import CLSCTX_ALL
                from ctypes import cast, POINTER
                
                pythoncom.CoInitialize()
                devices = AudioUtilities.GetSpeakers()
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                volume = cast(interface, POINTER(IAudioEndpointVolume))
                return volume.GetMute()
            except Exception as e:
                logger.error(f"Could not verify audio mute state: {e}")
        return False

    def verify_outcome(self, goal: str, expected_state: dict) -> bool:
        """
        Generic verification gate checking if a target state matches actual states.
        e.g., expected_state = {"process": "notepad.exe", "running": True}
        """
        if not expected_state:
            return True
            
        success = True
        if "process" in expected_state:
            is_running = self.verify_process_running(expected_state["process"])
            expected_running = expected_state.get("running", True)
            if is_running != expected_running:
                logger.warning(f"Verification fail: process '{expected_state['process']}' running state was {is_running}, expected {expected_running}")
                success = False
                
        if "file" in expected_state:
            exists = self.verify_file_created(expected_state["file"])
            expected_exists = expected_state.get("exists", True)
            if exists != expected_exists:
                logger.warning(f"Verification fail: file '{expected_state['file']}' existence state was {exists}, expected {expected_exists}")
                success = False

        if "audio_muted" in expected_state:
            is_muted = self.verify_audio_mute_state()
            expected_muted = expected_state.get("audio_muted", True)
            if is_muted != expected_muted:
                logger.warning(f"Verification fail: audio mute state was {is_muted}, expected {expected_muted}")
                success = False

        logger.info(f"Verification outcome for goal '{goal}': {success}")
        return success
