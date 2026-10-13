"""All configuration in one place.

Defaults can be overridden with ``assistant_settings.json`` in ``PERSIST_DIR``.
That keeps local preferences out of source edits while preserving simple module
constants for the rest of the app.
"""
import sys
import os
import json
import logging

logger = logging.getLogger(__name__)

if getattr(sys, 'frozen', False):
    PERSIST_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "BabyVoiceAssistant")
else:
    PERSIST_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ASSISTANT_NAME = "Baby"
WAKE_WORDS = ["hey baby", "hey assistant", "okay baby"]
WAKE_ALIASES = {
    "hey bobby": "hey baby",
    "hey bebi": "hey baby",
    "hey bebe": "hey baby",
    "ok baby": "okay baby",
    "okay bobby": "okay baby",
}
GREETING = "Hello, I am online and ready to help."
FAREWELL = "Going offline. Just say my wake word when you need me."

SPEECH_RATE = 178
SPEECH_VOLUME = 1.0
VOICE_INDEX = 1

# High-quality neural voice selection (Siri/Google-like clear voice)
# Common options:
# - Female (Indian English): en-IN-NeerjaNeural (great for Hinglish)
# - Female (US English): en-US-AvaNeural, en-US-EmmaNeural
# - Male (US English): en-US-AndrewNeural, en-US-BrianNeural
# - Male (Indian English): en-IN-PrabhatNeural
EDGE_VOICE = "en-IN-NeerjaNeural"

ENERGY_THRESHOLD = 2500
PAUSE_THRESHOLD = 0.8          # Allows standard user pauses without cutting off speech mid-sentence
PASSIVE_PHRASE_LIMIT = 3       # Restricts passive recording window so wake word reacts instantly
ACTIVE_PHRASE_LIMIT = 15
ACTIVE_TIMEOUT = 8
MIC_RETRY_DELAY = 2
MIC_FAILURE_PAUSE = 8
MIC_FAILURE_LIMIT = 3
LISTEN_HEARTBEAT_SECONDS = 60
TTS_TIMEOUT = 20
STT_PROVIDER = "google"
STT_FALLBACKS = ["sphinx"]
AUDIT_REDACT_COMMANDS = True
AUDIT_ENABLED = True
REQUIRE_ADMIN = False
HITL_THRESHOLD = "Medium"
DRY_RUN_MODE = False

# Keep this off by default. The audio gesture detector needs the same
# microphone as wake-word recognition, which can make Baby miss commands.
ENABLE_AUDIO_GESTURES = False

APPS = {
    "calculator": "calc.exe", "notepad": "notepad.exe",
    "command prompt": "cmd.exe", "cmd": "cmd.exe",
    "terminal": "wt.exe", "powershell": "powershell.exe",
    "file explorer": "explorer.exe", "explorer": "explorer.exe",
    "task manager": "taskmgr.exe", "control panel": "control.exe",
    "settings": "start ms-settings:", "device manager": "devmgmt.msc",
    "registry editor": "regedit.exe", "system info": "msinfo32.exe",
    "snipping tool": "start ms-screenclip:", "paint": "mspaint.exe",
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "google chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "firefox": r"C:\Program Files\Mozilla Firefox\firefox.exe",
    "brave": r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    "word": r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE",
    "excel": r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE",
    "powerpoint": r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE",
    "vs code": r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
    "vscode": r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
    "whatsapp": r"%LOCALAPPDATA%\WhatsApp\WhatsApp.exe",
    "telegram": r"%APPDATA%\Telegram Desktop\Telegram.exe",
    "discord": r"%LOCALAPPDATA%\Discord\Update.exe --processStart Discord.exe",
    "zoom": r"%APPDATA%\Zoom\bin\Zoom.exe",
    "teams": r"%LOCALAPPDATA%\Microsoft\Teams\Update.exe --processStart Teams.exe",
    "spotify": "start spotify:",
    "on screen keyboard": "osk.exe", "onscreen keyboard": "osk.exe",
    "virtual keyboard": "osk.exe", "touch keyboard": r"%CommonProgramFiles%\microsoft shared\ink\TabTip.exe",
    "vlc": r"%ProgramFiles%\VideoLAN\VLC\vlc.exe",
    "camera": "start microsoft.windows.camera:",
    "clock": "start ms-clock:", "store": "start ms-windows-store:",
    "photos": "start ms-photos:",
}

NOTES_FILE = r"%USERPROFILE%\Documents\assistant_notes.txt"

USER_SETTINGS_FILE = os.path.join(PERSIST_DIR, "assistant_settings.json")

_OVERRIDABLE_SETTINGS = {
    "ASSISTANT_NAME": str,
    "WAKE_WORDS": list,
    "WAKE_ALIASES": dict,
    "GREETING": str,
    "FAREWELL": str,
    "SPEECH_RATE": int,
    "SPEECH_VOLUME": float,
    "VOICE_INDEX": int,
    "EDGE_VOICE": str,
    "ENERGY_THRESHOLD": int,
    "PAUSE_THRESHOLD": float,
    "PASSIVE_PHRASE_LIMIT": int,
    "ACTIVE_PHRASE_LIMIT": int,
    "ACTIVE_TIMEOUT": int,
    "MIC_RETRY_DELAY": int,
    "MIC_FAILURE_PAUSE": int,
    "MIC_FAILURE_LIMIT": int,
    "LISTEN_HEARTBEAT_SECONDS": int,
    "TTS_TIMEOUT": int,
    "ENABLE_AUDIO_GESTURES": bool,
    "STT_PROVIDER": str,
    "STT_FALLBACKS": list,
    "AUDIT_REDACT_COMMANDS": bool,
    "AUDIT_ENABLED": bool,
    "REQUIRE_ADMIN": bool,
    "HITL_THRESHOLD": str,
    "DRY_RUN_MODE": bool,
    "APPS": dict,
    "NOTES_FILE": str,
}


def _valid_setting_value(name: str, value) -> bool:
    expected = _OVERRIDABLE_SETTINGS[name]
    if expected is bool:
        return isinstance(value, bool)
    if expected is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if expected is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, expected)


def load_user_settings(path: str = USER_SETTINGS_FILE) -> dict:
    """Load persisted user preferences; invalid or missing files are ignored."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        logger.exception("Failed to load user settings from %s.", path)
        return {}


def apply_user_settings(settings: dict) -> dict:
    """Apply validated preference overrides and return the accepted values."""
    applied = {}
    for name, value in (settings or {}).items():
        if name not in _OVERRIDABLE_SETTINGS:
            logger.warning("Ignoring unknown setting: %s", name)
            continue
        if not _valid_setting_value(name, value):
            logger.warning("Ignoring invalid value for setting: %s", name)
            continue
        if name == "APPS":
            APPS.update({str(k).lower().strip(): os.path.expandvars(str(v)) for k, v in value.items()})
            applied[name] = value
        elif name == "WAKE_ALIASES":
            WAKE_ALIASES.update({str(k).lower().strip(): str(v).lower().strip() for k, v in value.items()})
            applied[name] = value
        elif name == "WAKE_WORDS":
            globals()[name] = [str(item).lower().strip() for item in value if str(item).strip()]
            applied[name] = globals()[name]
        elif name == "STT_FALLBACKS":
            globals()[name] = [str(item).lower().strip() for item in value if str(item).strip()]
            applied[name] = globals()[name]
        else:
            globals()[name] = value
            applied[name] = value
    return applied


APPLIED_USER_SETTINGS = apply_user_settings(load_user_settings())
