"""All configuration in one place."""

ASSISTANT_NAME = "Baby"
WAKE_WORDS = ["hey baby", "hey assistant", "okay baby"]
WAKE_ALIASES = {
    "hey bobby": "hey baby",
    "hey bebi": "hey baby",
    "hey bebe": "hey baby",
    "ok baby": "okay baby",
    "okay bobby": "okay baby",
}
GREETING = "Hello legend, Baby is online. All systems are yours."
FAREWELL = "Going offline, bhai. Call me anytime."

SPEECH_RATE = 178
SPEECH_VOLUME = 1.0
VOICE_INDEX = 1

ENERGY_THRESHOLD = 2500
PAUSE_THRESHOLD = 0.8
PASSIVE_PHRASE_LIMIT = 8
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
    "vs code": r"C:\Users\{username}\AppData\Local\Programs\Microsoft VS Code\Code.exe",
    "vscode": r"C:\Users\{username}\AppData\Local\Programs\Microsoft VS Code\Code.exe",
    "whatsapp": r"C:\Users\{username}\AppData\Local\WhatsApp\WhatsApp.exe",
    "telegram": r"C:\Users\{username}\AppData\Roaming\Telegram Desktop\Telegram.exe",
    "discord": r"C:\Users\{username}\AppData\Local\Discord\Update.exe --processStart Discord.exe",
    "zoom": r"C:\Users\{username}\AppData\Roaming\Zoom\bin\Zoom.exe",
    "teams": r"C:\Users\{username}\AppData\Local\Microsoft\Teams\Update.exe --processStart Teams.exe",
    "spotify app": r"C:\Users\{username}\AppData\Roaming\Spotify\Spotify.exe",
    "vlc": r"C:\Program Files\VideoLAN\VLC\vlc.exe",
    "camera": "start microsoft.windows.camera:",
    "clock": "start ms-clock:", "store": "start ms-windows-store:",
    "photos": "start ms-photos:",
}
