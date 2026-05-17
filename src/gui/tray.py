"""System Tray - runs silently, no window, no taskbar."""
import logging
import os
import threading

from PIL import Image, ImageDraw
from pystray import Icon, Menu, MenuItem

logger = logging.getLogger(__name__)


class TrayApp:
    def __init__(self, assistant):
        self.assistant = assistant
        self.icon = None
        self.stopping = False

    def run(self):
        self.icon = Icon(
            "Voice Assistant",
            icon=self._make_icon(),
            title="Voice Assistant - Starting...",
            menu=Menu(
                MenuItem("Voice Assistant", None, enabled=False),
                MenuItem("Say 'Hey Baby' to activate", None, enabled=False),
                Menu.SEPARATOR,
                MenuItem("Exit", self._exit),
            ),
        )
        worker = threading.Thread(target=self._run_assistant, daemon=True)
        worker.start()
        logger.info("Starting tray icon.")
        self.icon.run()

    def _run_assistant(self):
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
            from src.core.assistant import Assistant
            self.assistant = Assistant()
            threading.Event().wait(2)

    def update_tooltip(self, text):
        if self.icon:
            self.icon.title = f"Voice Assistant - {text}"

    def _exit(self, icon, item):
        self.stopping = True
        self.assistant.stop()
        if self.icon:
            self.icon.stop()
        os._exit(0)

    def _make_icon(self):
        p = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "logo.png")
        if os.path.exists(p):
            try:
                return Image.open(p).resize((64, 64))
            except Exception:
                logger.exception("Failed to load tray icon from %s", p)
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse([2, 2, 62, 62], fill=(26, 26, 46))
        d.ellipse([12, 12, 52, 52], fill=(15, 52, 96))
        d.ellipse([20, 20, 44, 44], fill=(233, 69, 96))
        d.ellipse([24, 24, 36, 36], fill=(255, 150, 150, 200))
        return img
