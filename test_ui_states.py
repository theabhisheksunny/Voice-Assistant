import unittest

from src.ui.tray.tray import TrayApp


class DummyAssistant:
    sleeping = True


class TrayStateTests(unittest.TestCase):
    def test_tooltip_state_mapping(self):
        tray = TrayApp(DummyAssistant())
        self.assertEqual(tray._state_from_tooltip("Listening..."), "listening")
        self.assertEqual(tray._state_from_tooltip("Listening - media paused"), "listening")
        self.assertEqual(tray._state_from_tooltip("Processing..."), "processing")
        self.assertEqual(tray._state_from_tooltip("Speaking"), "speaking")
        self.assertEqual(tray._state_from_tooltip("Startup failed - see logs"), "error")
        self.assertEqual(tray._state_from_tooltip("Sleeping"), "sleeping")

    def test_icons_are_cached_by_state(self):
        tray = TrayApp(DummyAssistant())
        first = tray._make_icon("listening")
        second = tray._make_icon("listening")
        self.assertIs(first, second)


if __name__ == "__main__":
    unittest.main()
