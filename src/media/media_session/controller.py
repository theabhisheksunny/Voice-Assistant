"""Best-effort Windows media session controller for Baby."""
import importlib
import logging
import os
import time

logger = logging.getLogger(__name__)


class MediaSessionController:
    def __init__(self):
        self._paused_for_assistant = False
        self._paused_source = None
        self._paused_at = 0.0
        self._known_media_apps = {
            "spotify", "chrome", "msedge", "firefox", "vlc",
            "wmplayer", "music", "itunes", "youtube",
        }

    def send_media_key(self, key: str) -> bool:
        try:
            pyautogui = importlib.import_module("pyautogui")
            pyautogui.press(key)
            return True
        except Exception:
            logger.exception("Failed to send media key: %s", key)
            return False

    def get_active_media_source(self):
        if os.name != "nt":
            return None

        try:
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
            sessions = AudioUtilities.GetAllSessions()
        except Exception:
            logger.exception("Unable to enumerate audio sessions.")
            return None

        candidates = []
        for session in sessions:
            try:
                process = getattr(session, "Process", None)
                if not process:
                    continue

                proc_name = (process.name() or "").lower()
                proc_base = proc_name[:-4] if proc_name.endswith(".exe") else proc_name
                if proc_base not in self._known_media_apps:
                    continue

                simple_volume = getattr(session, "SimpleAudioVolume", None)
                if simple_volume and simple_volume.GetMute():
                    continue

                peak = 0.0
                try:
                    meter = session._ctl.QueryInterface(IAudioMeterInformation)
                    peak = float(meter.GetPeakValue())
                except Exception:
                    peak = 0.0

                display_name = (getattr(session, "DisplayName", "") or "").strip() or proc_base
                candidates.append((peak, proc_base, display_name))
            except Exception:
                continue

        if not candidates:
            return None

        candidates.sort(reverse=True)
        peak, proc_base, display_name = candidates[0]
        if peak <= 0.001:
            return None
        return {
            "process": proc_base,
            "display_name": display_name,
            "peak": peak,
        }

    def get_session_state(self) -> dict:
        """Return observable media state for diagnostics and tests."""
        active_source = self.get_active_media_source()
        return {
            "paused_for_assistant": self._paused_for_assistant,
            "paused_source": self._paused_source,
            "paused_at": self._paused_at,
            "active_source": active_source,
        }

    def pause_for_assistant(self) -> bool:
        if self._paused_for_assistant:
            return True

        source = self.get_active_media_source()
        if not source:
            return False

        if self.send_media_key("playpause"):
            self._paused_for_assistant = True
            self._paused_source = source
            self._paused_at = time.time()
            logger.info("Paused active media source for assistant: %s; state=%s", source, self.get_session_state())
            return True
        return False

    def resume_after_assistant(self) -> bool:
        if not self._paused_for_assistant:
            return False

        try:
            # Avoid immediate double-toggle if another media action already took over.
            if time.time() - self._paused_at < 0.35:
                return False
            resumed = self.send_media_key("playpause")
            if resumed:
                logger.info("Resumed media source after assistant interaction: %s", self._paused_source)
            return resumed
        finally:
            self.clear_assistant_pause()

    def clear_assistant_pause(self):
        self._paused_for_assistant = False
        self._paused_source = None
        self._paused_at = 0.0

    def next_track(self) -> bool:
        return self.send_media_key("nexttrack")

    def previous_track(self) -> bool:
        return self.send_media_key("prevtrack")

    def toggle_play_pause(self) -> bool:
        return self.send_media_key("playpause")


_CONTROLLER = MediaSessionController()


def get_media_controller() -> MediaSessionController:
    return _CONTROLLER
