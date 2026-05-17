"""Speech Engine - TTS + Recognition. Two modes: passive & active."""
import logging
import speech_recognition as sr
import pyttsx3
from src.config.settings import (
    SPEECH_RATE, SPEECH_VOLUME, VOICE_INDEX,
    ENERGY_THRESHOLD, PAUSE_THRESHOLD,
    PASSIVE_PHRASE_LIMIT, ACTIVE_PHRASE_LIMIT, ACTIVE_TIMEOUT,
)

logger = logging.getLogger(__name__)


class SpeechEngine:
    def __init__(self):
        self.tts = pyttsx3.init("sapi5")
        voices = self.tts.getProperty("voices")
        if len(voices) > VOICE_INDEX:
            self.tts.setProperty("voice", voices[VOICE_INDEX].id)
        self.tts.setProperty("rate", SPEECH_RATE)
        self.tts.setProperty("volume", SPEECH_VOLUME)

        self.rec = sr.Recognizer()
        self.rec.energy_threshold = ENERGY_THRESHOLD
        self.rec.pause_threshold = PAUSE_THRESHOLD
        self.rec.dynamic_energy_threshold = True
        self.stopped = False

    def stop(self):
        self.stopped = True

    def speak(self, text: str):
        if self.stopped: return
        logger.info(f"Say: {text}")
        print(f"  🤖 Baby: {text}")
        try:
            self.tts.say(text)
            self.tts.runAndWait()
        except:
            self._reinit()
            try: self.tts.say(text); self.tts.runAndWait()
            except: pass

    def listen_passive(self) -> str:
        """Always-on listening. 3s timeout for clean stop checks."""
        if self.stopped: return ""
        with sr.Microphone() as src:
            self.rec.adjust_for_ambient_noise(src, duration=0.3)
            try:
                audio = self.rec.listen(src, timeout=3, phrase_time_limit=PASSIVE_PHRASE_LIMIT)
                if self.stopped: return ""
                text = self.rec.recognize_google(audio).lower()
                print(f"  🗣️  You: {text}")
                return text
            except: return ""

    def listen_active(self) -> str:
        """After wake word - longer timeout for full command."""
        if self.stopped: return ""
        with sr.Microphone() as src:
            self.rec.adjust_for_ambient_noise(src, duration=0.3)
            try:
                audio = self.rec.listen(src, timeout=ACTIVE_TIMEOUT, phrase_time_limit=ACTIVE_PHRASE_LIMIT)
                if self.stopped: return ""
                text = self.rec.recognize_google(audio).lower()
                print(f"  🗣️  You: {text}")
                return text
            except: return ""

    def _reinit(self):
        try:
            self.tts = pyttsx3.init("sapi5")
            voices = self.tts.getProperty("voices")
            if len(voices) > VOICE_INDEX:
                self.tts.setProperty("voice", voices[VOICE_INDEX].id)
            self.tts.setProperty("rate", SPEECH_RATE)
            self.tts.setProperty("volume", SPEECH_VOLUME)
        except: pass
