# Baby Voice Assistant — Feature List

An AI-powered desktop voice assistant for Windows 10/11. It runs from the system
tray, listens for configured wake words, and routes spoken commands to local
desktop, browser, media, system, and utility capabilities through a governed
execution pipeline.

This document lists every feature, grounded in the actual registered
capabilities and runtime behavior.

---

## 1. Voice Interaction

- **Wake-word activation** — passive always-on listening for configurable wake
  words (default: "hey baby", "hey assistant", "okay baby"), with alias
  normalization for common mishearings (e.g. "hey bobby" → "hey baby").
- **Two-phase listening** — short passive window for the wake word, longer
  active window for the full command.
- **Command-with-wake-word** — a command spoken together with the wake word is
  captured in one turn ("hey baby, what time is it").
- **Sleep / wake lifecycle** — greets on wake, returns to sleep after each
  interaction, and can be put to sleep by voice ("sleep", "go to sleep",
  "goodbye", "stop listening").
- **Intent clarification** — ambiguous bare commands ("play", "open", "search")
  prompt a follow-up question instead of guessing.

### Speech Recognition (STT)
- **Online + offline STT** — Google Speech Recognition by default with an
  offline Sphinx fallback (configurable provider + fallback list).
- **Microphone resilience** — one-time ambient-noise calibration, persistent
  mic stream, automatic self-healing after failures, and throttled failure
  logging.

### Text-to-Speech (TTS)
- **High-quality neural voice** — Microsoft Edge neural TTS (default
  `en-IN-NeerjaNeural`), configurable.
- **Offline TTS fallback** — Windows SAPI5 voices when the network/neural
  voice is unavailable.
- **Queued, non-blocking speech** — threaded TTS queue with MP3 playback.

### Visual Feedback
- **Siri-like overlay** — a transparent, click-through animated overlay that
  reflects state (idle, listening, thinking, speaking, processing, error).
- **System tray app** — status tooltips, menu actions (sleep/wake toggle, open
  notes, open settings, open logs, diagnostics, about, exit).

---

## 2. Application & Window Control

### App launching (dynamic discovery)
- **`open_app`** — opens local applications by name.
- **Launch priority** — already-running (focuses the existing window) →
  predefined apps → Start Menu / Desktop shortcuts → Microsoft Store / UWP
  apps → known website → web search. Installed apps are always preferred over
  the browser.
- **Dynamic indexing** — indexes `.lnk` shortcuts from the machine and per-user
  Start Menu, the user Desktop, the Public Desktop, and OneDrive Desktop.
- **Microsoft Store / UWP discovery** — enumerates Store apps via
  `Get-StartApps` and launches them through `shell:AppsFolder` (apps with no
  `.lnk`).
- **Live re-indexing** — the app index refreshes on a TTL and on a lookup miss,
  so newly installed apps are found without restarting the assistant.
- **Fuzzy / alias matching** — exact → token-aware partial → fuzzy matching,
  plus friendly aliases ("code" → VS Code, "browser" → default browser).
- **`close_app`** — closes a running application cooperatively (by window).

### Window management
- `minimize_window`, `maximize_window`, `minimize_all`
- `close_window`, `switch_window` (Alt+Tab), `show_desktop`
- `snap_left`, `snap_right`, `fullscreen`

### Folders & navigation
- `open_folder` — quick folders (Downloads, Documents, Pictures, Desktop)
- `open_folder_cmd` — open an arbitrary folder by name

---

## 3. Media & Music

- **`play_media`** — "play &lt;song/artist/playlist&gt;" on Spotify or YouTube.
- **Spotify desktop control** — prefers the installed Spotify app, launches it
  if needed, and drives playback:
  - Tracks, artists, albums, playlists, and collections (liked songs,
    playlists, albums, artists, podcasts, queue).
  - Classifies requests ("play singer Arijit Singh", "play workout playlist",
    "play album Divide").
  - Autoplay assistance (UI-automation play button, visual button detection,
    keyboard fallbacks) when a selection does not start on its own.
  - Spotify Web player fallback when the desktop app is not installed.
- **YouTube playback** — resolves and opens the first matching video, or falls
  back to a YouTube search; supports "liked videos".
- **Media transport** — `media_toggle`, `media_pause`, `media_resume`,
  `media_next`, `media_prev` (state-aware: reports when nothing is playing).
- **Assistant-aware pausing** — background media is paused while the assistant
  listens and resumed afterward (unless the command itself is media-related).

---

## 4. System Control

### Power
- `shutdown`, `restart`, `cancel_shutdown` (High-risk; confirmation required)
- `sleep_system`, `hibernate_system`, `logoff_system`, `lock_screen`

### Volume & audio
- `toggle_mute`, `set_volume` (specific %), `volume_up`, `volume_down`
  (support spoken amounts like "by 20 percent"), `volume_max`

### Brightness
- `set_brightness` (specific %), `brightness_up`, `brightness_down`
  (via WMI; reports clearly when unsupported)

### Network
- `wifi_on`, `wifi_off` (via `netsh`), `bluetooth` (opens Bluetooth settings)

### Processes
- `kill_process` — close a process by name or PID (High-risk)
- `empty_recycle_bin`

### System information (spoken)
- `battery_status`, `system_status` (CPU/RAM), `disk_space`, `ip_address`,
  `system_uptime`

---

## 5. Productivity & Utilities

- **`set_timer`** — spoken-duration timers with an audible alert (bounded count
  and max duration).
- **Notes** — `take_note`, `read_notes` (recent notes), `clear_notes`.
- **`calculate`** — safe arithmetic via AST evaluation (no `eval`), word-to-
  operator mapping ("plus", "times", "divided by"), DoS-guarded exponents.
