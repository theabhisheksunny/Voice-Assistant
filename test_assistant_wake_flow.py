import unittest

from src.config.settings import GREETING
from src.voice.audio.assistant import Assistant


class DummyOverlay:
    def __init__(self):
        self.states = []

    def set_state(self, state):
        self.states.append(state)


class DummySpeech:
    def __init__(self, passive=None, active=None):
        self.overlay = DummyOverlay()
        self.passive = list(passive or [])
        self.active = list(active or [])
        self.spoken = []
        self.user_interaction_active = []

    def speak(self, text, wait=True):
        self.spoken.append(text)

    def listen_passive(self):
        if self.passive:
            return self.passive.pop(0)
        return ""

    def listen_active(self):
        if self.active:
            return self.active.pop(0)
        return ""

    def set_user_interaction_active(self, active):
        self.user_interaction_active.append(active)

    def stop(self):
        pass


class DummyGestures:
    def __init__(self):
        self.started = False
        self.reset_count = 0

    def start(self):
        self.started = True

    def reset_idle(self):
        self.reset_count += 1

    def stop(self):
        pass


class DummyMedia:
    def pause_for_assistant(self):
        return False

    def resume_after_assistant(self):
        return False


class AssistantWakeFlowTests(unittest.TestCase):
    def _assistant(self, speech):
        assistant = object.__new__(Assistant)
        assistant.speech = speech
        assistant.router = None
        assistant.gestures = DummyGestures()
        assistant.running = True
        assistant.tray = None
        assistant._last_heartbeat = 0
        assistant.sleeping = True
        assistant.media = DummyMedia()
        assistant._media_paused_for_current_interaction = False
        return assistant

    def test_wake_up_is_silent_by_default(self):
        speech = DummySpeech()
        assistant = self._assistant(speech)

        assistant.wake_up()

        self.assertFalse(assistant.sleeping)
        self.assertEqual(speech.spoken, [])
        self.assertIn("wakeword_detected", speech.overlay.states)

    def test_wake_word_only_turn_immediately_listens_without_prompt(self):
        speech = DummySpeech(passive=["hey baby"], active=["what time is it"])
        assistant = self._assistant(speech)
        routed = []

        class Router:
            def process(self, cmd):
                routed.append(cmd)
                assistant.running = False
                return True

        assistant.router = Router()
        assistant.run()

        self.assertEqual(routed, ["what time is it"])
        self.assertEqual(speech.spoken, [GREETING])
        self.assertNotIn("I am awake. How can I help you?", speech.spoken)

    def test_sleeping_ignored_transcripts_are_throttled(self):
        speech = DummySpeech()
        assistant = self._assistant(speech)
        assistant._last_sleep_ignore_log = 0

        with (
            unittest.mock.patch("src.voice.audio.assistant.time.time", side_effect=[100.0, 110.0, 131.0]),
            unittest.mock.patch("src.voice.audio.assistant.logger.info") as info,
        ):
            assistant._log_ignored_while_sleeping("noise one")
            assistant._log_ignored_while_sleeping("noise two")
            assistant._log_ignored_while_sleeping("noise three")

        self.assertEqual(info.call_count, 2)


if __name__ == "__main__":
    unittest.main()
