# Voice Assistant (Baby)

AI-powered desktop voice assistant for Windows 10/11. It runs from the system tray, listens for configured wake words, and routes spoken commands to local desktop, browser, media, system, and utility capabilities.

## Setup And Run

```bat
setup.bat          # one-time install
run.bat            # launch silently with tray
run_admin.bat      # launch silently with admin elevation
run_debug.bat      # debug mode with terminal logs
```

## Current Architecture

```text
Voice-Assistant/
|-- main.py                         # Process setup, elevation, singleton, tray startup
|-- build.py                        # PyInstaller build script
|-- requirements.txt
|-- pyproject.toml                  # Ruff configuration
|-- test_*.py                       # Unit tests
`-- src/
    |-- config/                     # Runtime settings and website/app registries
    |-- voice/audio/                # Assistant loop, speech recognition, TTS, gestures
    |-- execution/router/           # Capability registry, planner bridge, policy, gatekeeper
    |-- execution/capabilities/     # App, browser, system, automation, knowledge, personality actions
    |-- execution/verification/     # Best-effort outcome verification
    |-- execution/recovery/         # Rollback hooks for failed actions
    |-- system/permissions/         # Consent and resource locks
    |-- cognition/                  # Context, planner, conversation vocabulary
    |-- media/                      # Media session controller and music resolution
    |-- telemetry/                  # Runtime logging and audit events
    |-- ui/                         # Tray and visual overlay
    `-- assets/                     # Icons and logo generation
```

## Command Flow

1. `main.py` sets up logging, admin elevation, and single-instance protection.
2. `TrayApp` starts the assistant loop on a worker thread.
3. `Assistant` listens passively for wake words, then actively for a command.
4. `CommandRouter` splits/plans the command and executes registered capabilities through policy, authorization, gatekeeper, lock, verification, audit, and recovery steps.
5. Capability handlers perform concrete actions such as launching apps, opening web pages, controlling media, taking notes, changing volume, and answering knowledge queries.

## Logs And Runtime Data

Runtime data is stored under `PERSIST_DIR` from `src/config/settings.py`:

- Source checkout: the repository root.
- Frozen executable: `%APPDATA%\BabyVoiceAssistant`.

The main logs are:

- `logs/assistant.log`
- `logs/startup_error.log`
- `logs/audit.jsonl`
- `logs/consent_store.json`

These files are runtime artifacts and are recreated as needed.

## Test And Lint

```bat
venv\Scripts\python.exe -m pytest -q
venv\Scripts\python.exe -m ruff check .
```

## Build

```bat
python build.py
```

Output: `dist/VoiceAssistant.exe`.
