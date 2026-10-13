"""App launcher handler - launches local apps and dynamically indexes
Windows shortcuts (Start Menu + Desktop) and Microsoft Store / UWP apps.

Discovery is fully dynamic:
- ``.lnk`` shortcuts are indexed from the machine and per-user Start Menu as
  well as the user and public Desktop folders.
- Microsoft Store / UWP apps (which have no ``.lnk``) are discovered via
  PowerShell ``Get-StartApps`` and launched through ``shell:AppsFolder``.
- The index is refreshed on a TTL and, on a lookup miss, a bounded refresh is
  triggered so apps installed while Baby is running are found without a
  restart.
"""
import difflib
import os
import subprocess
import logging
import threading
import time
import psutil
import ctypes
from src.config.settings import APPS
from src.config.websites import WEBSITES

logger = logging.getLogger(__name__)

# name -> .lnk path (Start Menu + Desktop)
_shortcut_cache = {}
# name -> UWP Application User Model ID (AppID) for shell:AppsFolder launches
_uwp_cache = {}
_shortcut_lock = threading.RLock()
_shortcut_index_ready = threading.Event()

# Re-index staleness controls. The index is considered stale after
# ``_INDEX_TTL_SECONDS``; a lookup miss on a stale index triggers one bounded
# refresh so newly installed apps are discovered without a restart.
_INDEX_TTL_SECONDS = 300
_last_index_time = 0.0
_refresh_in_progress = threading.Lock()

# How long to allow the (potentially slow) PowerShell UWP enumeration to run.
_UWP_QUERY_TIMEOUT = 12

APP_ALIASES = {
    "browser": "default browser",
    "web browser": "default browser",
    "internet": "default browser",
    "visual studio code": "vs code",
    "code": "vs code",
    "windows terminal": "terminal",
    "explorer": "file explorer",
    "files": "file explorer",
    "file manager": "file explorer",
    "ms edge": "edge",
    "microsoft edge": "edge",
    "spotify app": "spotify",
    "keyboard": "on screen keyboard",
    "screen keyboard": "on screen keyboard",
    "virtual keyboard": "on screen keyboard",
    "onscreen keyboard": "on screen keyboard",
    "touch keyboard": "touch keyboard",
}

APP_FILLER_WORDS = {
    "app",
    "application",
    "desktop",
    "program",
    "software",
    "please",
    "the",
    "my",
}


def _shortcut_index_paths():
    """Return the directories scanned for ``.lnk`` shortcuts.

    Covers the machine-wide and per-user Start Menu plus the current user's
    Desktop and the all-users (public) Desktop, so Desktop-only shortcuts are
    discovered too.
    """
    candidates = [
        r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
        os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.path.expanduser("~"), "Desktop"),
        os.path.expandvars(r"%USERPROFILE%\Desktop"),
        os.path.expandvars(r"%PUBLIC%\Desktop"),
        os.path.expandvars(r"%ONEDRIVE%\Desktop"),
    ]
    seen = set()
    unique = []
    for path in candidates:
        if not path or "%" in path:
            continue
        norm = os.path.normcase(os.path.normpath(path))
        if norm in seen:
            continue
        seen.add(norm)
        unique.append(path)
    return unique


def _scan_shortcuts() -> dict:
    """Walk the shortcut directories and build a ``name -> path`` map."""
    cache = {}
    for base_path in _shortcut_index_paths():
        try:
            if not os.path.exists(base_path):
                continue
            for root, _dirs, files in os.walk(base_path):
                for file in files:
                    if file.lower().endswith(".lnk"):
                        name = os.path.splitext(file)[0].lower().strip()
                        if name:
                            # Prefer the first occurrence (Start Menu is scanned
                            # before Desktop), but do not overwrite an existing
                            # entry with a duplicate from another location.
                            cache.setdefault(name, os.path.join(root, file))
        except Exception:
            logger.debug("Shortcut scan failed for %s.", base_path, exc_info=True)
    return cache