- **`screenshot`** — capture and save the screen.
- **Clipboard** — `copy`, `paste`.
- **Typing & keys** — `type_text`, `press_enter`, `press_escape`, and a
  named-`shortcut` catalog (save, undo, find, new tab, screenshot, etc.).

---

## 6. Web & Knowledge

- **`open_website`** — opens known sites from a built-in registry, exact
  domains (e.g. `example.com`), or a dynamic `www.<name>.com` guess.
- **`web_search`** — Google or YouTube search.
- **`web_browse`** — open a site or search a phrase.
- **`map_search`** — Google Maps search / directions.
- **`news_search`** — Google News search.
- **`translate_text`** — Google Translate.
- **`answer_knowledge`** — short spoken answers from Wikipedia for "what is",
  "who is", "tell me about", etc.

---

## 7. Personality

- `joke`, `intro`, `how_are_you`, `thanks`, `greet_time` (time-aware greeting),
  `capabilities` (describes what it can do), `motivate` (motivational quote),
  `coin` (flip), `dice` (roll), `rand_num` (random number).

---

## 8. Agentic Execution & Governance

Every command flows through a governed control plane:

- **Task planner** — decomposes compound commands ("open notepad and play
  music then what time is it") into ordered steps; conservative splitting keeps
  natural phrases intact ("search for cats and dogs" stays one command).
- **Capability registry** — each capability declares metadata (risk tier,
  required scope, parameters, verifier).
- **Policy engine** — blocks restricted command patterns, restricted hours, and
  enforces autonomy levels.
- **Risk gatekeeper (HITL)** — Medium/High-risk actions require spoken approval;
  negative phrases take precedence over positive ones.
- **Consent & authorization** — per-capability consent is requested and
  persisted; low-risk local actions feel instant.
- **Resource locks** — thread-safe locking prevents conflicting concurrent
  actions.
- **Dry-run mode** — route and plan a command without performing side effects.

### Outcome Verification (production-grade)
- **Explicit outcomes** — every action is classified **VERIFIED / FAILED /
  UNKNOWN / NOT_APPLICABLE**; an unobserved or unobservable result is never
  reported as verified.
- **Real state checks** — app launch (process running), volume read-back, mute
  state, brightness read-back, and media playback/track-change are verified
  against live Windows state with bounded, non-blocking polling.

### Safe Recovery
- Recovery runs **only on confirmed failures**, never on UNKNOWN.
- High-risk and non-idempotent operations (shutdown, restart, kill, empty
  recycle bin, Wi-Fi toggles, etc.) are never auto-retried or rolled back.
- Compensating (undo) actions only; a recovery is not reported as successful
  unless its effect holds.

### Telemetry & Audit
- **Audit log** — structured JSONL recording of decisions, usage, verification
  outcomes, and recovery, with sensitive-parameter redaction (configurable).
- **Metrics** — in-process per-capability counts, verification-outcome counts,
  and latency (count/avg/min/max).

---

## 9. Configuration & Operations

- **User settings** — `assistant_settings.json` overrides (wake words, voices,
  thresholds, STT provider/fallbacks, audit toggles, admin requirement,
  dry-run) with type validation; invalid values are ignored.
- **Remembered preferences** — e.g. default weather city (`set_default_weather_city`).
- **Startup robustness** — single-instance mutex, optional admin elevation,
  hidden console, DPI awareness, and early startup-error logging.
- **Typed command surface** — send commands through the real router without a
  microphone for safe testing (with optional `--execute`).
- **Runtime data** — logs (`assistant.log`, `audit.jsonl`), consent store,
  settings, and preferences under a persistent directory.

---

## 10. Platform

- **OS**: Windows 10 / 11.
- **Python**: 3.10–3.12 (SpeechRecognition uses `aifc`/`audioop`, removed in
  3.13).
- **Packaging**: builds to a single `VoiceAssistant.exe` via PyInstaller.
- **Launch modes**: silent tray, admin-elevated, and debug (terminal logs).

---

## Capability Reference (registered names)

| Domain | Capabilities |
| --- | --- |
| Time/Date | `tell_time`, `tell_day`, `tell_date` |
| Weather | `weather`, `set_default_weather_city` |
| Apps/Windows | `open_app`, `close_app`, `open_website`, `minimize_window`, `maximize_window`, `minimize_all`, `close_window`, `switch_window`, `show_desktop`, `snap_left`, `snap_right`, `fullscreen` |
| Folders | `open_folder`, `open_folder_cmd` |
| Media | `play_media`, `media_toggle`, `media_pause`, `media_resume`, `media_next`, `media_prev` |
| Volume | `toggle_mute`, `set_volume`, `volume_up`, `volume_down`, `volume_max` |
| Brightness | `set_brightness`, `brightness_up`, `brightness_down` |
| Power | `shutdown`, `restart`, `cancel_shutdown`, `sleep_system`, `hibernate_system`, `logoff_system`, `lock_screen` |
| Network | `wifi_on`, `wifi_off`, `bluetooth` |
| Processes | `kill_process`, `empty_recycle_bin` |
| System info | `battery_status`, `system_status`, `disk_space`, `ip_address`, `system_uptime` |
| Productivity | `set_timer`, `take_note`, `read_notes`, `clear_notes`, `calculate`, `screenshot`, `copy`, `paste`, `type_text`, `press_enter`, `press_escape`, `shortcut` |
| Web/Knowledge | `web_search`, `web_browse`, `map_search`, `news_search`, `translate_text`, `answer_knowledge`, `fallback` |
| Personality | `joke`, `intro`, `how_are_you`, `thanks`, `greet_time`, `capabilities`, `motivate`, `coin`, `dice`, `rand_num` |
