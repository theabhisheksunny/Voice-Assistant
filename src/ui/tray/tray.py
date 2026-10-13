"""System Tray - runs silently, no window, no taskbar."""
import logging
import os
import json
import datetime
import threading

from PIL import Image, ImageDraw
from pystray import Icon, Menu, MenuItem
from src.config.settings import PERSIST_DIR

logger = logging.getLogger(__name__)


class TrayApp:
    def __init__(self, assistant):
        self.assistant = assistant
        self.icon = None
        self.stopping = False
        self._icon_cache = {}
        self._last_tooltip = None
        self._last_state = None

    def run(self):
        self.icon = Icon(
            "Voice Assistant",
            icon=self._make_icon("default"),
            title="Voice Assistant - Starting...",
            menu=Menu(
                MenuItem("Voice Assistant", None, enabled=False),
                MenuItem(lambda item: "Status: Sleeping (Click to Wake)" if self.assistant.sleeping else "Status: Active (Click to Sleep)", self._toggle_sleep),
                Menu.SEPARATOR,
                MenuItem("Open Settings", self._open_settings),
                MenuItem("Open Diagnostics", self._open_diagnostics),
                MenuItem("Open Notes", self._open_notes),
                MenuItem("Open Logs", self._open_logs),
                MenuItem("About", self._about),
                Menu.SEPARATOR,
                MenuItem("Exit", self._exit),
            ),
        )
        worker = threading.Thread(target=self._run_assistant, daemon=True)
        worker.start()
        logger.info("Starting tray icon.")
        self.icon.run()

    def _run_assistant(self):
        import pythoncom
        pythoncom.CoInitialize()
        while not self.stopping:
            try:
                self.assistant.set_tray(self)
                self.assistant.run()
                if self.stopping or not self.assistant.running:
                    return
                logger.error("Assistant stopped unexpectedly; restarting voice loop.")
            except Exception:
                logger.exception("Assistant thread crashed; restarting voice loop.")
            self.update_tooltip("Restarting...")
            try:
                self.assistant.stop()
            except Exception:
                logger.exception("Failed to stop crashed assistant cleanly.")
            if self.stopping:
                return
            from src.voice.audio.assistant import Assistant
            self.assistant = Assistant()
            threading.Event().wait(2)

    def update_tooltip(self, text):
        if self.icon:
            title = f"Voice Assistant - {text}"
            state = self._state_from_tooltip(text)

            if title != self._last_tooltip:
                self.icon.title = title
                self._last_tooltip = title

            if state != self._last_state:
                self.icon.icon = self._make_icon(state)
                self._last_state = state

    def _state_from_tooltip(self, text):
        text_lower = (text or "").lower()
        if "listening" in text_lower:
            return "listening"
        if "processing" in text_lower:
            return "processing"
        if "speaking" in text_lower:
            return "speaking"
        if "paused" in text_lower:
            return "paused"
        if "error" in text_lower or "failed" in text_lower or "crashed" in text_lower:
            return "error"
        if "sleeping" in text_lower:
            return "sleeping"
        return "default"

    def _toggle_sleep(self, icon, item):
        if self.assistant.sleeping:
            self.assistant.wake_up(speak_greeting=True)
        else:
            self.assistant.go_to_sleep(speak_farewell=True)

    def _open_notes(self, icon=None, item=None):
        try:
            from src.config.settings import NOTES_FILE
            p = os.path.expandvars(NOTES_FILE)
            if not os.path.exists(p):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write("")
            os.startfile(p)
        except Exception:
            logger.exception("Failed to open notes.")

    def _open_settings(self, icon=None, item=None):
        try:
            from src.config.settings import USER_SETTINGS_FILE
            if not os.path.exists(USER_SETTINGS_FILE):
                os.makedirs(os.path.dirname(USER_SETTINGS_FILE), exist_ok=True)
                with open(USER_SETTINGS_FILE, "w", encoding="utf-8") as f:
                    json.dump({}, f, indent=2)
            os.startfile(USER_SETTINGS_FILE)
        except Exception:
            logger.exception("Failed to open settings.")

    def _open_diagnostics(self, icon=None, item=None):
        try:
            diagnostics_path = os.path.join(PERSIST_DIR, "logs", "diagnostics.json")
            os.makedirs(os.path.dirname(diagnostics_path), exist_ok=True)
            payload = {
                "timestamp": datetime.datetime.now().isoformat(),
                "assistant": {
                    "running": getattr(self.assistant, "running", None),
                    "sleeping": getattr(self.assistant, "sleeping", None),
                },
                "speech": self._speech_diagnostics(),
                "media": self._media_diagnostics(),
            }
            with open(diagnostics_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            os.startfile(diagnostics_path)
        except Exception:
            logger.exception("Failed to open diagnostics.")

    def _speech_diagnostics(self):
        speech = getattr(self.assistant, "speech", None)
        if speech and hasattr(speech, "get_diagnostics"):
            return speech.get_diagnostics()
        return {}

    def _media_diagnostics(self):
        media = getattr(self.assistant, "media", None)
        if media and hasattr(media, "get_session_state"):
            return media.get_session_state()
        return {}

    def _open_logs(self, icon=None, item=None):
        try:
            log_dir = os.path.join(PERSIST_DIR, "logs")
            p = os.path.join(log_dir, "assistant.log")
            if os.path.exists(p):
                os.startfile(p)
        except Exception:
            logger.exception("Failed to open logs.")

    def _about(self, icon=None, item=None):
        import ctypes
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                "Baby Voice Assistant v1.1\n\nYour professional Windows voice assistant.\nSay 'Hey Baby' to get started!",
                "About Voice Assistant",
                0x40
            )
        except Exception:
            pass

    def _exit(self, icon, item):
        self.stopping = True
        self.assistant.stop()
        if self.icon:
            self.icon.stop()

    def _make_icon(self, state="default"):
        if state in self._icon_cache:
            return self._icon_cache[state]

        # Siri/Google style glowing orb representing assistant states
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        
        # Outer dark glassmorphic boundary (Slate 900)
        d.ellipse([2, 2, 62, 62], fill=(15, 23, 42, 240))
        
        if state == "listening":
            # Emerald green glow
            d.ellipse([10, 10, 54, 54], fill=(5, 150, 105, 60))
            d.ellipse([18, 18, 46, 46], fill=(16, 185, 129, 255))
            d.ellipse([24, 24, 40, 40], fill=(110, 231, 183, 255))
        elif state == "sleeping":
            # Crimson red glow
            d.ellipse([10, 10, 54, 54], fill=(220, 38, 38, 60))
            d.ellipse([18, 18, 46, 46], fill=(239, 68, 68, 255))
            d.ellipse([24, 24, 40, 40], fill=(252, 165, 165, 255))
        elif state == "processing":
            # Electric blue glow
            d.ellipse([10, 10, 54, 54], fill=(37, 99, 235, 60))
            d.ellipse([18, 18, 46, 46], fill=(59, 130, 246, 255))
            d.ellipse([24, 24, 40, 40], fill=(147, 197, 253, 255))
        elif state == "speaking":
            # Mint green glow
            d.ellipse([10, 10, 54, 54], fill=(20, 184, 166, 60))
            d.ellipse([18, 18, 46, 46], fill=(45, 212, 191, 255))
            d.ellipse([24, 24, 40, 40], fill=(153, 246, 228, 255))
        elif state == "paused":
            # Neutral violet glow
            d.ellipse([10, 10, 54, 54], fill=(124, 58, 237, 60))
            d.ellipse([18, 18, 46, 46], fill=(139, 92, 246, 255))
            d.ellipse([24, 24, 40, 40], fill=(221, 214, 254, 255))
        elif state == "error":
            # Red warning glow
            d.ellipse([10, 10, 54, 54], fill=(190, 18, 60, 60))
            d.ellipse([18, 18, 46, 46], fill=(225, 29, 72, 255))
            d.ellipse([24, 24, 40, 40], fill=(254, 205, 211, 255))
        else: # default / warning / restarting / starting
            # Amber orange glow
            d.ellipse([10, 10, 54, 54], fill=(217, 119, 6, 60))
            d.ellipse([18, 18, 46, 46], fill=(245, 158, 11, 255))
            d.ellipse([24, 24, 40, 40], fill=(253, 230, 138, 255))
            
        self._icon_cache[state] = img
        return img