def _scan_uwp_apps() -> dict:
    """Discover Microsoft Store / UWP apps via PowerShell ``Get-StartApps``.

    Returns a ``name -> AppID`` map. Store apps have no ``.lnk`` file, so this
    is the only reliable way to enumerate and launch them generically. Returns
    an empty dict on non-Windows systems or when PowerShell is unavailable.
    """
    if os.name != "nt":
        return {}

    # Emit one record per line as "Name|AppID"; AppIDs never contain '|'.
    script = (
        "Get-StartApps | ForEach-Object { "
        "\"$($_.Name)|$($_.AppID)\" }"
    )
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=_UWP_QUERY_TIMEOUT,
            creationflags=flags,
        )
    except Exception:
        logger.debug("UWP enumeration via PowerShell failed.", exc_info=True)
        return {}

    if result.returncode != 0:
        logger.debug("Get-StartApps returned %s: %s", result.returncode, (result.stderr or "").strip())
        return {}

    cache = {}
    for line in (result.stdout or "").splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        name, _, app_id = line.partition("|")
        name = name.strip().lower()
        app_id = app_id.strip()
        if name and app_id:
            cache.setdefault(name, app_id)
    return cache


def _refresh_index(force: bool = False) -> None:
    """Rebuild the shortcut and UWP caches.

    Thread-safe and non-reentrant: concurrent callers that find a refresh
    already in progress return immediately rather than piling up.
    """
    global _shortcut_cache, _uwp_cache, _last_index_time

    if not force and not _refresh_in_progress.acquire(blocking=False):
        return
    elif force:
        _refresh_in_progress.acquire()

    try:
        shortcuts = _scan_shortcuts()
        uwp = _scan_uwp_apps()
        with _shortcut_lock:
            _shortcut_cache = shortcuts
            # Keep any previously discovered UWP apps if a transient query
            # returned nothing, so we never regress available discovery.
            if uwp:
                _uwp_cache = uwp
            _last_index_time = time.time()
            _shortcut_index_ready.set()
        logger.info("Indexed %d shortcuts and %d Store/UWP apps.", len(shortcuts), len(_uwp_cache))
    finally:
        _refresh_in_progress.release()


def index_shortcuts():
    """Backward-compatible full index of shortcuts and UWP apps."""
    _refresh_index(force=True)


def _index_is_stale() -> bool:
    return (time.time() - _last_index_time) > _INDEX_TTL_SECONDS


def _ensure_shortcuts_indexed():
    """Ensure an initial index exists before the first lookup."""
    if _shortcut_index_ready.is_set():
        return
    _refresh_index(force=True)


def _maybe_refresh_on_miss():
    """Trigger one bounded refresh when a lookup misses and the index is stale.

    This is what lets a freshly installed app be found without restarting Baby:
    the first miss after the TTL expires rebuilds the index in the foreground
    (bounded by the UWP query timeout), then the caller retries the lookup.
    """
    if _index_is_stale():
        _refresh_index(force=False)


# Start indexing asynchronously on module load
threading.Thread(target=lambda: _refresh_index(force=True), daemon=True).start()


def _get_app_target(cmd: str) -> str:
    """Extracts target application name by stripping verb prefixes."""
    cmd_clean = cmd.lower().strip()
    # Handle "open to..." and standard action prefixes
    for prefix in ["open to ", "open ", "launch ", "start ", "run "]:
        if cmd_clean.startswith(prefix):
            return _normalize_app_target(cmd_clean[len(prefix):].strip())
    return _normalize_app_target(cmd_clean)


def _get_close_app_target(cmd: str) -> str:
    cmd_clean = (cmd or "").lower().strip()
    for prefix in [
        "close the ",
        "close ",
        "quit the ",
        "quit ",
        "exit the ",
        "exit ",
        "stop the ",
        "stop ",
    ]:
        if cmd_clean.startswith(prefix):
            return _normalize_app_target(cmd_clean[len(prefix):].strip())
    return _normalize_app_target(cmd_clean)


def _normalize_app_target(target: str) -> str:
    target = (target or "").lower().strip()
    target = target.replace(" on desktop", " ").replace(" locally", " ")
    words = [w for w in target.split() if w not in APP_FILLER_WORDS]
    normalized = " ".join(words).strip()
    return APP_ALIASES.get(normalized, normalized)


