import sys
import os
import logging

# Configure logging to print info messages to stdout
logging.basicConfig(level=logging.INFO, format='%(levelname)s:%(name)s:%(message)s')

# Append current directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.execution.router.router import CommandRouter

class MockSpeech:
    def __init__(self):
        class MockOverlay:
            def set_state(self, state):
                print(f"[Overlay State] -> {state}")
            def set_intelligence_active(self, active):
                print(f"[Overlay Intel] -> {active}")
            def set_user_interaction_active(self, active):
                print(f"[Overlay Interaction] -> {active}")
        self.overlay = MockOverlay()

    def speak(self, text: str, wait: bool = True):
        print(f"[Speech speak] -> {text}")

    def listen_active(self) -> str:
        return "yes"

    def set_intelligence_active(self, active):
        print(f"[Intel Active] -> {active}")

    def set_user_interaction_active(self, active):
        print(f"[Interaction Active] -> {active}")

def test_routing():
    speech = MockSpeech()
    router = CommandRouter(speech)

    print("\n--- TEST 1: play a song (should route to Spotify app if installed) ---")
    router.process("play bohemian rhapsody")

    print("\n--- TEST 2: open whatsapp (should route to local WhatsApp app if installed) ---")
    router.process("open whatsapp")

    print("\n--- TEST 3: whatsapp (should route to local WhatsApp app if installed) ---")
    router.process("whatsapp")

    print("\n--- TEST 4: open spotify (should route to local Spotify app) ---")
    router.process("open spotify")

    print("\n--- TEST 5: play song on youtube (should explicitly go to YouTube) ---")
    router.process("play bohemian rhapsody on youtube")

    print("\n--- TEST 6: tell me idea about this place on youtube (should route to YouTube) ---")
    router.process("tell me idea about this place on youtube")

    print("\n--- TEST 7: despacito on spotify (should route to Spotify) ---")
    router.process("despacito on spotify")

    print("\n--- TEST 8: minimize window (should route to AutomationCapability minimize_window) ---")
    router.process("minimize")

    print("\n--- TEST 9: open downloads folder (should route to FileCapability open_file with path=Downloads) ---")
    router.process("open downloads")

    print("\n--- TEST 10: press enter (should route to AutomationCapability press_enter) ---")
    router.process("press enter")

if __name__ == "__main__":
    test_routing()
