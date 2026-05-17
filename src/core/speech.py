"""Speech Engine - TTS + Recognition. Two modes: passive & active."""
import logging
import queue
import threading
import time

import pyttsx3
import speech_recognition as sr

from src.config.settings import (
    ACTIVE_PHRASE_LIMIT,
    ACTIVE_TIMEOUT,
    ENERGY_THRESHOLD,
    MIC_FAILURE_LIMIT,
    MIC_FAILURE_PAUSE,
    MIC_RETRY_DELAY,
    PASSIVE_PHRASE_LIMIT,
    PAUSE_THRESHOLD,
    SPEECH_RATE,
    SPEECH_VOLUME,
    TTS_TIMEOUT,
    VOICE_INDEX,
)

logger = logging.getLogger(__name__)


class SpeechEngine:
    def __init__(self):
        self.rec = sr.Recognizer()
        self.rec.energy_threshold = ENERGY_THRESHOLD
        self.rec.pause_threshold = PAUSE_THRESHOLD
        self.rec.dynamic_energy_threshold = True

        self.stopped = False
        self._audio_lock = threading.RLock()
        self._mic_failures = 0
        self._tts_jobs = queue.Queue()
        self._tts_ready = threading.Event()
        self._tts_thread = threading.Thread(target=self._tts_loop, name="BabyTTS", daemon=True)
        self._tts_thread.start()
        self._tts_ready.wait(timeout=5)

    def stop(self):
        self.stopped = True
        self._tts_jobs.put(None)

    def speak(self, text: str, wait: bool = True):
        if self.stopped or not text:
            return
        logger.info("Say: %s", text)
        print(f"  Baby: {text}")

        done = threading.Event()
        with self._audio_lock:
            self._tts_jobs.put((text, done))
            if wait:
                done.wait(timeout=TTS_TIMEOUT)

    def listen_passive(self) -> str:
        """Always-on listening. Short timeout keeps stop checks responsive."""
        if self.stopped:
            return ""
        return self._listen(timeout=3, phrase_time_limit=PASSIVE_PHRASE_LIMIT, mode="passive")

    def listen_active(self) -> str:
        """After wake word - longer timeout for full command."""
        if self.stopped:
            return ""
        return self._listen(timeout=ACTIVE_TIMEOUT, phrase_time_limit=ACTIVE_PHRASE_LIMIT, mode="active")

    def _listen(self, timeout, phrase_time_limit, mode):
        with self._audio_lock:
            try:
                with sr.Microphone() as src:
                    self.rec.adjust_for_ambient_noise(src, duration=0.25)
                    audio = self.rec.listen(src, timeout=timeout, phrase_time_limit=phrase_time_limit)
                self._mic_failures = 0
                if self.stopped:
                    return ""
                text = self.rec.recognize_google(audio).lower().strip()
                print(f"  You: {text}")
                logger.info("Heard %s: %s", mode, text)
                return text
            except sr.WaitTimeoutError:
                self._mic_failures = 0
                return ""
            except sr.UnknownValueError:
                self._mic_failures = 0
                logger.info("%s audio heard but Google could not understand it.", mode.capitalize())
                return ""
            except sr.RequestError as e:
                logger.warning("Speech recognition service error: %s", e)
                time.sleep(MIC_RETRY_DELAY)
                return ""
            except Exception:
                self._mic_failures += 1
                logger.exception("%s listening failed. Failure count: %s", mode.capitalize(), self._mic_failures)
                if self._mic_failures >= MIC_FAILURE_LIMIT:
                    logger.error("Microphone failed repeatedly; pausing before retry.")
                    time.sleep(MIC_FAILURE_PAUSE)
                    self._mic_failures = 0
                else:
                    time.sleep(MIC_RETRY_DELAY)
                return ""

    def _tts_loop(self):
        engine = None
        try:
            engine = self._make_tts()
        except Exception:
            logger.exception("TTS initialization failed.")
        finally:
            self._tts_ready.set()

        while True:
            job = self._tts_jobs.get()
            if job is None:
                break

            text, done = job
            try:
                if engine is None:
                    engine = self._make_tts()
                engine.say(text)
                engine.runAndWait()
            except Exception:
                logger.exception("TTS failed; reinitializing.")
                try:
                    engine = self._make_tts()
                    engine.say(text)
                    engine.runAndWait()
                except Exception:
                    logger.exception("TTS failed after reinitializing.")
            finally:
                done.set()

    def _make_tts(self):
        engine = pyttsx3.init("sapi5")
        voices = engine.getProperty("voices")
        if len(voices) > VOICE_INDEX:
            engine.setProperty("voice", voices[VOICE_INDEX].id)
        engine.setProperty("rate", SPEECH_RATE)
        engine.setProperty("volume", SPEECH_VOLUME)
        return engine
