"""Tests for fully dynamic app discovery: Desktop + Start Menu shortcut
indexing, Microsoft Store / UWP discovery via shell:AppsFolder, and
live/TTL re-indexing.

Test classification
-------------------
MOCKED: Filesystem walking and the PowerShell ``Get-StartApps`` call are
patched, so these are deterministic and OS-independent. They exercise the real
discovery/matching/launch-priority logic without touching the live system.
"""
import time
import unittest
from unittest import mock

from src.execution.capabilities import apps


def _freeze_caches(shortcut=None, uwp=None, fresh=True):
    """Context helper: install fake caches and restore afterwards."""
    with apps._shortcut_lock:
        state = {
            "cache": dict(apps._shortcut_cache),
            "uwp": dict(apps._uwp_cache),
            "ready": apps._shortcut_index_ready.is_set(),
            "time": apps._last_index_time,
        }
        apps._shortcut_cache = dict(shortcut or {})
        apps._uwp_cache = dict(uwp or {})
        apps._shortcut_index_ready.set()
        apps._last_index_time = time.time() if fresh else 0.0
    return state


def _restore(state):
    with apps._shortcut_lock:
        apps._shortcut_cache = state["cache"]
        apps._uwp_cache = state["uwp"]
        apps._last_index_time = state["time"]
        if state["ready"]:
            apps._shortcut_index_ready.set()
        else:
            apps._shortcut_index_ready.clear()


class ShortcutIndexPathTests(unittest.TestCase):
    """MOCKED: Desktop + Start Menu paths are included in the scan set."""

    def test_desktop_and_public_desktop_are_indexed(self):
        paths = apps._shortcut_index_paths()
        lowered = [p.lower() for p in paths]
        # Start Menu machine + user.
        self.assertTrue(any("start menu" in p for p in lowered))
        # User Desktop and Public Desktop.
        self.assertTrue(any(p.endswith("desktop") for p in lowered))

    def test_paths_are_deduplicated_and_expanded(self):
        paths = apps._shortcut_index_paths()
        # No unexpanded environment variables leak through.
        self.assertFalse(any("%" in p for p in paths))
        # No duplicates (case/normalized).
        norm = [p.lower().rstrip("\\") for p in paths]
        self.assertEqual(len(norm), len(set(norm)))


class DesktopShortcutScanTests(unittest.TestCase):
    """MOCKED: _scan_shortcuts picks up .lnk from Desktop as well."""

    def test_scan_collects_desktop_lnk(self):
        def fake_walk(base):
            if base == r"C:\Users\me\Desktop":
                return [(base, [], ["My Game.lnk", "notes.txt"])]
            return []

        with (
            mock.patch.object(apps, "_shortcut_index_paths", return_value=[r"C:\Users\me\Desktop"]),
            mock.patch.object(apps.os.path, "exists", return_value=True),
            mock.patch.object(apps.os, "walk", side_effect=fake_walk),
        ):
            cache = apps._scan_shortcuts()

        self.assertIn("my game", cache)
        self.assertEqual(cache["my game"], r"C:\Users\me\Desktop\My Game.lnk")
        self.assertNotIn("notes", cache)  # non-.lnk ignored


class UwpDiscoveryTests(unittest.TestCase):
    """MOCKED: Store/UWP discovery via patched PowerShell output."""

    def test_scan_uwp_parses_get_startapps(self):
        fake = mock.Mock(returncode=0, stdout="Netflix|AppXabc!App\nWhatsApp|1234WhatsApp_pkg!App\n", stderr="")
        with (
            mock.patch.object(apps.os, "name", "nt"),
            mock.patch.object(apps.subprocess, "run", return_value=fake),
        ):
            cache = apps._scan_uwp_apps()

        self.assertEqual(cache["netflix"], "AppXabc!App")
        self.assertEqual(cache["whatsapp"], "1234WhatsApp_pkg!App")

    def test_scan_uwp_empty_on_failure(self):
        fake = mock.Mock(returncode=1, stdout="", stderr="boom")
        with (
            mock.patch.object(apps.os, "name", "nt"),
            mock.patch.object(apps.subprocess, "run", return_value=fake),
        ):
            self.assertEqual(apps._scan_uwp_apps(), {})

    def test_find_uwp_app_exact_and_partial(self):
        state = _freeze_caches(uwp={"netflix": "AppXabc!App", "xbox game bar": "XboxId!App"})
        try:
            self.assertEqual(apps.find_uwp_app("netflix"), ("netflix", "AppXabc!App"))
            # token-aware partial: "xbox" matches "xbox game bar"? only if all target
            # words in shortcut words -> yes.
            name, app_id = apps.find_uwp_app("xbox game bar")
            self.assertEqual(app_id, "XboxId!App")
            self.assertEqual(apps.find_uwp_app("nonexistent app"), (None, None))
        finally:
            _restore(state)

    def test_launch_uwp_uses_shell_appsfolder(self):
        with (
            mock.patch.object(apps.os, "name", "nt"),
            mock.patch.object(apps.subprocess, "Popen") as popen,
        ):
            self.assertTrue(apps._launch_uwp_app("AppXabc!App"))
            args = popen.call_args[0][0]
            self.assertEqual(args[0], "explorer.exe")
            self.assertEqual(args[1], r"shell:AppsFolder\AppXabc!App")


