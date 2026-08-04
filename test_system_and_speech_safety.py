import unittest
import sys
from types import SimpleNamespace
from unittest import mock

from src.execution.capabilities.system import SystemHandler
from src.voice.audio.gestures import GestureMonitor
from src.voice.audio.speech import SpeechEngine


class DummySpeech:
    def __init__(self):
        self.spoken = []

    def speak(self, text, wait=True):
        self.spoken.append(text)


class DummyOverlay:
    def __init__(self):
        self.states = []
        self.user_interaction_active = False

    def set_state(self, state):
        self.states.append(state)


class SystemSafetyTests(unittest.TestCase):
    def test_taskkill_failure_reports_failure(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)
        result = SimpleNamespace(returncode=1, stderr="Access is denied.", stdout="")

        with (
            mock.patch("src.execution.capabilities.system.psutil.process_iter", return_value=[]),
            mock.patch("src.execution.capabilities.system.subprocess.run", return_value=result),
        ):
            self.assertFalse(handler.kill("kill notepad"))

        self.assertEqual(speech.spoken[-1], "Couldn't close notepad.")

    def test_kill_pid_targets_specific_process(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)
        killed = []

        class FakeProcess:
            def __init__(self, pid):
                self.pid = pid

            def name(self):
                return "notepad.exe"

            def kill(self):
                killed.append(self.pid)

            def wait(self, timeout=None):
                return 0

        with (
            mock.patch("src.execution.capabilities.system.psutil.Process", side_effect=FakeProcess),
            mock.patch("src.execution.capabilities.system.psutil.pid_exists", return_value=False),
        ):
            self.assertTrue(handler.kill("kill pid 2222"))

        self.assertEqual(killed, [2222])
        self.assertEqual(speech.spoken[-1], "Closed notepad.exe with process ID 2222.")

    def test_wifi_failure_reports_failure(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)
        result = SimpleNamespace(returncode=1, stderr="Interface unavailable.", stdout="")

        with (
            mock.patch.object(handler, "_wifi_interface", return_value="Wi-Fi"),
            mock.patch("src.execution.capabilities.system.subprocess.run", return_value=result),
        ):
            self.assertFalse(handler.wifi_on())

        self.assertEqual(speech.spoken[-1], "I couldn't turn WiFi on.")

    def test_shutdown_failure_reports_failure(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)
        result = SimpleNamespace(returncode=1, stderr="Shutdown failed.", stdout="")

        with mock.patch("src.execution.capabilities.system.subprocess.run", return_value=result):
            self.assertFalse(handler.shutdown())

        self.assertEqual(speech.spoken[-1], "I couldn't schedule shutdown.")

    def test_set_brightness_reads_back_requested_level(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)
        brightness_state = {"level": 25}

        class FakeWmiClient:
            def WmiMonitorBrightness(self):
                return [SimpleNamespace(CurrentBrightness=brightness_state["level"])]

            def WmiMonitorBrightnessMethods(self):
                return [SimpleNamespace(WmiSetBrightness=lambda level, timeout: brightness_state.update(level=level))]

        fake_wmi = SimpleNamespace(WMI=lambda namespace=None: FakeWmiClient())
        fake_pythoncom = SimpleNamespace(CoInitialize=lambda: None)

        with mock.patch.dict(sys.modules, {"wmi": fake_wmi, "pythoncom": fake_pythoncom}):
            self.assertTrue(handler.set_brightness_level("set brightness to 50 percent"))
            self.assertEqual(handler.get_brightness(), 50)

        self.assertEqual(speech.spoken[-1], "Brightness set to 50 percent.")

    def test_brightness_failure_reports_clear_message(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)

        with mock.patch.dict(sys.modules, {"pythoncom": SimpleNamespace(CoInitialize=lambda: None)}):
            with mock.patch.dict(sys.modules, {"wmi": None}):
                self.assertFalse(handler.set_brightness_level("set brightness to 50 percent"))

        self.assertEqual(speech.spoken[-1], "I can't adjust brightness on this device.")

    def test_set_volume_reads_back_requested_level(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)
        volume_state = {"level": 0.25}

        class FakeVolume:
            def GetMasterVolumeLevelScalar(self):
                return volume_state["level"]

            def SetMasterVolumeLevelScalar(self, level, event_context):
                volume_state["level"] = level

        handler._vol = lambda: FakeVolume()

        with mock.patch.dict(sys.modules, {"pythoncom": SimpleNamespace(CoInitialize=lambda: None)}):
            self.assertTrue(handler.set_volume_level("set volume to 55 percent"))
            self.assertEqual(handler.get_volume(), 55)

        self.assertEqual(speech.spoken[-1], "Volume set to 55 percent.")

    def test_volume_up_and_down_honor_spoken_amounts(self):
        speech = DummySpeech()
        handler = SystemHandler(speech)
        volume_state = {"level": 0.50}

        class FakeVolume:
            def GetMasterVolumeLevelScalar(self):
                return volume_state["level"]

            def SetMasterVolumeLevelScalar(self, level, event_context):
                volume_state["level"] = level

        handler._vol = lambda: FakeVolume()

        with mock.patch.dict(sys.modules, {"pythoncom": SimpleNamespace(CoInitialize=lambda: None)}):
            self.assertTrue(handler.vol_up("increase volume by 20 percent"))
            self.assertEqual(volume_state["level"], 0.70)
            self.assertTrue(handler.vol_down("decrease volume by 15 percent"))
            self.assertEqual(round(volume_state["level"], 2), 0.55)


class SpeechReadinessTests(unittest.TestCase):
    def test_listen_does_not_call_recognizer_when_microphone_is_unavailable(self):
        engine = object.__new__(SpeechEngine)
        engine.rec = mock.Mock()
        engine.mic = None
        engine._mic_ready = False
        engine._mic_failures = 0
        engine._audio_lock = mock.MagicMock()
        engine._audio_lock.__enter__.return_value = None
        engine._audio_lock.__exit__.return_value = None
        engine.overlay = DummyOverlay()

        with mock.patch("src.voice.audio.speech.time.sleep"), mock.patch(
            "src.voice.audio.speech.sr.Microphone"
        ) as mic_factory:
            self.assertEqual(engine._listen(timeout=1, phrase_time_limit=1, mode="passive"), "")

        mic_factory.assert_not_called()
        engine.rec.listen.assert_not_called()
        self.assertIn("error", engine.overlay.states)


class GestureLoggingTests(unittest.TestCase):
    def test_monitor_warnings_are_throttled(self):
        monitor = GestureMonitor(DummySpeech())
        with (
            mock.patch("src.voice.audio.gestures.time.time", side_effect=[100.0, 101.0, 401.0]),
            mock.patch("src.voice.audio.gestures.logger.warning") as warning,
        ):
            monitor._log_monitor_warning("battery", "Battery monitor poll failed.")
            monitor._log_monitor_warning("battery", "Battery monitor poll failed.")
            monitor._log_monitor_warning("battery", "Battery monitor poll failed.")

        self.assertEqual(warning.call_count, 2)
        self.assertEqual(warning.call_args_list[0].args[1], "battery")


if __name__ == "__main__":
    unittest.main()