def _ensure_shortcuts_indexed():
    if _shortcut_index_ready.is_set():
        return
    index_shortcuts()


def find_app_shortcut(target: str, allow_partial: bool = True) -> str:
    """Finds a matching shortcut from the cache using exact or substring matching.

    On a miss, if the index is stale (TTL elapsed), one bounded refresh is
    triggered and the lookup is retried, so newly installed apps are found
    without restarting Baby.
    """
    if not target:
        return None
    _ensure_shortcuts_indexed()
    target_lower = target.lower().strip()

    result = _match_shortcut(target_lower, allow_partial)
    if result is not None:
        return result

    # Miss: refresh if stale, then retry once.
    _maybe_refresh_on_miss()
    return _match_shortcut(target_lower, allow_partial)


def _match_shortcut(target_lower: str, allow_partial: bool):
    with _shortcut_lock:
        cache = dict(_shortcut_cache)

    if target_lower in cache:
        return cache[target_lower]

    if allow_partial:
        for name, path in cache.items():
            if _shortcut_name_matches(target_lower, name):
                return path

    matches = difflib.get_close_matches(target_lower, cache.keys(), n=1, cutoff=0.78)
    if matches:
        return cache[matches[0]]
    return None


def find_uwp_app(target: str, allow_partial: bool = True):
    """Resolve a Microsoft Store / UWP app to ``(display_name, AppID)``.

    Uses the dynamically discovered UWP cache. Matching mirrors shortcut
    matching: exact -> token-aware partial -> fuzzy. Returns ``(None, None)``
    when no confident match exists. Refreshes on a stale miss so newly
    installed Store apps are discoverable without a restart.
    """
    if not target:
        return None, None
    _ensure_shortcuts_indexed()
    target_lower = target.lower().strip()

    match = _match_uwp(target_lower, allow_partial)
    if match != (None, None):
        return match

    _maybe_refresh_on_miss()
    return _match_uwp(target_lower, allow_partial)


def _match_uwp(target_lower: str, allow_partial: bool):
    with _shortcut_lock:
        cache = dict(_uwp_cache)
    if not cache:
        return None, None

    if target_lower in cache:
        return target_lower, cache[target_lower]

    if allow_partial:
        for name, app_id in cache.items():
            if _shortcut_name_matches(target_lower, name):
                return name, app_id

    matches = difflib.get_close_matches(target_lower, cache.keys(), n=1, cutoff=0.82)
    if matches:
        name = matches[0]
        return name, cache[name]
    return None, None


def _launch_uwp_app(app_id: str) -> bool:
    """Launch a UWP / Store app by its AppID through the shell AppsFolder."""
    if not app_id or os.name != "nt":
        return False
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        subprocess.Popen(
            ["explorer.exe", f"shell:AppsFolder\\{app_id}"],
            creationflags=flags,
        )
        return True
    except Exception:
        logger.exception("UWP launch failed for AppID: %s", app_id)
        return False


def _shortcut_name_matches(target: str, shortcut_name: str) -> bool:
    """Token-aware partial match for shortcut names."""
    if len(target) < 3:
        return False

    target_words = target.split()
    shortcut_words = shortcut_name.split()
    if target_words and all(word in shortcut_words for word in target_words):
        return True
    if shortcut_words and all(word in target_words for word in shortcut_words):
        return True
    return False


def _predefined_app_match(target: str):
    target_lower = _normalize_app_target(target)
    if target_lower in APPS:
        return target_lower, os.path.expandvars(APPS[target_lower])

    matches = difflib.get_close_matches(target_lower, APPS.keys(), n=1, cutoff=0.88)
    if matches:
        name = matches[0]
        return name, os.path.expandvars(APPS[name])
    return None, None


def _command_to_process_names(resolved_path: str) -> list:
    if not resolved_path:
        return []
    base = resolved_path.split(" --", 1)[0].strip().strip('"')
    if base.startswith("start "):
        protocol = base[6:].strip().rstrip(":").lower()
        if protocol:
            return [protocol]
        return []
    filename = os.path.basename(base).lower()
    if filename.endswith(".exe"):
        filename = filename[:-4]
    return [filename] if filename else []


