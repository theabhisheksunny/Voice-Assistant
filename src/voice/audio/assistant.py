"""Main Assistant - wake word loop + gesture monitoring."""
import logging
import time

from src.config.settings import FAREWELL, GREETING, LISTEN_HEARTBEAT_SECONDS, WAKE_ALIASES, WAKE_WORDS
from src.voice.audio.gestures import GestureMonitor
from src.execution.router.router import CommandRouter
from src.voice.audio.speech import SpeechEngine
from src.media.media_session import get_media_controller

logger = logging.getLogger(__name__)

class Assistant:
    def __init__(self):
        self.speech = SpeechEngine()
        self.router = CommandRouter(self.speech)
        self.gestures = GestureMonitor(self.speech)
        self.running = True
        self.tray = None
        self._last_heartbeat = 0
        self._last_sleep_ignore_log = 0
        self.sleeping = True
        self.media = get_media_controller()
        self._media_paused_for_current_interaction = False

    def set_tray(self, tray):
        self.tray = tray

    def stop(self):
        self.running = False
        self.speech.stop()
        self.gestures.stop()

    def go_to_sleep(self, speak_farewell=True):
        self.sleeping = True
        if self.tray:
            self.tray.update_tooltip("Sleeping")
        if speak_farewell:
            from src.config.settings import FAREWELL
            self.speech.speak(FAREWELL)
        self.speech.set_user_interaction_active(False)
        self.speech.overlay.set_state("idle")

    def wake_up(self, speak_greeting=False):
        self.sleeping = False
        if self.tray:
            self.tray.update_tooltip("Listening...")
        media_paused = self._pause_background_media()
        if media_paused and self.tray:
            self.tray.update_tooltip("Listening - media paused")
        self.speech.set_user_interaction_active(True)
        self.speech.overlay.set_state("wakeword_detected")
        if speak_greeting:
            if self.tray:
                self.tray.update_tooltip("Speaking")
            self.speech.speak("I am awake. How can I help you?")
            if self.tray:
                self.tray.update_tooltip("Listening - media paused" if media_paused else "Listening...")

    def run(self):
        try:
            self.speech.speak(GREETING)
            self.gestures.start()
            if self.tray:
                self.tray.update_tooltip("Sleeping")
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
                
                if self.sleeping:
                    if wake:
                        # Check if a command was spoken along with the wake word
                        cmd = text.split(wake, 1)[-1].strip()
                        self.wake_up(speak_greeting=False)
                    else:
                        self._log_ignored_while_sleeping(text)
                        continue
                else:
                    if wake:
                        cmd = text.split(wake, 1)[-1].strip()
                    else:
                        cmd = text
                    self.speech.set_user_interaction_active(True)
                    self.speech.overlay.set_state("wakeword_detected")

                logger.info("Wake word matched or awake; command: %s", cmd)
                if self.tray:
                    self.tray.update_tooltip("Processing...")
                self.gestures.reset_idle()

                self.speech.set_user_interaction_active(True)
                try:
                    if cmd:
                        cmd = self.clarify_intent_if_needed(cmd)
                        if cmd:
                            self.speech.overlay.set_state("processing")
                            try:
                                if not self.router.process(cmd):
                                    self._finalize_media_pause(cmd)
                                    self.go_to_sleep(speak_farewell=True)
                                else:
                                    self._finalize_media_pause(cmd)
                                    self.go_to_sleep(speak_farewell=False)
                            finally:
                                self.speech.overlay.set_state("idle")
                        else:
                            self._resume_background_media_if_needed()
                            self.go_to_sleep(speak_farewell=False)
                    else:
                        if not self.running:
                            break
                        follow = self.speech.listen_active()
                        if not self.running:
                            break
                        if follow:
                            follow = self._normalize_wake_words(follow)
                            for w in WAKE_WORDS:
                                follow = follow.replace(w, "").strip()
                            follow = self.clarify_intent_if_needed(follow)
                            if follow:
                                self.speech.overlay.set_state("processing")
                                try:
                                    if not self.router.process(follow):
                                        self._finalize_media_pause(follow)
                                        self.go_to_sleep(speak_farewell=True)
                                    else:
                                        self._finalize_media_pause(follow)
                                        self.go_to_sleep(speak_farewell=False)
                                finally:
                                    self.speech.overlay.set_state("idle")
                            else:
                                self._resume_background_media_if_needed()
                                self.go_to_sleep(speak_farewell=False)
                        else:
                            self._resume_background_media_if_needed()
                            self.go_to_sleep(speak_farewell=False)
                finally:
                    self.speech.set_user_interaction_active(False)

                if self.tray:
                    self.tray.update_tooltip("Sleeping" if self.sleeping else "Listening...")
            except Exception as e:
                if not self.running:
                    break
                logger.error("Loop: %s", e, exc_info=True)
                if self._media_paused_for_current_interaction:
                    self._resume_background_media_if_needed()
                if self.tray:
                    self.tray.update_tooltip("Listening error - retrying")
                time.sleep(0.5)

    def _shutdown(self):
        self.running = False
        self.speech.speak(FAREWELL)
        self.speech.stop()
        time.sleep(1)

    def clarify_intent_if_needed(self, cmd: str) -> str:
        """Prompts the user for clarification if the command transcript is ambiguous."""
        cmd_clean = cmd.lower().strip()
        
        # Define ambiguity conditions
        ambiguous = False
        prompt_msg = ""
        
        if cmd_clean in ["play", "put on", "play music", "play song"]:
            ambiguous = True
            prompt_msg = "What song or playlist would you like me to play?"
        elif cmd_clean in ["open", "launch", "start", "run"]:
            ambiguous = True
            prompt_msg = "Which application or website would you like me to open?"
        elif cmd_clean in ["search", "google", "find"]:
            ambiguous = True
            prompt_msg = "What would you like me to search for?"
        
        if ambiguous:
            self.speech.speak(prompt_msg)
            clarified = self.speech.listen_active()
            if clarified:
                combined = f"{cmd_clean} {clarified.strip()}"
                logger.info(f"Clarified command: '{cmd}' -> '{combined}'")
                return combined
            else:
                self.speech.speak("I didn't catch that. Cancelling command.")
                return ""
        
        return cmd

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
                self.tray.update_tooltip("Sleeping" if self.sleeping else "Listening...")

    def _log_ignored_while_sleeping(self, text: str):
        now = time.time()
        if now - self._last_sleep_ignore_log >= 30:
            logger.info("Ignored while sleeping: %s", text)
            self._last_sleep_ignore_log = now

    def _pause_background_media(self):
        if self.media.pause_for_assistant():
            logger.info("Background media paused for active listening.")
            self._media_paused_for_current_interaction = True
            return True
        return False

    def _resume_background_media_if_needed(self):
        try:
            if self.media.resume_after_assistant():
                logger.info("Background media resumed after active listening.")
            self._media_paused_for_current_interaction = False
        except Exception:
            logger.exception("Failed to resume background media after active listening.")

    def _finalize_media_pause(self, cmd: str):
        if self._command_is_media_related(cmd):
            self.media.clear_assistant_pause()
            self._media_paused_for_current_interaction = False
        else:
            self._resume_background_media_if_needed()

    def _command_is_media_related(self, cmd: str) -> bool:
        text = (cmd or "").lower()
        media_keywords = [
            "play", "spotify", "youtube", "yt", "song", "music", "track",
            "playlist", "album", "artist", "podcast", "pause", "resume",
            "next track", "previous track", "video"
        ]
        return any(keyword in text for keyword in media_keywords)
