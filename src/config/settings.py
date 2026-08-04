"""All configuration in one place."""
import sys
import os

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
