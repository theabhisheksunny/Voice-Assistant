"""Main Assistant - wake word loop + gesture monitoring."""
import logging, time, os, random
from src.config.settings import WAKE_WORDS, GREETING, FAREWELL
from src.core.speech import SpeechEngine
from src.core.router import CommandRouter
from src.core.gestures import GestureMonitor
from src.utils.vocab import addr

logger = logging.getLogger(__name__)

GREETINGS = [
    f"Yes? What can I do for you, {{a}}?",
    f"At your service, {{a}}.",
    f"Bol {{a}}, kya chahiye?",
    f"Haan {{a}}, I'm listening.",
    f"Ready, {{a}}.",
]


class Assistant:
    def __init__(self):
        self.speech = SpeechEngine()
        self.router = CommandRouter(self.speech)
        self.gestures = GestureMonitor(self.speech)
        self.running = True
        self.tray = None

    def set_tray(self, tray):
        self.tray = tray

    def stop(self):
        self.running = False
        self.speech.stop()
        self.gestures.stop()

    def run(self):
        self.speech.speak(GREETING)
        self.gestures.start()
        if self.tray: self.tray.update_tooltip("Listening...")

        while self.running:
            try:
                text = self.speech.listen_passive()
                if not self.running: break
                if not text: continue

                wake = next((w for w in WAKE_WORDS if w in text), None)
                if not wake: continue

                if self.tray: self.tray.update_tooltip("Processing...")
                self.gestures.reset_idle()

                cmd = text.split(wake, 1)[-1].strip()
                if cmd:
                    if not self.router.process(cmd):
                        self._shutdown(); return
                else:
                    self.speech.speak(random.choice(GREETINGS).replace("{a}", addr()))
                    if not self.running: break
                    follow = self.speech.listen_active()
                    if not self.running: break
                    if follow:
                        for w in WAKE_WORDS: follow = follow.replace(w, "").strip()
                        if follow and not self.router.process(follow):
                            self._shutdown(); return

                if self.tray: self.tray.update_tooltip("Listening...")
            except Exception as e:
                if not self.running: break
                logger.error(f"Loop: {e}", exc_info=True)
                time.sleep(0.5)

    def _shutdown(self):
        self.running = False
        self.speech.stop()
        self.speech.speak(FAREWELL)
        time.sleep(1)
        os._exit(0)
