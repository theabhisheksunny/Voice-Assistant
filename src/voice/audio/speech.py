"""Speech Engine - TTS + Recognition. Two modes: passive & active."""
import logging
import queue
import threading
import time
import asyncio
import os
import ctypes

import pyttsx3
import speech_recognition as sr
import edge_tts
import uuid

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
    EDGE_VOICE,
    STT_FALLBACKS,
    STT_PROVIDER,
)

logger = logging.getLogger(__name__)


class SpeechEngine:
    def __init__(self):
        self.rec = sr.Recognizer()
        self.rec.energy_threshold = ENERGY_THRESHOLD
        self.rec.pause_threshold = PAUSE_THRESHOLD
        self.rec.dynamic_energy_threshold = False

        self.stopped = False
        self._audio_lock = threading.RLock()
        self._mic_failures = 0
        self._last_stt_provider = None
        self._last_stt_error = None
        self._last_unrecognized_log = 0.0
        self._tts_jobs = queue.Queue()
        self._tts_ready = threading.Event()
        self._active_playbacks = 0
        self._playbacks_lock = threading.Lock()
        self._tts_thread = threading.Thread(target=self._tts_loop, name="BabyTTS", daemon=True)
        self._tts_thread.start()
        self._tts_ready.wait(timeout=5)
        self._mic_ready = False

        # Calibrate microphone once for ambient noise on startup using persistent context
        self.mic = None
        try:
            self.mic = sr.Microphone()
            self.mic.__enter__()
            self._mic_ready = True
            logger.info("Calibrating microphone for ambient noise...")
            self.rec.adjust_for_ambient_noise(self.mic, duration=1.0)
            logger.info("Microphone calibrated. Energy threshold set to: %s", self.rec.energy_threshold)
        except Exception:
            logger.exception("Could not initialize microphone or calibrate on startup. Will use default threshold.")

        # Initialize the transparent click-through Siri-like visual overlay
        from src.ui.overlay.overlay import VisualOverlay
        self.overlay = VisualOverlay()

    def stop(self):
        self.stopped = True
        self._tts_jobs.put(None)
        if hasattr(self, "mic") and self.mic:
            try:
                self.mic.__exit__(None, None, None)
            except Exception:
                pass
            self._mic_ready = False
        if hasattr(self, "overlay") and self.overlay:
            self.overlay.stop()

    def set_intelligence_active(self, active: bool):
        if hasattr(self, "overlay") and self.overlay:
            self.overlay.set_intelligence_active(active)

    def set_user_interaction_active(self, active: bool):
        if hasattr(self, "overlay") and self.overlay:
            self.overlay.set_user_interaction_active(active)

    def speak(self, text: str, wait: bool = True):
        if self.stopped or not text:
            return
        logger.info("Say: %s", text)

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
        self.overlay.set_state("listening")
        try:
            return self._listen(timeout=ACTIVE_TIMEOUT, phrase_time_limit=ACTIVE_PHRASE_LIMIT, mode="active")
        finally:
            self.overlay.set_state("idle")

    def _listen(self, timeout, phrase_time_limit, mode):
        with self._audio_lock:
            if not self._ensure_microphone_ready(mode):
                return ""
            try:
                # Use the already opened persistent microphone stream
                audio = self.rec.listen(self.mic, timeout=timeout, phrase_time_limit=phrase_time_limit)
                self._mic_failures = 0
                if self.stopped:
                    return ""
                if self.overlay.user_interaction_active:
                    self.overlay.set_state("thinking")
                text = self._recognize_audio(audio).lower().strip()
                logger.info("Heard %s: %s", mode, text)
                return text
            except sr.WaitTimeoutError:
                self._mic_failures = 0
                return ""
            except sr.UnknownValueError:
                self._mic_failures = 0
                self._log_unrecognized_audio(mode)
                return ""
            except sr.RequestError as e:
                logger.warning("Speech recognition service error: %s", e)
                time.sleep(MIC_RETRY_DELAY)
                return ""
            except Exception:
                self._mic_failures += 1
                logger.exception("%s listening failed. Failure count: %s", mode.capitalize(), self._mic_failures)
                
                # Attempt to self-heal the PyAudio stream
                try:
                    self.mic.__exit__(None, None, None)
                except Exception:
                    pass
                self._mic_ready = False
                try:
                    self.mic = sr.Microphone()
                    self.mic.__enter__()
                    self._mic_ready = True
                    logger.info("Self-healed microphone stream successfully.")
                except Exception:
                    self._mic_ready = False
                    logger.exception("Failed to re-initialize microphone stream during self-healing.")
                    
                if self._mic_failures >= MIC_FAILURE_LIMIT:
                    logger.error("Microphone failed repeatedly; pausing before retry.")
                    time.sleep(MIC_FAILURE_PAUSE)
                    self._mic_failures = 0
                else:
                    time.sleep(MIC_RETRY_DELAY)
                return ""

    def _log_unrecognized_audio(self, mode: str):
        now = time.time()
        if mode != "passive" or now - self._last_unrecognized_log >= 30:
            logger.info("%s audio heard but configured STT providers could not understand it.", mode.capitalize())
            self._last_unrecognized_log = now

    def get_diagnostics(self) -> dict:
        """Return lightweight runtime state for tray diagnostics and tests."""
        return {
            "microphone_ready": self._mic_ready,
            "microphone_failures": self._mic_failures,
            "stt_provider": self._last_stt_provider,
            "stt_error": self._last_stt_error,
            "tts_queue_size": self._tts_jobs.qsize(),
            "active_playbacks": self._active_playbacks,
        }

    def _recognize_audio(self, audio) -> str:
        providers = [STT_PROVIDER, *STT_FALLBACKS]
        seen = set()
        errors = []
        for provider in providers:
            provider = (provider or "").lower().strip()
            if not provider or provider in seen:
                continue
            seen.add(provider)
            try:
                text = self._recognize_with_provider(audio, provider)
                self._last_stt_provider = provider
                self._last_stt_error = None
                return text
            except sr.UnknownValueError:
                raise
            except sr.RequestError as e:
                errors.append(f"{provider}: {e}")
                logger.warning("Speech recognition provider '%s' failed: %s", provider, e)
            except Exception as e:
                errors.append(f"{provider}: {e}")
                logger.warning("Speech recognition provider '%s' unavailable: %s", provider, e)

        self._last_stt_error = "; ".join(errors) if errors else "No STT provider configured."
        if errors:
            raise sr.RequestError(self._last_stt_error)
        raise sr.UnknownValueError()

    def _recognize_with_provider(self, audio, provider: str) -> str:
        if provider == "google":
            return self.rec.recognize_google(audio)
        if provider in {"sphinx", "pocketsphinx"}:
            return self.rec.recognize_sphinx(audio)
        raise ValueError(f"Unsupported STT provider: {provider}")

    def _ensure_microphone_ready(self, mode: str) -> bool:
        if self._mic_ready:
            return True

        self._mic_failures += 1
        logger.warning(
            "%s listening skipped because microphone is unavailable. Failure count: %s",
            mode.capitalize(),
            self._mic_failures,
        )
        if hasattr(self, "overlay") and self.overlay:
            self.overlay.set_state("error")
        if self._mic_failures >= MIC_FAILURE_LIMIT:
            logger.error("Microphone unavailable after repeated listen attempts; pausing before retry.")
            time.sleep(MIC_FAILURE_PAUSE)
            self._mic_failures = 0
        else:
            time.sleep(MIC_RETRY_DELAY)
        return False

    def _tts_loop(self):
        import pythoncom
        pythoncom.CoInitialize()
        engine = None
        try:
            engine = self._make_tts()
        except Exception:
            logger.exception("Offline SAPI5 TTS initialization failed.")
        finally:
            self._tts_ready.set()

        # Cache directory for temporary audio files
        cache_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "cache")
        os.makedirs(cache_dir, exist_ok=True)

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._async_tts_loop(loop, engine, cache_dir))
        except Exception:
            logger.exception("Error in async TTS loop")
        finally:
            loop.close()

    async def _async_tts_loop(self, loop, engine, cache_dir):
        while True:
            job = await loop.run_in_executor(None, self._tts_jobs.get)
            if job is None:
                break

            text, done = job
            self.overlay.set_state("speaking")

            # Generate a unique path for the temp file
            temp_audio_path = os.path.join(cache_dir, f"speech_{uuid.uuid4().hex}.mp3")

            try:
                # Try high-quality neural Edge TTS (online)
                communicate = edge_tts.Communicate(text, EDGE_VOICE)
                await communicate.save(temp_audio_path)

                if os.path.exists(temp_audio_path):
                    with self._playbacks_lock:
                        self._active_playbacks += 1

                    def on_finish():
                        with self._playbacks_lock:
                            self._active_playbacks -= 1
                            if self._active_playbacks <= 0:
                                self.overlay.set_state("idle")
                        done.set()

                    self._play_mp3(temp_audio_path, on_finish)
                else:
                    raise Exception("MP3 audio file was not created.")

            except Exception as e:
                logger.warning("Neural Edge TTS failed or offline. Falling back to SAPI5. Error: %s", e)
                # Remove temp file if it was partially created
                try:
                    if os.path.exists(temp_audio_path):
                        os.remove(temp_audio_path)
                except Exception:
                    pass

                # Fallback to offline SAPI5 (Microsoft pre-installed offline voices)
                try:
                    if engine is None:
                        engine = self._make_tts()
                    engine.say(text)
                    engine.runAndWait()
                except Exception:
                    logger.exception("Offline SAPI5 TTS fallback failed.")
                finally:
                    self.overlay.set_state("idle")
                    done.set()

    def _play_mp3(self, file_path, on_finish=None):
        def play_thread():
            try:
                file_path_abs = os.path.abspath(file_path)
                alias = f"tts_player_{threading.get_ident()}_{int(time.time() * 1000)}"
                ctypes.windll.winmm.mciSendStringW(f'open "{file_path_abs}" type mpegvideo alias {alias}', None, 0, 0)
                ctypes.windll.winmm.mciSendStringW(f'play {alias} wait', None, 0, 0)
                ctypes.windll.winmm.mciSendStringW(f'close {alias}', None, 0, 0)
            except Exception as e:
                logger.exception("Error during MCI playback: %s", e)
            finally:
                # Delete the temporary file
                try:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                except Exception:
                    pass
                if on_finish:
                    on_finish()

        threading.Thread(target=play_thread, name="MCIPlayThread", daemon=True).start()

    def _make_tts(self):
        engine = pyttsx3.init("sapi5")
        voices = engine.getProperty("voices")
        if len(voices) > VOICE_INDEX:
            engine.setProperty("voice", voices[VOICE_INDEX].id)
        engine.setProperty("rate", SPEECH_RATE)
        engine.setProperty("volume", SPEECH_VOLUME)
        return engine
