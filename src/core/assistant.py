"""Main Assistant - wake word loop + gesture monitoring."""
import logging
import os
import random
import time

from src.config.settings import FAREWELL, GREETING, LISTEN_HEARTBEAT_SECONDS, WAKE_ALIASES, WAKE_WORDS
from src.core.gestures import GestureMonitor
from src.core.router import CommandRouter
from src.core.speech import SpeechEngine
from src.utils.vocab import addr

logger = logging.getLogger(__name__)

GREETINGS = [
    "Yes? What can I do for you, {a}?",
    "At your service, {a}.",
    "Bol {a}, kya chahiye?",
    "Haan {a}, I'm listening.",
    "Ready, {a}.",
]


class Assistant:
    def __init__(self):
        self.speech = SpeechEngine()
        self.router = CommandRouter(self.speech)
        self.gestures = GestureMonitor(self.speech)
        self.running = True
        self.tray = None
        self._last_heartbeat = 0

    def set_tray(self, tray):
        self.tray = tray

    def stop(self):
        self.running = False
        self.speech.stop()
        self.gestures.stop()

    def run(self):
        try:
            self.speech.speak(GREETING)
            self.gestures.start()
            if self.tray:
                self.tray.update_tooltip("Listening...")
        except Exception:
            logger.exception("Assistant failed during startup.")
            if self.tray:
                self.tray.update_tooltip("Startup failed - see logs")
            return

        while self.running:
            try:
                self._heartbeat()
                text = self.speech.listen_passive()
                if not self.running:
                    break
                if not text:
                    continue

                text = self._normalize_wake_words(text)
                wake = next((w for w in WAKE_WORDS if w in text), None)
                if not wake:
                    logger.info("Ignored because no wake word matched: %s", text)
                    continue

                cmd = text.split(wake, 1)[-1].strip()
                logger.info("Wake word matched: %s; command: %s", wake, cmd)
                if self.tray:
                    self.tray.update_tooltip("Processing...")
                self.gestures.reset_idle()

                if cmd:
                    if not self.router.process(cmd):
                        self._shutdown()
                        return
                else:
                    self.speech.speak(random.choice(GREETINGS).replace("{a}", addr()))
                    if not self.running:
                        break
                    follow = self.speech.listen_active()
                    if not self.running:
                        break
                    if follow:
                        follow = self._normalize_wake_words(follow)
                        for w in WAKE_WORDS:
                            follow = follow.replace(w, "").strip()
                        if follow and not self.router.process(follow):
                            self._shutdown()
                            return

                if self.tray:
                    self.tray.update_tooltip("Listening...")
            except Exception as e:
                if not self.running:
                    break
                logger.error("Loop: %s", e, exc_info=True)
                if self.tray:
                    self.tray.update_tooltip("Listening error - retrying")
                time.sleep(0.5)

    def _shutdown(self):
        self.running = False
        self.speech.speak(FAREWELL)
        self.speech.stop()
        time.sleep(1)
        os._exit(0)

    def _normalize_wake_words(self, text):
        for alias, wake in WAKE_ALIASES.items():
            text = text.replace(alias, wake)
        return text

    def _heartbeat(self):
        now = time.time()
        if now - self._last_heartbeat >= LISTEN_HEARTBEAT_SECONDS:
            self._last_heartbeat = now
            logger.info("Heartbeat: listening for wake words.")
            if self.tray:
                self.tray.update_tooltip("Listening...")