def _candidate_process_names(target: str) -> set:
    target = _normalize_app_target(target)
    name, resolved = _predefined_app_match(target)
    candidates = set(_command_to_process_names(resolved))

    shortcut_path = find_app_shortcut(target)
    if shortcut_path:
        shortcut_name = os.path.splitext(os.path.basename(shortcut_path))[0].lower().strip()
        if shortcut_name:
            candidates.add(shortcut_name)

    # Best-effort process hint for Store/UWP apps. UWP AppIDs look like
    # "PackageFamilyName!AppId"; the leading package token (before the first
    # '_' or '.') is a reasonable guess for the hosting process base name.
    _uwp_name, uwp_id = find_uwp_app(target)
    if uwp_id:
        package = uwp_id.split("!", 1)[0]
        token = package.split("_", 1)[0]
        token = token.split(".")[-1].lower().strip()
        if token:
            candidates.add(token)

    target_lower = (target or "").lower().strip()
    if target_lower:
        candidates.add(target_lower)
    return {candidate for candidate in candidates if candidate}


def _launch_resolved_app(resolved: str) -> bool:
    """Launches a trusted configured app without passing voice text to a shell."""
    if not resolved:
        return False

    if resolved == "__default_browser__":
        return _launch_default_browser()

    resolved = resolved.strip()
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0

    if resolved.startswith("start "):
        target = resolved[6:].strip()
        try:
            if target.startswith("ms-") or target.endswith(":") or ":" in target:
                os.startfile(target)
            else:
                subprocess.Popen([target], creationflags=flags)
            return True
        except Exception:
            logger.exception("Protocol/system launch failed for: %s", target)
            return False

    if os.path.exists(resolved):
        executable = resolved
        args = []
    else:
        exe_index = resolved.lower().find(".exe")
        if exe_index >= 0:
            executable = resolved[:exe_index + 4].strip().strip('"')
            args = resolved[exe_index + 4:].strip().split()
        else:
            parts = resolved.split()
            executable = parts[0].strip('"')
            args = parts[1:]
    if os.path.exists(executable) or ("\\" not in executable and executable.lower().endswith(".exe")):
        try:
            if "\\" not in executable and not args:
                os.startfile(executable)
            else:
                subprocess.Popen([executable, *args], creationflags=flags)
            return True
        except Exception:
            logger.exception("Executable launch failed for: %s", resolved)
            return False

    try:
        os.startfile(resolved)
        return True
    except Exception:
        logger.exception("Shell association launch failed for: %s", resolved)
        return False


def _launch_default_browser() -> bool:
    try:
        os.startfile("https://www.google.com")
        return True
    except Exception:
        try:
            import webbrowser
            return webbrowser.open("https://www.google.com")
        except Exception:
            logger.exception("Failed to launch default browser.")
            return False


