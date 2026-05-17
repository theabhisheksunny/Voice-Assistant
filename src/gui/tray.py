"""System Tray - runs silently, no window, no taskbar."""
import os, threading, logging
from pystray import Icon, Menu, MenuItem
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)


class TrayApp:
    def __init__(self, assistant):
        self.assistant = assistant
        self.icon = None

    def run(self):
        threading.Thread(target=self._run_assistant, daemon=True).start()
        self.icon = Icon("Voice Assistant", icon=self._make_icon(),
                         title="Voice Assistant - Listening...",
                         menu=Menu(
                             MenuItem("🤖 Voice Assistant", None, enabled=False),
                             MenuItem("Say 'Hey Baby' to activate", None, enabled=False),
                             Menu.SEPARATOR,
                             MenuItem("Exit", self._exit),
                         ))
        self.icon.run()

    def _run_assistant(self):
        self.assistant.set_tray(self)
        self.assistant.run()

    def update_tooltip(self, text):
        if self.icon: self.icon.title = f"Voice Assistant - {text}"

    def _exit(self, icon, item):
        self.assistant.stop()
        if self.icon: self.icon.stop()
        os._exit(0)

    def _make_icon(self):
        p = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "logo.png")
        if os.path.exists(p):
            try: return Image.open(p).resize((64,64))
            except: pass
        img = Image.new("RGBA",(64,64),(0,0,0,0))
        d = ImageDraw.Draw(img)
        d.ellipse([2,2,62,62], fill=(26,26,46))
        d.ellipse([12,12,52,52], fill=(15,52,96))
        d.ellipse([20,20,44,44], fill=(233,69,96))
        d.ellipse([24,24,36,36], fill=(255,150,150,200))
        return img
