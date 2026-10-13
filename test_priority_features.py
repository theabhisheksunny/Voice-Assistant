import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import speech_recognition as sr

from src.config import settings
from src.execution.router.gatekeeper import RiskGatekeeper
from src.execution.router.router import CommandRouter
from src.execution.surfaces.typed_command import run_typed_command
from src.execution.capabilities.system import SystemHandler
from src.cognition.memory.preferences import UserMemory
from src.system.permissions.authorization import AuthorizationManager
from src.telemetry.audit.audit import AuditLogger
from src.telemetry.tracing import logger as tracing_logger
from src.ui.tray.tray import TrayApp
from src.voice.audio.speech import SpeechEngine


class SettingsOverrideTests(unittest.TestCase):
    def test_load_user_settings_ignores_missing_file(self):
        self.assertEqual(settings.load_user_settings(r"C:\definitely\missing\assistant_settings.json"), {})

    def test_apply_user_settings_accepts_valid_overrides(self):
        old_wake_words = list(settings.WAKE_WORDS)
        old_threshold = settings.ENERGY_THRESHOLD
        try:
            applied = settings.apply_user_settings({
                "WAKE_WORDS": ["hello baby", "computer"],
                "ENERGY_THRESHOLD": 1800,
                "UNKNOWN_SETTING": True,
            })

            self.assertEqual(settings.WAKE_WORDS, ["hello baby", "computer"])
            self.assertEqual(settings.ENERGY_THRESHOLD, 1800)
            self.assertNotIn("UNKNOWN_SETTING", applied)
        finally:
            settings.WAKE_WORDS = old_wake_words
            settings.ENERGY_THRESHOLD = old_threshold

    def test_load_user_settings_reads_json_dict(self):
        with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8") as f:
            json.dump({"REQUIRE_ADMIN": True}, f)
            path = f.name
        try:
            self.assertEqual(settings.load_user_settings(path), {"REQUIRE_ADMIN": True})
        finally:
            os.remove(path)


class SpeechFallbackTests(unittest.TestCase):
    def test_recognizer_falls_back_to_offline_provider_on_request_error(self):
        engine = object.__new__(SpeechEngine)
        engine.rec = mock.Mock()
        engine.rec.recognize_google.side_effect = sr.RequestError("network down")
        engine.rec.recognize_sphinx.return_value = "offline command"
        engine._last_stt_provider = None
        engine._last_stt_error = None

        with (
            mock.patch("src.voice.audio.speech.STT_PROVIDER", "google"),
            mock.patch("src.voice.audio.speech.STT_FALLBACKS", ["sphinx"]),
        ):
            self.assertEqual(engine._recognize_audio(mock.Mock()), "offline command")

        self.assertEqual(engine._last_stt_provider, "sphinx")
        self.assertIsNone(engine._last_stt_error)

    def test_recognizer_keeps_unknown_audio_as_unknown(self):
        engine = object.__new__(SpeechEngine)
        engine.rec = mock.Mock()
        engine.rec.recognize_google.side_effect = sr.UnknownValueError()
        engine._last_stt_provider = None
        engine._last_stt_error = None

        with self.assertRaises(sr.UnknownValueError):
            engine._recognize_audio(mock.Mock())

        engine.rec.recognize_sphinx.assert_not_called()

    def test_passive_unrecognized_audio_logging_is_throttled(self):
        engine = object.__new__(SpeechEngine)
        engine._last_unrecognized_log = 0.0

        with (
            mock.patch("src.voice.audio.speech.time.time", side_effect=[100.0, 110.0, 131.0]),
            mock.patch("src.voice.audio.speech.logger.info") as info,
        ):
            engine._log_unrecognized_audio("passive")
            engine._log_unrecognized_audio("passive")
            engine._log_unrecognized_audio("passive")

        self.assertEqual(info.call_count, 2)


