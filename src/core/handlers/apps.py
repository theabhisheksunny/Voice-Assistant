"""App launcher handler."""
import os, subprocess, logging
from src.config.settings import APPS
from src.utils.vocab import addr

logger = logging.getLogger(__name__)
USERNAME = os.getlogin()


def handle_app(speech, cmd: str) -> bool:
    for name, path in APPS.items():
        if name in cmd:
            resolved = path.replace("{username}", USERNAME)
            try:
                if resolved.startswith("start "):
                    subprocess.Popen(resolved, shell=True)
                elif os.path.exists(resolved):
                    subprocess.Popen(resolved, shell=True)
                else:
                    subprocess.Popen(f'start "" "{resolved}"', shell=True)
                speech.speak(f"Opening {name}, {addr()}.")
            except Exception as e:
                logger.error(f"App launch failed: {e}")
                speech.speak(f"Couldn't open {name}, {addr()}.")
            return True
    return False