class ReindexOnMissTests(unittest.TestCase):
    """MOCKED: a stale miss triggers one refresh, then the lookup succeeds."""

    def test_find_app_shortcut_refreshes_on_stale_miss(self):
        state = _freeze_caches(shortcut={}, fresh=False)  # stale + empty
        try:
            def fake_refresh(force=False):
                with apps._shortcut_lock:
                    apps._shortcut_cache = {"blender": r"C:\Desktop\Blender.lnk"}
                    apps._last_index_time = time.time()

            with mock.patch.object(apps, "_refresh_index", side_effect=fake_refresh):
                # First match misses (empty cache), refresh installs it, retry hits.
                self.assertEqual(apps.find_app_shortcut("blender"), r"C:\Desktop\Blender.lnk")
        finally:
            _restore(state)

    def test_fresh_index_does_not_refresh_on_miss(self):
        state = _freeze_caches(shortcut={"chrome": r"C:\x\chrome.lnk"}, fresh=True)
        try:
            with mock.patch.object(apps, "_refresh_index") as refresh:
                self.assertIsNone(apps.find_app_shortcut("totally missing app xyz"))
                refresh.assert_not_called()  # fresh index => no refresh-on-miss
        finally:
            _restore(state)

    def test_index_staleness_boundary(self):
        state = _freeze_caches(fresh=True)
        try:
            with apps._shortcut_lock:
                apps._last_index_time = time.time()
            self.assertFalse(apps._index_is_stale())
            with apps._shortcut_lock:
                apps._last_index_time = time.time() - apps._INDEX_TTL_SECONDS - 1
            self.assertTrue(apps._index_is_stale())
        finally:
            _restore(state)


class LaunchPriorityTests(unittest.TestCase):
    """MOCKED: handle_app prefers installed/running over UWP over browser."""

    def test_uwp_launches_when_no_predefined_or_shortcut(self):
        # Use a non-website app name so UWP resolution is not website-gated.
        state = _freeze_caches(shortcut={}, uwp={"xbox game bar": "AppXabc!App"})
        spoken = []

        class Speech:
            def speak(self, text, wait=True):
                spoken.append(text)

        try:
            with (
                mock.patch.object(apps, "is_app_running", return_value=False),
                mock.patch.object(apps, "_predefined_app_match", return_value=(None, None)),
                mock.patch.object(apps, "find_app_shortcut", return_value=None),
                mock.patch.object(apps, "_launch_uwp_app", return_value=True) as launch,
            ):
                self.assertTrue(apps.handle_app(Speech(), "open xbox game bar"))
                launch.assert_called_once_with("AppXabc!App")
        finally:
            _restore(state)

    def test_shortcut_preferred_over_uwp(self):
        # Both a shortcut and a UWP entry exist; the shortcut must win.
        state = _freeze_caches(
            shortcut={"netflix": r"C:\Desktop\Netflix.lnk"},
            uwp={"netflix": "AppXabc!App"},
        )

        class Speech:
            def speak(self, text, wait=True):
                pass

        try:
            with (
                mock.patch.object(apps, "is_app_running", return_value=False),
                mock.patch.object(apps, "_predefined_app_match", return_value=(None, None)),
                mock.patch.object(apps.os, "startfile") as startfile,
                mock.patch.object(apps, "_launch_uwp_app") as uwp_launch,
            ):
                self.assertTrue(apps.handle_app(Speech(), "open netflix"))
                startfile.assert_called_once()  # shortcut launched
                uwp_launch.assert_not_called()  # UWP never reached
        finally:
            _restore(state)

    def test_website_named_target_does_not_trigger_uwp(self):
        # "spotify" is a WEBSITE; a bare miss should not hijack via UWP.
        state = _freeze_caches(shortcut={}, uwp={"spotify": "SpotifyId!App"})

        class Speech:
            def speak(self, text, wait=True):
                pass

        try:
            with (
                mock.patch.object(apps, "is_app_running", return_value=False),
                mock.patch.object(apps, "_predefined_app_match", return_value=(None, None)),
                mock.patch.object(apps, "find_app_shortcut", return_value=None),
                mock.patch.object(apps, "_launch_uwp_app") as uwp_launch,
            ):
                # spotify is in WEBSITES, so handle_app returns False (lets the
                # router try the website) and must NOT launch the UWP app.
                self.assertFalse(apps.handle_app(Speech(), "open spotify"))
                uwp_launch.assert_not_called()
        finally:
            _restore(state)

    def test_running_app_is_focused_not_relaunched(self):
        state = _freeze_caches(shortcut={"netflix": r"C:\x\Netflix.lnk"}, uwp={"netflix": "AppXabc!App"})

        class Speech:
            def speak(self, text, wait=True):
                pass

        try:
            with (
                mock.patch.object(apps, "is_app_running", return_value=True),
                mock.patch.object(apps, "focus_app_if_running", return_value=True) as focus,
                mock.patch.object(apps.os, "startfile") as startfile,
                mock.patch.object(apps, "_launch_uwp_app") as uwp_launch,
            ):
                self.assertTrue(apps.handle_app(Speech(), "open netflix"))
                focus.assert_called_once()
                startfile.assert_not_called()
                uwp_launch.assert_not_called()
        finally:
            _restore(state)


class KnownAppTests(unittest.TestCase):
    """MOCKED: is_known_app recognizes dynamically discovered UWP apps."""

    def test_uwp_app_is_known(self):
        state = _freeze_caches(shortcut={}, uwp={"xbox game bar": "AppXabc!App"})
        try:
            with mock.patch.object(apps, "_predefined_app_match", return_value=(None, None)):
                self.assertTrue(apps.is_known_app("xbox game bar"))
                self.assertFalse(apps.is_known_app("some unknown thing xyz"))
        finally:
            _restore(state)


if __name__ == "__main__":
    unittest.main()