class AuditAndGatekeeperTests(unittest.TestCase):
    def test_audit_redacts_sensitive_command_parameters(self):
        logger = AuditLogger()
        with tempfile.NamedTemporaryFile(delete=False) as f:
            logger.audit_log_path = f.name
        try:
            logger.log_usage("take_note", {"cmd": "take note my private text"}, True)
            with open(logger.audit_log_path, "r", encoding="utf-8") as f:
                entry = json.loads(f.readline())
            self.assertEqual(entry["parameters"], {"cmd": "[redacted]"})
        finally:
            os.remove(logger.audit_log_path)

    def test_audit_can_be_disabled(self):
        logger = AuditLogger()
        with tempfile.NamedTemporaryFile(delete=False) as f:
            logger.audit_log_path = f.name
        try:
            with mock.patch.object(settings, "AUDIT_ENABLED", False):
                logger.log_usage("tell_time", {}, True)
            with open(logger.audit_log_path, "r", encoding="utf-8") as f:
                self.assertEqual(f.read(), "")
        finally:
            os.remove(logger.audit_log_path)

    def test_audit_logs_can_be_cleared(self):
        logger = AuditLogger()
        with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8") as f:
            f.write('{"type": "usage"}\n')
            logger.audit_log_path = f.name
        try:
            self.assertTrue(logger.clear_logs())
            with open(logger.audit_log_path, "r", encoding="utf-8") as f:
                self.assertEqual(f.read(), "")
        finally:
            os.remove(logger.audit_log_path)

    def test_audit_uses_fallback_path_when_primary_is_unavailable(self):
        logger = AuditLogger()
        with tempfile.TemporaryDirectory() as temp_dir:
            logger.audit_log_path = os.path.join(temp_dir, "blocked", "audit.jsonl")
            logger.fallback_audit_log_path = os.path.join(temp_dir, "fallback", "audit.jsonl")

            original_open = open

            def fake_open(path, *args, **kwargs):
                if path == logger.audit_log_path:
                    raise PermissionError("denied")
                return original_open(path, *args, **kwargs)

            with mock.patch("builtins.open", side_effect=fake_open):
                logger.log_usage("tell_time", {}, True)

            with original_open(logger.fallback_audit_log_path, "r", encoding="utf-8") as f:
                entry = json.loads(f.readline())
            self.assertEqual(entry["capability"], "tell_time")

    def test_gatekeeper_threshold_can_allow_medium_risk_without_prompt(self):
        speech = mock.Mock()
        gatekeeper = RiskGatekeeper(speech=speech)
        gatekeeper.hitl_threshold = "High"

        self.assertTrue(gatekeeper.evaluate_and_prompt("clear_notes", {}, {"risk_tier": "Medium"}))
        speech.speak.assert_not_called()

    def test_router_dry_run_skips_side_effecting_capability(self):
        class Speech:
            def __init__(self):
                self.spoken = []

            def speak(self, text, wait=True):
                self.spoken.append(text)

            def listen_active(self):
                return "yes"

            def set_intelligence_active(self, active):
                pass

        speech = Speech()
        router = CommandRouter(speech, dry_run=True)
        called = []

        def side_effect(cmd=""):
            called.append(cmd)
            return True

        router.registry.register("open_app", side_effect, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

        self.assertTrue(router.process("open notepad"))

        self.assertEqual(called, [])
        self.assertIn("Dry run: would execute open app.", speech.spoken)

    def test_router_dry_run_executes_read_only_capability(self):
        class Speech:
            def __init__(self):
                self.spoken = []

            def speak(self, text, wait=True):
                self.spoken.append(text)

            def set_intelligence_active(self, active):
                pass

        speech = Speech()
        router = CommandRouter(speech, dry_run=True)
        called = []

        def read_only():
            called.append("time")
            return True

        router.registry.register("tell_time", read_only, {"risk_tier": "Low", "dry_run_execute": True})

        self.assertTrue(router.process("what time is it"))

        self.assertEqual(called, ["time"])

    def test_typed_command_surface_returns_spoken_result(self):
        result = run_typed_command("open definitelynotarealapp-liveaudit", dry_run=True)

        self.assertTrue(result["success"])
        self.assertTrue(result["dry_run"])
        self.assertTrue(any("Dry run" in line for line in result["spoken"]))


class ConsentAndDiagnosticsTests(unittest.TestCase):
    def test_consent_store_supports_structured_and_legacy_records(self):
        auth = object.__new__(AuthorizationManager)
        auth.consents = {
            "legacy:default": True,
            "new:external": {"granted": True, "capability": "new", "scope": "external"},
        }

        self.assertTrue(auth.check_permission("legacy", "default"))
        self.assertTrue(auth.check_permission("new", "external"))
        self.assertTrue(auth.list_consents()["legacy:default"]["granted"])

    def test_tray_diagnostics_reads_assistant_components(self):
        class Speech:
            def get_diagnostics(self):
                return {"microphone_ready": True}

        class Media:
            def get_session_state(self):
                return {"active_source": None}

        class Assistant:
            sleeping = True
            running = True
            speech = Speech()
            media = Media()

        tray = TrayApp(Assistant())

        self.assertEqual(tray._speech_diagnostics(), {"microphone_ready": True})
        self.assertEqual(tray._media_diagnostics(), {"active_source": None})

    def test_logging_setup_falls_back_when_file_handler_is_unavailable(self):
        with (
            mock.patch("src.telemetry.tracing.logger.RotatingFileHandler", side_effect=PermissionError("denied")),
            mock.patch("src.telemetry.tracing.logger.logging.basicConfig") as basic_config,
        ):
            tracing_logger.setup_logging()

        handlers = basic_config.call_args.kwargs["handlers"]
        self.assertEqual(len(handlers), 1)


class UserMemoryTests(unittest.TestCase):
    def test_user_memory_persists_preferences(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "preferences.json")
            memory = UserMemory(path)
            self.assertTrue(memory.set("weather_city", "mumbai"))

            reloaded = UserMemory(path)
            self.assertEqual(reloaded.get("weather_city"), "mumbai")

    def test_weather_uses_remembered_city_when_command_has_no_city(self):
        class Speech:
            def __init__(self):
                self.spoken = []

            def speak(self, text, wait=True):
                self.spoken.append(text)

        speech = Speech()
        handler = SystemHandler(speech)
        handler.memory = mock.Mock()
        handler.memory.get.return_value = "mumbai"

        response = mock.Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "current_condition": [{
                "weatherDesc": [{"value": "Sunny"}],
                "temp_C": "30",
                "FeelsLikeC": "32",
                "humidity": "60",
                "windspeedKmph": "10",
            }],
            "nearest_area": [{
                "areaName": [{"value": "Mumbai"}],
                "region": [{"value": "Maharashtra"}],
                "country": [{"value": "India"}],
            }],
        }

        with mock.patch("src.execution.capabilities.system.requests.get", return_value=response) as get:
            handler.weather("weather")

        self.assertIn("wttr.in/mumbai", get.call_args.args[0])
        self.assertTrue(any("Weather in Mumbai" in text for text in speech.spoken))

    def test_set_default_weather_city_saves_preference(self):
        speech = SimpleNamespace(spoken=[])
        speech.speak = lambda text, wait=True: speech.spoken.append(text)
        handler = SystemHandler(speech)
        handler.memory = mock.Mock()
        handler.memory.set.return_value = True

        self.assertTrue(handler.set_default_weather_city("set default weather city to delhi"))

        handler.memory.set.assert_called_once_with("weather_city", "delhi")
        self.assertEqual(speech.spoken, ["I'll use Delhi for weather."])


if __name__ == "__main__":
    unittest.main()
