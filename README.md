# 🤖 Voice Assistant (Baby)

AI-powered desktop voice assistant for Windows 10/11.
Runs silently in background. Responds only to **"Hey Baby"**.
Hindi + English personality.

---

## Setup & Run

```
setup.bat          ← one-time install
run.bat            ← launch (silent, tray only)
run_admin.bat      ← launch (silent, admin, tray only)
run_debug.bat      ← debug mode with terminal logs
```

---

## Project Structure

```
Voice-Assistant/
├── main.py              # Entry point
├── setup.bat            # Install script
├── run.bat              # Production (silent tray)
├── run_debug.bat        # Debug mode
├── run_admin.bat        # Production (silent)
├── build.py             # Build .exe
├── requirements.txt
├── .gitignore
│
└── src/
    ├── config/
    │   ├── settings.py      # Apps, speech, wake words
    │   └── websites.py      # 100+ website registry
    │
    ├── core/
    │   ├── assistant.py     # Main loop (wake word → command)
    │   ├── speech.py        # TTS + recognition engine
    │   ├── router.py        # Command dispatcher
    │   ├── gestures.py      # Physical event reactions
    │   └── handlers/
    │       ├── apps.py          # App launching
    │       ├── browser.py       # Web, search, play, maps
    │       ├── system.py        # Power, volume, info
    │       ├── automation.py    # Windows, typing, files
    │       └── personality.py   # Jokes, greetings (Hindi+English)
    │
    ├── gui/
    │   └── tray.py          # System tray icon
    │
    ├── utils/
    │   ├── logger.py        # Logging
    │   └── vocab.py         # Dynamic Hindi+English words
    │
    └── assets/
        └── create_icon.py   # Icon generator
```

---

## Logging & Troubleshooting

All logs are written to the `logs/` directory in the project root:
- **`logs/assistant.log`**: The main runtime log file. It records voice recognitions, gesture activities, status transitions, and generic errors.
- **`logs/startup_error.log`**: Captures early initialization errors (e.g., dependency import issues) before the main logger is active.

### Are these log files required?
No, they are **not required** for the voice assistant to run. You can safely delete the `logs/` directory or its contents at any time. The application will automatically recreate them on the next launch.

### How to access them:
- **System Tray:** Right-click the system tray icon and select **"Open Logs"**.
- **Filesystem:** Open `logs/assistant.log` in any text editor.

---

## All Functionality

### Voice Activation
- Wake words: "Hey Baby", "Hey Assistant", "Okay Baby"
- Always listening → only responds to wake word

### 🎵 Play (YouTube)
- "play [anything]" → YouTube in browser

### 🌐 100+ Websites (direct open)
- YouTube, Netflix, Instagram, Amazon, Flipkart, Myntra, Gmail, GitHub, ChatGPT, Zomato, Swiggy, etc.

### 💻 50+ Apps
- Calculator, Chrome, Edge, VS Code, Notepad, WhatsApp, Discord, Zoom, VLC, etc.

### 🔍 Search
- "search [query]" → Google
- "search on youtube [query]" → YouTube
- Unknown commands → auto-Googled

### 🗺️ Maps, News, Translate
- "maps of Delhi", "news about cricket", "translate hello"

### ⏰ Time, Date, Weather
- "what time", "today", "weather in Mumbai"

### 📸 Screenshot
- "take a screenshot"

### 🔊 Volume & Brightness
- up, down, mute, max

### 🎶 Media Control
- pause, next, previous

### 🪟 Window Management
- minimize, maximize, close, snap left/right, fullscreen, desktop

### ⌨️ Typing & 30+ Shortcuts
- "type hello", "shortcut copy", "shortcut save"

### 📂 Folders
- Downloads, Documents, Pictures, Desktop, custom folders

### 📊 System Info
- Battery, CPU, RAM, disk, IP, uptime

### ⚡ Power
- Shutdown, restart, lock, sleep, hibernate (with confirmation)

### 🌐 Network
- WiFi on/off, Bluetooth settings

### 🔪 Process Kill & Recycle Bin

### 🤖 Gesture Reactions (Hindi+English)
| Event | Example Reaction |
|-------|-----------------|
| Hit/slap | "Ouch! Yaar dard hua, bhai!" |
| Multiple hits | "Bas kar legend! Kya problem hai bata!" |
| Light tap | "Bol champ, kya hua?" |
| Charger in | "Ahh bijli ka swad! Shukriya rockstar!" |
| Charger out | "Oye! Mera khana chheen liya, yaar!" |
| Battery 100% | "Full charge, hero! Charger nikaal de." |
| Battery 15% | "Arre captain! 15% bachi! Charger lagao!" |
| Battery 5% | "EMERGENCY bhai! Main mar raha hoon!" |
| CPU > 90% | "CPU jal raha hai! Kuch band kar, dost!" |
| Disk full | "Disk almost full, ace! Cleanup karo!" |
| WiFi lost | "Internet gaya, homie! Offline hoon!" |
| WiFi back | "Internet wapas, amigo! Back online!" |
| USB plug | "Naya device laga, genius!" |
| USB remove | "Device nikla. Safely eject kiya na?" |
| Past midnight | "Raat ke 2 baj rahe, bro! So ja!" |
| Long idle | "Bore ho raha hoon, paaji. Koi kaam de!" |

### 🎭 Personality (Hindi+English mix)
- Jokes in Hinglish
- Motivational quotes
- Coin flip, dice, random number
- Time-aware greetings
- Dynamic address: chief, legend, bhai, yaar, dost, paaji, hero, etc.

### 🚪 Exit
- "goodbye", "bye", "exit", "quit", "stop"
- Right-click tray → Exit

---

## Build .exe

```
python build.py
```
Output: `dist/VoiceAssistant.exe` — standalone, admin, no Python needed.