def _focus_running_app(candidates: set) -> bool:
    if os.name != "nt" or not candidates:
        return False

    user32 = ctypes.windll.user32
    matches = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_windows_proc(hwnd, lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True

            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return True

            proc = psutil.Process(pid.value)
            proc_name = (proc.name() or "").lower()
            proc_base = proc_name[:-4] if proc_name.endswith(".exe") else proc_name
            if proc_base in candidates:
                matches.append(hwnd)
                return False
        except Exception:
            return True
        return True

    try:
        user32.EnumWindows(enum_windows_proc, 0)
        if not matches:
            return False

        hwnd = matches[0]
        SW_RESTORE = 9
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        logger.exception("Failed to focus running application window.")
        return False


def is_app_running(target: str) -> bool:
    target = _normalize_app_target(target)
    if target == "default browser":
        return False
    candidates = _candidate_process_names(target)

    try:
        for proc in psutil.process_iter(["name"]):
            proc_name = (proc.info.get("name") or "").lower()
            proc_base = proc_name[:-4] if proc_name.endswith(".exe") else proc_name
            if proc_base in candidates:
                return True
    except Exception:
        logger.exception("Failed while checking running app state for target: %s", target)
    return False


def focus_app_if_running(target: str) -> bool:
    target = _normalize_app_target(target)
    candidates = _candidate_process_names(target)

    return _focus_running_app(candidates)


def is_known_app(target: str) -> bool:
    if not target:
        return False
    target = _normalize_app_target(target)
    if target == "default browser":
        return True
    name, resolved = _predefined_app_match(target)
    if name:
        is_system = resolved.endswith(".exe") and "\\" not in resolved
        is_protocol = resolved.startswith("start ")
        if is_system or is_protocol or os.path.exists(resolved):
            return True
    if target in WEBSITES:
        return find_app_shortcut(target, allow_partial=False) is not None
    if find_app_shortcut(target) is not None:
        return True
    # Microsoft Store / UWP app discovered dynamically.
    _name, app_id = find_uwp_app(target)
    return app_id is not None


def handle_app(speech, cmd: str) -> bool:
    """Attempts to open the app locally. Returns True on success, False to trigger fallback."""
    target = _get_app_target(cmd)
    if not target:
        return False

    if target == "default browser":
        if _launch_default_browser():
            if speech:
                speech.speak("Opening your browser.")
            return True
        return False

    if is_app_running(target):
        logger.info("App already running for target: %s", target)
        focus_app_if_running(target)
        return True

    # 1. Check Predefined APPS first
    name, resolved = _predefined_app_match(target)
    if name:
        is_system = resolved.endswith(".exe") and "\\" not in resolved
        is_protocol = resolved.startswith("start ")

        # Only launch if it is a protocol/system executable or the file actually exists
        if is_system or is_protocol or os.path.exists(resolved):
            try:
                if _launch_resolved_app(resolved):
                    if speech:
                        speech.speak(f"Opening {name}.")
                    return True
            except Exception:
                logger.exception("Predefined app launch failed for %s.", name)

    if target in WEBSITES:
        shortcut_path = find_app_shortcut(target, allow_partial=False)
        if not shortcut_path:
            return False
    else:
        shortcut_path = find_app_shortcut(target)

    # 2. Search Windows Start Menu / Desktop shortcuts dynamically
    if shortcut_path:
        try:
            os.startfile(shortcut_path)
            app_display_name = os.path.splitext(os.path.basename(shortcut_path))[0]
            if speech:
                speech.speak(f"Opening {app_display_name}.")
            return True
        except Exception as e:
            logger.error(f"Shortcut launch failed for {shortcut_path}: {e}")

    # 3. Microsoft Store / UWP apps (no .lnk; discovered via shell:AppsFolder).
    #    Skipped for website-named targets to avoid hijacking a web intent.
    if target not in WEBSITES:
        uwp_name, uwp_id = find_uwp_app(target)
        if uwp_id and _launch_uwp_app(uwp_id):
            if speech:
                speech.speak(f"Opening {uwp_name}.")
            return True

    # Not found locally
    return False


def _close_running_app_windows(candidates: set) -> int:
    if os.name != "nt" or not candidates:
        return 0

    user32 = ctypes.windll.user32
    WM_CLOSE = 0x0010
    closed = 0

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_windows_proc(hwnd, lparam):
        nonlocal closed
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True

            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return True

            proc = psutil.Process(pid.value)
            proc_name = (proc.name() or "").lower()
            proc_base = proc_name[:-4] if proc_name.endswith(".exe") else proc_name
            if proc_base in candidates:
                user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                closed += 1
        except Exception:
            logger.debug("Failed while closing app window.", exc_info=True)
        return True

    try:
        user32.EnumWindows(enum_windows_proc, 0)
        return closed
    except Exception:
        logger.exception("Failed to enumerate windows for app close.")
        return 0


def close_app(speech, cmd: str) -> bool:
    target = _get_close_app_target(cmd)
    if not target:
        return False
    if target in {"this", "current", "window"}:
        return False

    candidates = _candidate_process_names(target)
    if not candidates:
        return False
    if not is_app_running(target):
        if speech:
            speech.speak(f"{target} is not running.")
        return True

    closed = _close_running_app_windows(candidates)
    if closed:
        if speech:
            speech.speak(f"Closing {target}.")
        return True

    if speech:
        speech.speak(f"I couldn't close {target}.")
    return False
