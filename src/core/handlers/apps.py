"""App launcher handler - launches local apps and indexes Windows shortcuts."""
import os
import subprocess
import logging
import threading
from src.config.settings import APPS

logger = logging.getLogger(__name__)
USERNAME = os.getlogin()

_shortcut_cache = {}


def index_shortcuts():
    """Indexes Windows Start Menu shortcuts in a background thread for instant lookups."""
    global _shortcut_cache
    cache = {}
    paths = [
        r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
        os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs")
    ]
    for base_path in paths:
        if os.path.exists(base_path):
            for root, dirs, files in os.walk(base_path):
                for file in files:
                    if file.lower().endswith(".lnk"):
                        name = os.path.splitext(file)[0].lower().strip()
                        cache[name] = os.path.join(root, file)
    _shortcut_cache = cache
    logger.info(f"Indexed {len(_shortcut_cache)} Start Menu shortcuts.")


# Start indexing asynchronously on module load
threading.Thread(target=index_shortcuts, daemon=True).start()


def _get_app_target(cmd: str) -> str:
    """Extracts target application name by stripping verb prefixes."""
    cmd_clean = cmd.lower().strip()
    # Handle "open to..." and standard action prefixes
    for prefix in ["open to ", "open ", "launch ", "start ", "run "]:
        if cmd_clean.startswith(prefix):
            return cmd_clean[len(prefix):].strip()
    return cmd_clean


def find_app_shortcut(target: str) -> str:
    """Finds a matching shortcut from the cache using exact or substring matching."""
    if not target:
        return None
    target_lower = target.lower().strip()
    # 1. Exact Match
    if target_lower in _shortcut_cache:
        return _shortcut_cache[target_lower]
    # 2. Substring Match
    for name, path in _shortcut_cache.items():
        if target_lower in name:
            return path
    return None


def handle_app(speech, cmd: str) -> bool:
    """Attempts to open the app locally. Returns True on success, False to trigger fallback."""
    target = _get_app_target(cmd)
    if not target:
        return False

    # 1. Check Predefined APPS first
    for name, path in APPS.items():
        if name == target or name in target:
            resolved = os.path.expandvars(path)
            is_system = resolved.endswith(".exe") and "\\" not in resolved
            is_protocol = resolved.startswith("start ")
            
            # Only launch if it is a protocol/system executable or the file actually exists
            if is_system or is_protocol or os.path.exists(resolved):
                try:
                    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                    subprocess.Popen(resolved, shell=True, creationflags=flags)
                    speech.speak(f"Opening {name}.")
                    return True
                except Exception as e:
                    logger.error(f"Predefined app launch failed for {name}: {e}")

    # 2. Search Windows Start Menu shortcuts dynamically
    shortcut_path = find_app_shortcut(target)
    if shortcut_path:
        try:
            os.startfile(shortcut_path)
            app_display_name = os.path.splitext(os.path.basename(shortcut_path))[0]
            speech.speak(f"Opening {app_display_name}.")
            return True
        except Exception as e:
            logger.error(f"Shortcut launch failed for {shortcut_path}: {e}")

    # Not found locally
    return False
