import unittest
import os
import time
from unittest import mock
from PIL import Image, ImageDraw

from src.execution.router.router import CommandRouter
from src.execution.capabilities import apps
from src.execution.capabilities import browser
from src.execution.router.gatekeeper import RiskGatekeeper
from src.execution.router.router import intent_contains, intent_contains_any
from src.media.resolver.spotify_query import classify_spotify_request, clean_spotify_query, spotify_search_uri, spotify_web_url_from_uri


class DummyOverlay:
    user_interaction_active = False

    def set_state(self, state):
        self.state = state

    def set_intelligence_active(self, active):
        self.intelligence_active = active

    def set_user_interaction_active(self, active):
        self.user_interaction_active = active


class DummySpeech:
    def __init__(self, responses=None):
        self.overlay = DummyOverlay()
        self.responses = list(responses or [])
        self.spoken = []
        self.intelligence_active = False
        self.user_interaction_active = False

    def speak(self, text, wait=True):
        self.spoken.append(text)

    def listen_active(self):
        if self.responses:
            return self.responses.pop(0)
        return ""

    def set_intelligence_active(self, active):
        self.intelligence_active = active

    def set_user_interaction_active(self, active):
        self.user_interaction_active = active


class RouterGovernanceTests(unittest.TestCase):
    def _router(self, speech):
        router = CommandRouter(speech)
        router.audit.audit_log_path = os.devnull
        return router

    def test_high_risk_legacy_shutdown_is_gatekept(self):
        speech = DummySpeech(responses=["no"])
        router = self._router(speech)
        called = []

        def fake_shutdown():
            called.append("shutdown")
            return True

        router.registry.register("shutdown", fake_shutdown, {"risk_tier": "High"})
        self.assertFalse(router.process("shutdown computer"))
        self.assertEqual(called, [])
        self.assertTrue(any("approval" in line.lower() for line in speech.spoken))

    def test_compound_plan_stops_after_failed_mandatory_step(self):
        speech = DummySpeech(responses=["no"])
        router = self._router(speech)
        called = []

        def fake_shutdown():
            called.append("shutdown")
            return True

        def fake_time():
            called.append("time")
            return True

        router.registry.register("shutdown", fake_shutdown, {"risk_tier": "High"})
        router.registry.register("tell_time", fake_time, {"risk_tier": "Low"})
        self.assertFalse(router.process("shutdown computer then what time is it"))
        self.assertEqual(called, [])

    def test_low_risk_legacy_command_uses_registry(self):
        speech = DummySpeech()
        router = self._router(speech)
        called = []

        def fake_time():
            called.append("time")
            return True

        router.registry.register("tell_time", fake_time, {"risk_tier": "Low"})
        self.assertTrue(router.process("what time is it"))
        self.assertEqual(called, ["time"])

    def test_intent_matching_is_word_boundary_aware(self):
        false_matches = [
            ("tell me about Python programming language", "ram"),
            ("open apple music website", "app"),
            ("tell me about notebook computers", "note"),
            ("search for a sleepy playlist", "sleep"),
            ("find pasteurized milk", "paste"),
            ("read latest newsletter", "news"),
            ("spotify artist called playground", "play"),
        ]
        for text, phrase in false_matches:
            self.assertFalse(intent_contains(text, phrase), (text, phrase))

        self.assertTrue(intent_contains("show me ram usage", "ram"))
        self.assertTrue(intent_contains("open app settings", "app"))
        self.assertTrue(intent_contains_any("play music", ["play", "music"]))

    def test_knowledge_query_not_misrouted_by_ram_inside_programming(self):
        speech = DummySpeech()
        router = self._router(speech)
        calls = []

        def fake_status():
            calls.append("system_status")
            return True

        def fake_knowledge(cmd=""):
            calls.append(("knowledge", cmd))
            return True

        router.registry.register("system_status", fake_status, {"risk_tier": "Low"})
        router.registry.register("answer_knowledge", fake_knowledge, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

        self.assertTrue(router.process("tell me about Python programming language"))
        self.assertEqual(calls, [("knowledge", "tell me about python programming language")])

    def test_personality_command_is_not_swallowed_by_dynamic_website_fallback(self):
        speech = DummySpeech()
        router = self._router(speech)
        called = []

        def fake_website(cmd=""):
            called.append(("website", cmd))
            return False

        def fake_joke():
            called.append(("joke", ""))
            return True

        router.registry.register("open_website", fake_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        router.registry.register("joke", fake_joke, {"risk_tier": "Low"})
        self.assertTrue(router.process("joke"))
        self.assertIn(("joke", ""), called)

    def test_open_spotify_prefers_installed_app_before_website(self):
        speech = DummySpeech()
        router = self._router(speech)
        called = []

        def fake_app(cmd=""):
            called.append(("app", cmd))
            return True

        def fake_website(cmd=""):
            called.append(("website", cmd))
            return True

        router.registry.register("open_app", fake_app, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        router.registry.register("open_website", fake_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.assertTrue(router.process("open spotify"))
        self.assertEqual(called, [("app", "open spotify")])

    def test_explicit_open_failure_announces_web_fallback(self):
        speech = DummySpeech()
        router = self._router(speech)
        calls = []

        def fake_app(cmd=""):
            calls.append(("app", cmd))
            return False

        def fake_website(cmd=""):
            calls.append(("website", cmd))
            return False

        def fake_fallback(cmd="", reason=""):
            calls.append(("fallback", cmd, reason))
            speech.speak(reason)
            return True

        router.registry.register("open_app", fake_app, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        router.registry.register("open_website", fake_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        router.registry.register(
            "fallback",
            fake_fallback,
            {"risk_tier": "Low", "parameters": {"cmd": "string", "reason": {"required": False}}},
        )

        self.assertTrue(router.process("open definitelynotarealapp-liveaudit"))
        self.assertEqual(calls[-1], (
            "fallback",
            "open definitelynotarealapp-liveaudit",
            "I couldn't find that app or website. Searching the web instead.",
        ))
        self.assertIn("couldn't find", speech.spoken[-1])

    def test_search_spotify_routes_to_media_capability(self):
        speech = DummySpeech()
        router = self._router(speech)
        called = []

        def fake_media(cmd=""):
            called.append(("media", cmd))
            return True

        def fake_search(cmd=""):
            called.append(("search", cmd))
            return True

        router.registry.register("play_media", fake_media, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        router.registry.register("web_search", fake_search, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.assertTrue(router.process("search spotify for arijit singh"))
        self.assertEqual(called, [("media", "search spotify for arijit singh")])

    def test_close_spotify_routes_to_close_app_not_browser(self):
        speech = DummySpeech()
        router = self._router(speech)
        called = []

        def fake_close_app(cmd=""):
            called.append(("close_app", cmd))
            return True

        def fake_website(cmd=""):
            called.append(("website", cmd))
            return True

        def fake_app(cmd=""):
            called.append(("app", cmd))
            return True

        router.registry.register("close_app", fake_close_app, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        router.registry.register("open_website", fake_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        router.registry.register("open_app", fake_app, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

        self.assertTrue(router.process("close spotify"))
        self.assertEqual(called, [("close_app", "close spotify")])

    def test_stop_it_and_stop_spotify_route_to_media_pause(self):
        for command in ["stop it", "stop spotify", "pause spotify", "stop playback"]:
            speech = DummySpeech()
            router = self._router(speech)
            called = []

            def fake_pause():
                called.append("media_pause")
                return True

            def fake_website(cmd=""):
                called.append(("website", cmd))
                return True

            router.registry.register("media_pause", fake_pause, {"risk_tier": "Low"})
            router.registry.register("open_website", fake_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

            self.assertTrue(router.process(command))
            self.assertEqual(called, ["media_pause"], command)

    def test_resume_spotify_routes_to_media_resume_not_toggle_or_browser(self):
        for command in ["resume spotify", "continue music", "continue playback"]:
            speech = DummySpeech()
            router = self._router(speech)
            called = []

            def fake_resume():
                called.append("media_resume")
                return True

            def fake_toggle():
                called.append("media_toggle")
                return True

            def fake_website(cmd=""):
                called.append(("website", cmd))
                return True

            router.registry.register("media_resume", fake_resume, {"risk_tier": "Low"})
            router.registry.register("media_toggle", fake_toggle, {"risk_tier": "Low"})
            router.registry.register("open_website", fake_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

            self.assertTrue(router.process(command))
            self.assertEqual(called, ["media_resume"], command)

    def test_close_named_apps_never_open_browser_fallback(self):
        commands = ["close spotify", "quit spotify", "exit spotify", "close chrome", "close virtual keyboard"]
        for command in commands:
            speech = DummySpeech()
            router = self._router(speech)
            called = []

            def fake_close(cmd=""):
                called.append(("close_app", cmd))
                return True

            def fake_website(cmd=""):
                called.append(("website", cmd))
                return True

            def fake_fallback(cmd="", reason=""):
                called.append(("fallback", cmd, reason))
                return True

            router.registry.register("close_app", fake_close, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
            router.registry.register("open_website", fake_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
            router.registry.register(
                "fallback",
                fake_fallback,
                {"risk_tier": "Low", "parameters": {"cmd": "string", "reason": {"required": False}}},
            )

            self.assertTrue(router.process(command))
            self.assertEqual(called, [("close_app", command)], command)

    def test_open_and_media_commands_route_to_distinct_capabilities(self):
        cases = [
            ("open spotify", "open_app"),
            ("open virtual keyboard", "open_app"),
            ("play liked songs on spotify", "play_media"),
            ("play liked videos on youtube", "play_media"),
            ("search youtube for cats", "web_search"),
            ("type hello world", "type_text"),
            ("set brightness to 50 percent", "set_brightness"),
            ("set volume to 35 percent", "set_volume"),
            ("increase volume by 20 percent", "volume_up"),
            ("decrease volume by 15 percent", "volume_down"),
        ]

        for command, expected_capability in cases:
            speech = DummySpeech()
            router = self._router(speech)
            called = []

            def make_handler(capability):
                def handler(cmd=""):
                    called.append((capability, cmd))
                    return True
                return handler

            for capability in [
                "open_app", "play_media", "web_search", "type_text", "set_brightness",
                "set_volume", "volume_up", "volume_down", "open_website", "fallback",
            ]:
                router.registry.register(
                    capability,
                    make_handler(capability),
                    {"risk_tier": "Low", "parameters": {"cmd": "string"}},
                )

            self.assertTrue(router.process(command))
            self.assertEqual(called[0][0], expected_capability, command)

    def test_app_target_normalizes_common_fillers(self):
        self.assertEqual(apps._get_app_target("open the spotify app"), "spotify")
        self.assertEqual(apps._get_app_target("launch visual studio code application"), "vs code")

    def test_close_app_target_normalizes_common_phrases(self):
        self.assertEqual(apps._get_close_app_target("close the spotify app"), "spotify")
        self.assertEqual(apps._get_close_app_target("quit virtual keyboard"), "on screen keyboard")

    def test_predefined_app_matching_avoids_short_substrings(self):
        name, path = apps._predefined_app_match("x")
        self.assertIsNone(name)
        self.assertIsNone(path)

    def test_website_name_does_not_substring_match_app_shortcut(self):
        with apps._shortcut_lock:
            old_cache = dict(apps._shortcut_cache)
            old_ready = apps._shortcut_index_ready.is_set()
            old_time = apps._last_index_time
            apps._shortcut_cache = {"google chrome": r"C:\Fake\Google Chrome.lnk"}
            apps._shortcut_index_ready.set()
            apps._last_index_time = time.time()  # fresh: suppress refresh-on-miss
        try:
            self.assertIsNone(apps.find_app_shortcut("google", allow_partial=False))
        finally:
            with apps._shortcut_lock:
                apps._shortcut_cache = old_cache
                apps._last_index_time = old_time
                if old_ready:
                    apps._shortcut_index_ready.set()
                else:
                    apps._shortcut_index_ready.clear()

    def test_shortcut_partial_matching_is_token_aware(self):
        with apps._shortcut_lock:
            old_cache = dict(apps._shortcut_cache)
            old_ready = apps._shortcut_index_ready.is_set()
            old_time = apps._last_index_time
            apps._shortcut_cache = {"google chrome": r"C:\Fake\Google Chrome.lnk"}
            apps._shortcut_index_ready.set()
            apps._last_index_time = time.time()  # fresh: suppress refresh-on-miss
        try:
            self.assertEqual(apps.find_app_shortcut("chrome"), r"C:\Fake\Google Chrome.lnk")
            self.assertIsNone(apps.find_app_shortcut("goo"))
        finally:
            with apps._shortcut_lock:
                apps._shortcut_cache = old_cache
                apps._last_index_time = old_time
                if old_ready:
                    apps._shortcut_index_ready.set()
                else:
                    apps._shortcut_index_ready.clear()

    def test_spotify_phrase_cleanup_supports_collections_and_search(self):
        self.assertEqual(browser._clean_spotify_query("open liked songs on spotify"), "liked songs")
        self.assertEqual(browser._clean_spotify_query("show my playlists on spotify"), "playlists")
        self.assertEqual(browser._clean_spotify_query("search spotify for arijit singh"), "arijit singh")

    def test_shared_spotify_query_utility(self):
        self.assertEqual(clean_spotify_query("please play song Tum Ho on Spotify"), "tum ho")
        self.assertEqual(spotify_search_uri("track", "rock & roll"), "spotify:search:track:rock%20%26%20roll")

    def test_spotify_classifier_handles_singer_playlist_album_and_collections(self):
        cases = [
            ("play liked songs on spotify", ("collection", "liked songs")),
            ("play singer Arijit Singh on spotify", ("artist", "arijit singh")),
            ("play Arijit Singh songs on spotify", ("artist", "arijit singh")),
            ("play songs by Shreya Ghoshal on spotify", ("artist", "shreya ghoshal")),
            ("play workout playlist on spotify", ("playlist", "workout")),
            ("play album Divide on spotify", ("album", "divide")),
            ("play song Tum Ho on spotify", ("track", "tum ho")),
        ]
        for command, expected in cases:
            self.assertEqual(classify_spotify_request(command), expected)

    def test_spotify_web_urls_preserve_search_type(self):
        self.assertEqual(
            spotify_web_url_from_uri("spotify:search:playlist:rock%20%26%20roll"),
            "https://open.spotify.com/search/rock%20%26%20roll/playlists",
        )
        self.assertEqual(
            spotify_web_url_from_uri("spotify:search:artist:arijit%20singh"),
            "https://open.spotify.com/search/arijit%20singh/artists",
        )

    def test_spotify_liked_songs_starts_desktop_autoplay_monitor(self):
        speech = DummySpeech()
        browser._LAST_PLAYED_SPOTIFY_TARGET = None

        with (
            mock.patch.object(browser, "find_spotify_exe", return_value=r"C:\Spotify\Spotify.exe"),
            mock.patch("src.execution.capabilities.apps.find_app_shortcut", return_value=None),
            mock.patch.object(browser, "is_spotify_running", return_value=True),
            mock.patch.object(browser, "ensure_spotify_launched", return_value=False),
            mock.patch.object(browser, "_open_spotify_uri") as open_uri,
            mock.patch.object(browser, "_start_spotify_autoplay_monitor") as start_monitor,
        ):
            browser.play(speech, "play liked songs on spotify")

        open_uri.assert_called_once_with("spotify:collection:tracks", True)
        start_monitor.assert_called_once_with("your Liked Songs", force_attempt=True)
        self.assertEqual(speech.spoken, ["Playing your Liked Songs on Spotify."])

    def test_repeated_spotify_collection_command_does_not_toggle_old_track(self):
        speech = DummySpeech()
        browser._LAST_PLAYED_SPOTIFY_TARGET = "liked songs"

        with (
            mock.patch.object(browser, "find_spotify_exe", return_value=r"C:\Spotify\Spotify.exe"),
            mock.patch("src.execution.capabilities.apps.find_app_shortcut", return_value=None),
            mock.patch.object(browser, "is_spotify_running", return_value=True),
            mock.patch.object(browser, "ensure_spotify_launched", return_value=False),
            mock.patch.object(browser, "_open_spotify_uri") as open_uri,
            mock.patch.object(browser, "_start_spotify_autoplay_monitor") as start_monitor,
            mock.patch.object(browser.get_media_controller(), "toggle_play_pause") as toggle,
        ):
            browser.play(speech, "play liked songs on spotify")

        toggle.assert_not_called()
        open_uri.assert_called_once_with("spotify:collection:tracks", True)
        start_monitor.assert_called_once_with("your Liked Songs", force_attempt=True)

    def test_spotify_autoplay_monitor_forces_attempt_even_when_spotify_is_audible(self):
        class ImmediateThread:
            def __init__(self, target, daemon=False):
                self.target = target
                self.daemon = daemon

            def start(self):
                self.target()

        with (
            mock.patch.object(browser, "_spotify_is_audible", return_value=True),
            mock.patch.object(browser, "_play_target_via_focus") as play_target,
            mock.patch.object(browser.threading, "Thread", ImmediateThread),
        ):
            browser._start_spotify_autoplay_monitor("your Liked Songs", force_attempt=False)
            play_target.assert_not_called()
            browser._start_spotify_autoplay_monitor("your Liked Songs", force_attempt=True)
            play_target.assert_called_once_with(max_wait=10.0, force_attempt=True, label="your Liked Songs")

    def test_ui_automation_activation_prefers_invoke_over_mouse_click(self):
        control = mock.Mock()
        self.assertTrue(browser._invoke_or_click(control))
        control.invoke.assert_called_once()
        control.click_input.assert_not_called()

    def test_ui_automation_activation_falls_back_to_click(self):
        control = mock.Mock()
        control.invoke.side_effect = RuntimeError("invoke unavailable")
        self.assertTrue(browser._invoke_or_click(control))
        control.click_input.assert_called_once()

    def test_spotify_visual_play_button_detector_finds_green_button(self):
        image = Image.new("RGB", (240, 180), (18, 18, 18))
        draw = ImageDraw.Draw(image)
        draw.ellipse((82, 52, 132, 102), fill=(30, 215, 96))

        point = browser._find_spotify_play_button_in_image(image)

        self.assertIsNotNone(point)
        self.assertGreaterEqual(point[0], 80)
        self.assertLessEqual(point[0], 135)
        self.assertGreaterEqual(point[1], 50)
        self.assertLessEqual(point[1], 105)

    def test_spotify_collection_commands_share_autoplay_path(self):
        cases = [
            ("play playlist on spotify", "spotify:collection:playlists", "your playlists"),
            ("play my playlists on spotify", "spotify:collection:playlists", "your playlists"),
            ("play my albums on spotify", "spotify:collection:albums", "your albums"),
            ("play my artists on spotify", "spotify:collection:artists", "your artists"),
            ("play my podcasts on spotify", "spotify:collection:podcasts", "your podcasts"),
        ]

        for command, expected_uri, expected_label in cases:
            speech = DummySpeech()
            browser._LAST_PLAYED_SPOTIFY_TARGET = None
            with (
                mock.patch.object(browser, "find_spotify_exe", return_value=r"C:\Spotify\Spotify.exe"),
                mock.patch("src.execution.capabilities.apps.find_app_shortcut", return_value=None),
                mock.patch.object(browser, "is_spotify_running", return_value=True),
                mock.patch.object(browser, "ensure_spotify_launched", return_value=False),
                mock.patch.object(browser, "_open_spotify_uri") as open_uri,
                mock.patch.object(browser, "_start_spotify_autoplay_monitor") as start_monitor,
            ):
                browser.play(speech, command)

            open_uri.assert_called_once_with(expected_uri, True)
            start_monitor.assert_called_once_with(expected_label, force_attempt=True)
            self.assertEqual(speech.spoken, [f"Playing {expected_label} on Spotify."])

    def test_spotify_artist_and_playlist_requests_resolve_specific_targets(self):
        cases = [
            ("play singer arijit singh on spotify", "artist", "arijit singh", "spotify:artist:abc123", "Starting arijit singh on Spotify."),
            ("play workout playlist on spotify", "playlist", "workout", "spotify:playlist:def456", "Starting workout on Spotify."),
        ]
        for command, kind, term, resolved_uri, spoken in cases:
            speech = DummySpeech()
            browser._LAST_PLAYED_SPOTIFY_TARGET = None
            with (
                mock.patch.object(browser, "find_spotify_exe", return_value=r"C:\Spotify\Spotify.exe"),
                mock.patch("src.execution.capabilities.apps.find_app_shortcut", return_value=None),
                mock.patch.object(browser, "is_spotify_running", return_value=True),
                mock.patch.object(browser, "ensure_spotify_launched", return_value=False),
                mock.patch.object(browser.MusicResolver, "resolve_item", return_value=resolved_uri) as resolve_item,
                mock.patch.object(browser, "_open_spotify_uri") as open_uri,
                mock.patch.object(browser, "_start_spotify_autoplay_monitor") as start_monitor,
            ):
                browser.play(speech, command)

            resolve_item.assert_called_once_with(kind, term)
            open_uri.assert_called_once_with(resolved_uri, True)
            start_monitor.assert_called_once_with(f"{kind} {term}", force_attempt=True)
            self.assertEqual(speech.spoken, [spoken])

    def test_spotify_launch_has_no_fixed_sleep(self):
        with (
            mock.patch.object(browser, "is_spotify_running", return_value=False),
            mock.patch.object(browser, "find_spotify_exe", return_value=r"C:\Spotify\Spotify.exe"),
            mock.patch.object(browser.subprocess, "Popen"),
            mock.patch.object(browser.time, "sleep") as sleep,
        ):
            self.assertTrue(browser.ensure_spotify_launched())

        sleep.assert_not_called()

    def test_play_media_is_low_friction_without_consent_scope(self):
        speech = DummySpeech()
        router = self._router(speech)
        metadata = router.registry.get("play_media").metadata
        self.assertFalse(router._requires_consent(metadata))

    def test_virtual_keyboard_is_known_app_alias(self):
        self.assertEqual(apps._get_app_target("open virtual keyboard"), "on screen keyboard")
        self.assertTrue(apps.is_known_app("virtual keyboard"))

    def test_system_exe_without_args_uses_shell_launch(self):
        with (
            mock.patch.object(apps.os, "startfile") as startfile,
            mock.patch.object(apps.subprocess, "Popen") as popen,
        ):
            self.assertTrue(apps._launch_resolved_app("osk.exe"))

        startfile.assert_called_once_with("osk.exe")
        popen.assert_not_called()

    def test_close_app_reports_not_running_without_web_fallback(self):
        speech = DummySpeech()
        with (
            mock.patch.object(apps, "_candidate_process_names", return_value={"spotify"}),
            mock.patch.object(apps, "is_app_running", return_value=False),
            mock.patch.object(apps, "_close_running_app_windows") as close_windows,
        ):
            self.assertTrue(apps.close_app(speech, "close spotify"))

        close_windows.assert_not_called()
        self.assertEqual(speech.spoken, ["spotify is not running."])

    def test_close_app_posts_close_to_running_app_windows(self):
        speech = DummySpeech()
        with (
            mock.patch.object(apps, "_candidate_process_names", return_value={"spotify"}),
            mock.patch.object(apps, "is_app_running", return_value=True),
            mock.patch.object(apps, "_close_running_app_windows", return_value=1) as close_windows,
        ):
            self.assertTrue(apps.close_app(speech, "close spotify"))

        close_windows.assert_called_once_with({"spotify"})
        self.assertEqual(speech.spoken, ["Closing spotify."])

    def test_gatekeeper_negative_phrase_takes_precedence(self):
        gatekeeper = RiskGatekeeper()
        self.assertFalse(gatekeeper._is_affirmative("not okay"))
        self.assertFalse(gatekeeper._is_affirmative("okay but not now"))
        self.assertFalse(gatekeeper._is_affirmative("no, do not do it"))
        self.assertFalse(gatekeeper._is_affirmative("nope"))
        self.assertFalse(gatekeeper._is_affirmative("cancel"))
        self.assertFalse(gatekeeper._is_affirmative("don't"))
        self.assertTrue(gatekeeper._is_affirmative("yes"))
        self.assertTrue(gatekeeper._is_affirmative("yeah"))
        self.assertTrue(gatekeeper._is_affirmative("sure"))

    def test_search_urls_are_query_encoded(self):
        speech = DummySpeech()
        cases = [
            ("search rock & roll", "https://www.google.com/search?q=rock+%26+roll"),
            ("search chapter #1", "https://www.google.com/search?q=chapter+%231"),
            ("search 50% discount", "https://www.google.com/search?q=50%25+discount"),
            ("search why?", "https://www.google.com/search?q=why%3F"),
            ("search नमस्ते", "https://www.google.com/search?q=%E0%A4%A8%E0%A4%AE%E0%A4%B8%E0%A5%8D%E0%A4%A4%E0%A5%87"),
        ]
        for command, expected_url in cases:
            opened = []
            with mock.patch.object(browser.webbrowser, "open", side_effect=opened.append):
                browser.search(speech, command)
            self.assertEqual(opened, [expected_url])


if __name__ == "__main__":
    unittest.main()
