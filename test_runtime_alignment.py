import os
import unittest

from src.execution.router.registry import CapabilityRegistry
from src.execution.router.router import (
    register_automation_capabilities,
    register_personality_capabilities,
    register_system_capabilities,
    register_web_capabilities,
)
from src.media.media_session.controller import MediaSessionController
from src.execution.capabilities.automation import AutoHandler
from src.telemetry.audit.audit import AuditLogger


class RuntimeAlignmentTests(unittest.TestCase):
    def test_audit_logger_uses_persist_logs_directory(self):
        logger = AuditLogger()
        normalized = os.path.normpath(logger.audit_log_path)
        self.assertIn(os.path.normpath("logs"), normalized)
        self.assertNotIn(os.path.normpath("src\\logs"), normalized)

    def test_registry_execute_passes_only_expected_params(self):
        registry = CapabilityRegistry()
        captured = {}

        def handler(cmd=""):
            captured["cmd"] = cmd
            return True

        registry.register("demo", handler, {"parameters": {"cmd": "string"}})
        result = registry.execute("demo", {"cmd": "hello"})
        self.assertTrue(result)
        self.assertEqual(captured["cmd"], "hello")

    def test_media_controller_clears_pause_state(self):
        controller = MediaSessionController()
        controller._paused_for_assistant = True
        controller._paused_source = {"process": "spotify"}
        controller.clear_assistant_pause()
        self.assertFalse(controller._paused_for_assistant)
        self.assertIsNone(controller._paused_source)

    def test_media_controller_exposes_session_state(self):
        controller = MediaSessionController()
        controller._paused_for_assistant = True
        controller._paused_source = {"process": "spotify"}
        controller._paused_at = 123.0
        controller.get_active_media_source = lambda: {"process": "spotify", "peak": 0.5}

        state = controller.get_session_state()

        self.assertTrue(state["paused_for_assistant"])
        self.assertEqual(state["paused_source"], {"process": "spotify"})
        self.assertEqual(state["paused_at"], 123.0)
        self.assertEqual(state["active_source"], {"process": "spotify", "peak": 0.5})

    def test_media_pause_resume_updates_observable_state(self):
        controller = MediaSessionController()
        controller.get_active_media_source = lambda: {"process": "spotify", "peak": 0.5}
        sent_keys = []
        controller.send_media_key = lambda key: sent_keys.append(key) or True

        self.assertTrue(controller.pause_for_assistant())
        controller._paused_at -= 1.0
        self.assertTrue(controller.get_session_state()["paused_for_assistant"])
        self.assertTrue(controller.resume_after_assistant())
        self.assertFalse(controller.get_session_state()["paused_for_assistant"])
        self.assertEqual(sent_keys, ["playpause", "playpause"])

    def test_automation_media_pause_is_state_aware(self):
        class Speech:
            def __init__(self):
                self.spoken = []

            def speak(self, text, wait=True):
                self.spoken.append(text)

        speech = Speech()
        handler = AutoHandler(speech)
        controller = MediaSessionController()
        controller.get_active_media_source = lambda: None
        controller.toggle_play_pause = lambda: (_ for _ in ()).throw(AssertionError("should not toggle"))

        with unittest.mock.patch("src.execution.capabilities.automation.get_media_controller", return_value=controller):
            self.assertTrue(handler.media_pause())

        self.assertEqual(speech.spoken, ["Nothing is playing."])

    def test_automation_media_resume_is_state_aware(self):
        class Speech:
            def __init__(self):
                self.spoken = []

            def speak(self, text, wait=True):
                self.spoken.append(text)

        speech = Speech()
        handler = AutoHandler(speech)
        controller = MediaSessionController()
        controller.get_active_media_source = lambda: {"process": "spotify", "peak": 0.5}
        controller.toggle_play_pause = lambda: (_ for _ in ()).throw(AssertionError("should not toggle"))

        with unittest.mock.patch("src.execution.capabilities.automation.get_media_controller", return_value=controller):
            self.assertTrue(handler.media_resume())

        self.assertEqual(speech.spoken, ["Playback is already active."])

    def test_capability_registration_is_split_by_domain(self):
        self.assertTrue(callable(register_system_capabilities))
        self.assertTrue(callable(register_automation_capabilities))
        self.assertTrue(callable(register_personality_capabilities))
        self.assertTrue(callable(register_web_capabilities))


if __name__ == "__main__":
    unittest.main()
