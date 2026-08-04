import logging
import webbrowser
import random
import requests
import re
import os
import subprocess
import threading
import time
import psutil
from urllib.parse import quote_plus, urlencode
from src.config.websites import WEBSITES
from src.media.media_session import get_media_controller
from src.media.resolver.music_resolver import MusicResolver
from src.media.resolver.spotify_query import (
    SPOTIFY_COLLECTIONS,
    classify_spotify_request,
    clean_spotify_query,
    spotify_search_uri,
    spotify_web_url_from_uri,
)

_LAST_PLAYED_SPOTIFY_TARGET = None
SPOTIFY_PROCESSES = {"spotify", "spotifylauncher"}
logger = logging.getLogger(__name__)


def _invoke_or_click(control) -> bool:
    try:
        control.invoke()
        return True
    except Exception:
        try:
            control.click_input()
            return True
        except Exception:
            logger.debug("UI Automation control activation failed.", exc_info=True)
            return False


def _find_spotify_play_button_in_image(image):
    width, height = image.size
    pixels = image.load()
    points = []
    for y in range(0, height, 3):
        for x in range(0, width, 3):
            r, g, b = pixels[x, y][:3]
            if g >= 145 and 15 <= r <= 90 and 40 <= b <= 120 and g - r >= 70 and g - b >= 45:
                points.append((x, y))

    if len(points) < 12:
        return None

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    left, right = min(xs), max(xs)
    top, bottom = min(ys), max(ys)
    if right - left > 160 or bottom - top > 160:
        return None
    return ((left + right) // 2, (top + bottom) // 2)


def _click_spotify_visual_play_button(hwnd) -> bool:
    try:
        import ctypes
        import ctypes.wintypes
        import pyautogui

        rect = ctypes.wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False

        width = max(0, rect.right - rect.left)
        height = max(0, rect.bottom - rect.top)
        if width < 200 or height < 200:
            return False

        image = pyautogui.screenshot(region=(rect.left, rect.top, width, height))
        point = _find_spotify_play_button_in_image(image)
        if not point:
            return False

        x, y = rect.left + point[0], rect.top + point[1]
        logger.info("Clicking Spotify visual play button at %s,%s.", x, y)
        pyautogui.click(x, y)
        return True
    except Exception:
        logger.debug("Spotify visual play button detection failed.", exc_info=True)
        return False


def _double_click_spotify_primary_result(hwnd) -> bool:
    try:
        import ctypes
        import ctypes.wintypes
        import pyautogui

        rect = ctypes.wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False

        width = max(0, rect.right - rect.left)
        height = max(0, rect.bottom - rect.top)
        if width < 500 or height < 500:
            return False

        x = rect.left + int(width * 0.16)
        y = rect.top + int(height * 0.66)
        logger.info("Double-clicking Spotify primary result row at %s,%s.", x, y)
        pyautogui.doubleClick(x, y)
        return True
    except Exception:
        logger.debug("Spotify primary result double-click failed.", exc_info=True)
        return False


def find_spotify_exe() -> str:
    """Finds Spotify desktop client executable path in common Windows installation paths."""
    paths = [
        os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\Spotify.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Spotify\Spotify.exe"),
        os.path.expandvars(r"%PROGRAMFILES(x86)%\Spotify\Spotify.exe")
    ]
    for p in paths:
        if os.path.exists(p):
            return p
    return None


def is_spotify_running() -> bool:
    """Checks if Spotify process is currently running."""
    for proc in psutil.process_iter(['name']):
        try:
            if proc.info['name'] and proc.info['name'].lower() in ["spotify.exe", "spotifylauncher.exe"]:
                return True
        except Exception:
            logger.debug("Failed to inspect process while checking Spotify state.", exc_info=True)
    return False


def ensure_spotify_launched() -> bool:
    """Launches Spotify desktop app if it is not already running.
    Returns True only when this call launched Spotify."""
    if is_spotify_running():
        return False
    
    spotify_path = find_spotify_exe()
    if spotify_path:
        try:
            subprocess.Popen(spotify_path)
            return True
        except Exception:
            logger.exception("Failed to launch Spotify executable: %s", spotify_path)
            
    # Try shortcut lookup from app launcher capability
    try:
        from src.execution.capabilities.apps import find_app_shortcut
        shortcut_path = find_app_shortcut("spotify")
        if shortcut_path:
            os.startfile(shortcut_path)
            return True
    except Exception:
        logger.exception("Failed to locate or launch Spotify shortcut.")

    # Try protocol activation
    try:
        os.startfile("spotify:")
        return True
    except Exception:
        logger.exception("Failed to launch Spotify protocol.")
        
    return False


def trigger_playback():
    """Simulates a media key press to automatically trigger playback in Spotify."""
    time.sleep(2.5)
    get_media_controller().toggle_play_pause()


def _spotify_is_audible() -> bool:
    active_src = get_media_controller().get_active_media_source()
    return bool(active_src and active_src.get("process") in SPOTIFY_PROCESSES)


def _spotify_phrase(is_running: bool, open_phrase: str, active_phrase: str) -> str:
    return active_phrase if is_running else open_phrase


def _speak_spotify_state(speech, is_running: bool, text: str):
    if speech and not is_running and text:
        speech.speak(text)


def _clean_spotify_query(query: str) -> str:
    return clean_spotify_query(query)


def _extract_spotify_request(query: str):
    return classify_spotify_request(query)


def _spotify_search_uri(kind: str, term: str) -> str:
    return spotify_search_uri(kind, term)


def handle_website(speech, cmd: str) -> bool:
    cmd_clean = cmd.lower().strip()
    explicit_open = False
    for prefix in ["open to ", "open ", "launch ", "start ", "run ", "go to ", "visit "]:
        if cmd_clean.startswith(prefix):
            cmd_clean = cmd_clean[len(prefix):].strip()
            explicit_open = True
            break

    # 1. Match from registered websites (supporting substring searches like telegram/whatsapp)
    for name, url in WEBSITES.items():
        if name == cmd_clean or cmd_clean == name or name in cmd_clean or cmd_clean in name:
            webbrowser.open(url)
            speech.speak(f"Opening {name} on the web.")
            return True

    # 2. Match exact domain formats (e.g., gitlab.com, yahoo.co.uk)
    if "." in cmd_clean and " " not in cmd_clean:
        url = cmd_clean if cmd_clean.startswith("http") else f"https://{cmd_clean}"
        webbrowser.open(url)
        speech.speak(f"Opening {cmd_clean}.")
        return True

    # 3. Dynamic fallback: try opening www.[target].com
    if explicit_open and " " not in cmd_clean and cmd_clean.isalnum():
        webbrowser.open(f"https://www.{cmd_clean}.com")
        speech.speak(f"Opening {cmd_clean} on the web.")
        return True

    return False


def _get_first_youtube_video(query: str) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    url = f"https://www.youtube.com/results?{urlencode({'search_query': query})}"
    try:
        r = requests.get(url, headers=headers, timeout=5)
        matches = re.findall(r'"videoId"\s*:\s*"([^"]+)"', r.text)
        if matches:
            return matches[0]
    except Exception:
        pass
    return None


def _get_first_spotify_track(query: str) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    url = f"https://search.yahoo.com/search?q={quote_plus('site:open.spotify.com/track ' + query)}"
    try:
        r = requests.get(url, headers=headers, timeout=5)
        # Search URL-encoded matches first
        matches_enc = re.findall(r'open\.spotify\.com%2Ftrack%2F([a-zA-Z0-9_-]+)', r.text, re.IGNORECASE)
        # Plain text matches second
        matches_raw = re.findall(r'open\.spotify\.com/track/([a-zA-Z0-9_-]+)', r.text)
        all_matches = matches_enc + matches_raw
        if all_matches:
            return f"spotify:track:{all_matches[0]}"
    except Exception:
        pass
    return None


def _prepare_spotify_uri(uri: str) -> str:
    """Appends :play to collections, playlists, albums, and artists to force auto-play."""
    if uri.startswith("spotify:") and not uri.endswith(":play"):
        # Do not append :play to tracks, search URIs, or internal queue URIs
        if not any(k in uri for k in [":track:", ":search:", ":internal:"]):
            return uri + ":play"
    return uri


def _open_spotify_uri(uri: str, spotify_installed: bool):
    """Launches custom spotify URI using native Windows shell execute if installed, or web fallback."""
    uri = _prepare_spotify_uri(uri)
    if spotify_installed:
        try:
            os.startfile(uri)
            return
        except Exception:
            logger.exception("Failed to open Spotify URI through shell: %s", uri)
            
    # Fallback to web link if not installed or shell launch fails
    if uri.startswith("spotify:"):
        if uri.endswith(":play"):
            uri = uri[:-5]
        webbrowser.open(spotify_web_url_from_uri(uri))
    else:
        webbrowser.open(uri)
def _send_keys_to_hwnd(hwnd, keys):
    try:
        import ctypes
        import time
        import pyautogui
        GetForegroundWindow = ctypes.windll.user32.GetForegroundWindow
        SetForegroundWindow = ctypes.windll.user32.SetForegroundWindow
        keybd_event = ctypes.windll.user32.keybd_event
        
        # Virtual Key Codes mapping
        vk_map = {
            'tab': 0x09,
            'enter': 0x0D,
            'space': 0x20
        }
        
        prev_hwnd = GetForegroundWindow()
        if prev_hwnd != hwnd:
            # Alt key release trick to bypass Windows SetForegroundWindow lock
            keybd_event(0x12, 0, 0, 0)
            keybd_event(0x12, 0, 0x02, 0)
            SetForegroundWindow(hwnd)
            time.sleep(0.35)

        try:
            pyautogui.press(keys)
        except Exception:
            for k in keys:
                vk = vk_map.get(k.lower())
                if vk:
                    keybd_event(vk, 0, 0, 0)
                    time.sleep(0.06)
                    keybd_event(vk, 0, 0x02, 0)
                    time.sleep(0.12)

        if prev_hwnd != hwnd:
            SetForegroundWindow(prev_hwnd)
    except Exception as e:
        logger.exception("Failed to send native keys to window: %s", e)


def _click_spotify_play_button(label: str = "") -> bool:
    try:
        from pywinauto import Desktop

        desktop = Desktop(backend="uia")
        windows = desktop.windows(title_re=".*Spotify.*", visible_only=True)
        play_buttons = []
        for window in windows:
            for button in window.descendants(control_type="Button"):
                name = (button.window_text() or "").strip()
                name_lower = name.lower()
                if "play" in name_lower and "pause" not in name_lower:
                    score = 2 if label and label.lower() in name_lower else 1
                    play_buttons.append((score, button, name))

        if not play_buttons:
            return False

        play_buttons.sort(key=lambda item: item[0], reverse=True)
        _, button, name = play_buttons[0]
        logger.info("Activating Spotify play button via UI Automation: %s", name or "<unnamed>")
        return _invoke_or_click(button)
    except ImportError:
        logger.debug("pywinauto is unavailable; falling back to keyboard autoplay.")
        return False
    except Exception:
        logger.exception("Failed to click Spotify play button via UI Automation.")
        return False


def _dismiss_spotify_dialogs() -> int:
    try:
        from pywinauto import Desktop

        dismissed = 0
        for window in Desktop(backend="uia").windows(title_re=".*Spotify.*", visible_only=True):
            class_name = (window.class_name() or "").lower()
            if "#32770" not in class_name:
                continue
            for button in window.descendants(control_type="Button"):
                if (button.window_text() or "").strip().lower() == "ok":
                    if _invoke_or_click(button):
                        dismissed += 1
                    break
        if dismissed:
            logger.info("Dismissed %s Spotify dialog(s) before autoplay.", dismissed)
        return dismissed
    except ImportError:
        return 0
    except Exception:
        logger.exception("Failed while dismissing Spotify dialogs.")
        return 0


def _play_target_via_focus(max_wait: float = 15.0, force_attempt: bool = False, label: str = ""):
    """Background helper to bring Spotify to focus, trigger play command, and verify audio starts."""
    try:
        import ctypes
        import psutil
        import time
        
        EnumWindows = ctypes.windll.user32.EnumWindows
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
        GetWindowThreadProcessId = ctypes.windll.user32.GetWindowThreadProcessId
        IsWindowVisible = ctypes.windll.user32.IsWindowVisible
        GetWindowTextLengthW = ctypes.windll.user32.GetWindowTextLengthW
        ShowWindow = ctypes.windll.user32.ShowWindow
        
        start_time = time.time()
        success = False
        was_audible_at_start = _spotify_is_audible()
        logger.info("Autoplay background thread started.")
        
        while time.time() - start_time < max_wait:
            # 1. Find the Spotify window handle
            spotify_hwnds = []
            def foreach_window(hwnd, lParam):
                if IsWindowVisible(hwnd) and GetWindowTextLengthW(hwnd) > 0:
                    pid = ctypes.c_ulong()
                    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    try:
                        proc = psutil.Process(pid.value)
                        name = proc.name().lower()
                        if name in ["spotify.exe", "spotifylauncher.exe"]:
                            class_buff = ctypes.create_unicode_buffer(256)
                            ctypes.windll.user32.GetClassNameW(hwnd, class_buff, 256)
                            class_name = class_buff.value
                            title_len = GetWindowTextLengthW(hwnd)
                            if (
                                "widget" in class_name.lower()
                                or "spotify" in class_name.lower()
                                or title_len > 0
                            ):
                                spotify_hwnds.append(hwnd)
                    except Exception:
                        pass
                return True
                
            EnumWindows(EnumWindowsProc(foreach_window), 0)
            
            if spotify_hwnds:
                spotify_hwnd = spotify_hwnds[0]
                logger.info("Found Spotify window: %s. Verifying playback...", spotify_hwnd)
                _dismiss_spotify_dialogs()
                
                # Check if audio is already playing
                active_src = get_media_controller().get_active_media_source()
                if not force_attempt and active_src and active_src.get("process") in SPOTIFY_PROCESSES:
                    logger.info("Spotify is already playing audio. Autoplay success!")
                    success = True
                    break
                    
                # Restore window (9 = SW_RESTORE)
                try:
                    ShowWindow(spotify_hwnd, 9)
                    time.sleep(0.8)
                except Exception:
                    pass

                if (
                    _click_spotify_play_button(label)
                    or _click_spotify_visual_play_button(spotify_hwnd)
                    or _double_click_spotify_primary_result(spotify_hwnd)
                ):
                    time.sleep(1.5)
                    active_src = get_media_controller().get_active_media_source()
                    if active_src and active_src.get("process") in SPOTIFY_PROCESSES:
                        logger.info("Autoplay success after UI Automation play button.")
                        success = True
                        break
                    
                key_sequences = [("Enter", ["enter"]), ("Tab + Enter", ["tab", "enter"])]
                if not was_audible_at_start:
                    key_sequences.append(("Space", ["space"]))
                for sequence_name, keys in key_sequences:
                    logger.info("Sending Spotify %s fallback.", sequence_name)
                    _send_keys_to_hwnd(spotify_hwnd, keys)
                    time.sleep(1.5)
                    active_src = get_media_controller().get_active_media_source()
                    if active_src and active_src.get("process") in SPOTIFY_PROCESSES:
                        logger.info("Autoplay success after %s fallback!", sequence_name)
                        success = True
                        break

                if success:
                    break

                active_src = get_media_controller().get_active_media_source()
                if not was_audible_at_start and not active_src and get_media_controller().toggle_play_pause():
                    time.sleep(1.5)
                    active_src = get_media_controller().get_active_media_source()
                    if active_src and active_src.get("process") in SPOTIFY_PROCESSES:
                        logger.info("Autoplay success after media-key fallback!")
                        success = True
                        break
            else:
                logger.info("Spotify window not found yet. Retrying...")
                
            time.sleep(1.0)
            
        if not success:
            logger.warning("Autoplay background thread timed out without starting audio.")
            
    except Exception as e:
        logger.exception("Autoplay background thread crashed: %s", e)


def _start_spotify_autoplay_monitor(label: str, force_attempt: bool = False):
    """Start playback after navigation without blocking the next voice turn."""
    def worker():
        try:
            if not force_attempt and _spotify_is_audible():
                logger.info("Spotify playback already audible for %s.", label)
                return
            _play_target_via_focus(max_wait=10.0, force_attempt=force_attempt, label=label)
        except Exception:
            logger.exception("Spotify autoplay monitor failed for %s.", label)

    threading.Thread(target=worker, daemon=True).start()


def _play_spotify_collection(speech, uri: str, label: str, spotify_installed: bool):
    _open_spotify_uri(uri, spotify_installed)
    if spotify_installed:
        speech.speak(f"Playing {label} on Spotify.")
        _start_spotify_autoplay_monitor(label, force_attempt=True)
    else:
        speech.speak(f"Opening {label} on Spotify Web player. Press play if it doesn't start.")


def _play_spotify_resolved_item(speech, kind: str, term: str, spotify_installed: bool):
    uri = MusicResolver.resolve(term or "") if kind == "track" else MusicResolver.resolve_item(kind, term or "")
    _open_spotify_uri(uri, spotify_installed)
    label = term or kind
    if spotify_installed:
        verb = "Playing" if kind == "track" else "Starting"
        speech.speak(f"{verb} {label} on Spotify.")
        if kind != "track" or uri.startswith("spotify:search:"):
            _start_spotify_autoplay_monitor(f"{kind} {label}", force_attempt=True)
    else:
        speech.speak(f"Opening {label} on Spotify Web player. Press play if it doesn't start.")


def play(speech, cmd: str):
    cmd_lower = cmd.lower().strip()
    
    # Determine platform
    is_spotify = "spotify" in cmd_lower
    # Suffixes to strip (order matters: longer ones first)
    suffixes = [
        " on spotify", " spotify",
        " on youtube", " youtube",
        " on yt", " yt",
        " for me", " please"
    ]
    
    q = cmd_lower
    changed = True
    while changed:
        changed = False
        for s in suffixes:
            if q.endswith(s):
                q = q[:-len(s)].strip()
                changed = True
                break
                
    # Prefixes to strip
    prefixes = [
        "play ", "put on ", "start ", "open ", "run "
    ]
    changed = True
    while changed:
        changed = False
        for p in prefixes:
            if q.startswith(p):
                q = q[len(p):].strip()
                changed = True
                break

    # If the query becomes just a generic noun, empty it so it triggers trending/default
    if q in ["song", "music", "video", "track", "something"]:
        q = ""
    is_spotify_target = is_spotify or (q in ["liked song", "liked songs", "my liked song", "my liked songs", "liked"])
    if is_spotify_target:
        global _LAST_PLAYED_SPOTIFY_TARGET
        q = clean_spotify_query(q)
        if not q and q == _LAST_PLAYED_SPOTIFY_TARGET and is_spotify_running():
            get_media_controller().toggle_play_pause()
            _speak_spotify_state(speech, True, f"Resuming your {q or 'music'} on Spotify.")
            return
            
        _LAST_PLAYED_SPOTIFY_TARGET = q
        spotify_path = find_spotify_exe()
        has_shortcut = False
        try:
            from src.execution.capabilities.apps import find_app_shortcut
            has_shortcut = find_app_shortcut("spotify") is not None
        except Exception:
            pass
        spotify_installed = (spotify_path is not None) or is_spotify_running() or has_shortcut
        
        # Ensure Spotify is launched first
        launched_now = False
        if spotify_installed:
            launched_now = ensure_spotify_launched()

        is_container = False
        autoplay_monitor_started = False

        if not q or q in ["spotify"]:
            _open_spotify_uri("spotify:", spotify_installed)
            if spotify_installed:
                speech.speak("Opening Spotify.")
                if launched_now:
                    trigger_playback()
            else:
                speech.speak("Opening Spotify Web player.")
        elif q in SPOTIFY_COLLECTIONS:
            is_container = True
            uri, label = SPOTIFY_COLLECTIONS[q]
            _play_spotify_collection(speech, uri, label, spotify_installed)
            autoplay_monitor_started = spotify_installed
        elif q in ["queue", "my queue", "playback queue"]:
            _open_spotify_uri("spotify:internal:queue", spotify_installed)
            if spotify_installed:
                speech.speak("Opening your queue on Spotify.")
            else:
                speech.speak("Opening your queue on Spotify Web player.")
        else:
            kind, term = _extract_spotify_request(q)
            if kind == "collection":
                is_container = True
                uri, label = SPOTIFY_COLLECTIONS[term]
                _play_spotify_collection(speech, uri, label, spotify_installed)
                autoplay_monitor_started = spotify_installed
            elif kind in {"track", "artist", "album", "playlist"}:
                is_container = kind != "track"
                _play_spotify_resolved_item(speech, kind, term or q, spotify_installed)
                autoplay_monitor_started = spotify_installed and is_container
            else:
                is_container = True
                _open_spotify_uri(spotify_search_uri(kind, term), spotify_installed)
                if spotify_installed:
                    speech.speak(f"Searching for {kind} {term} on Spotify.")
                else:
                    speech.speak(f"Searching for {kind} {term} on Spotify Web player.")
                    
        if is_container and spotify_installed and not autoplay_monitor_started:
            threading.Thread(target=_play_target_via_focus, daemon=True).start()
    else:
        # YouTube direct autoplay or search
        if q in ["liked video", "liked videos", "my liked videos"]:
            webbrowser.open("https://www.youtube.com/playlist?list=LL")
            speech.speak("Opening your Liked Videos on YouTube.")
        else:
            q = q or "trending music"
            video_id = _get_first_youtube_video(q)
            if video_id:
                webbrowser.open(f"https://www.youtube.com/watch?v={video_id}")
                speech.speak(f"Playing {q} on YouTube.")
            else:
                webbrowser.open(f"https://www.youtube.com/results?{urlencode({'search_query': q})}")
                speech.speak(f"Searching for {q} on YouTube.")


def search(speech, cmd: str):
    if any(w in cmd for w in ["youtube","on youtube"]):
        q = _clean(cmd, ["search","on youtube","youtube","find","for"])
        webbrowser.open(f"https://www.youtube.com/results?{urlencode({'search_query': q})}")
        speech.speak(f"YouTube search: {q}.")
    else:
        q = _clean(cmd, ["search","google","find","look up","lookup","for me"])
        webbrowser.open(f"https://www.google.com/search?{urlencode({'q': q})}" if q else "https://www.google.com")
        speech.speak(f"Searching {q}." if q else "Opening Google.")


def browse(speech, cmd: str):
    q = _clean(cmd, ["show me","browse","go to","visit","navigate","open","in browser"])
    if not q:
        webbrowser.open("https://www.google.com"); speech.speak("Opening browser."); return
    if "." in q and " " not in q:
        webbrowser.open(q if q.startswith("http") else f"https://{q}")
        speech.speak(f"Opening {q}.")
    else:
        webbrowser.open(f"https://www.google.com/search?{urlencode({'q': q})}")
        speech.speak(f"Searching {q}.")


def maps(speech, cmd: str):
    q = _clean(cmd, ["map","maps","direction","directions","navigate to","where is","show","open","to"])
    url = f"https://www.google.com/maps/search/{quote_plus(q)}" if q else "https://www.google.com/maps"
    webbrowser.open(url)
    speech.speak(f"Maps: {q}." if q else "Opening Maps.")


def news(speech, cmd: str):
    q = _clean(cmd, ["news","show","latest","open","about","headlines","today"])
    url = f"https://news.google.com/search?{urlencode({'q': q})}" if q else "https://news.google.com"
    webbrowser.open(url)
    speech.speak(f"News about {q}." if q else "Opening news.")


def translate(speech, cmd: str):
    q = _clean(cmd, ["translate","translation","meaning of","what is"])
    url = f"https://translate.google.com/?{urlencode({'sl': 'auto', 'tl': 'en', 'text': q})}" if q else "https://translate.google.com"
    webbrowser.open(url)
    speech.speak(f"Translating {q}." if q else "Opening Translate.")


def fallback(speech, cmd: str, reason: str = ""):
    if reason:
        speech.speak(reason)
        webbrowser.open(f"https://www.google.com/search?{urlencode({'q': cmd})}")
        return
    speech.speak(random.choice([
        "Let me search that.",
        "Looking that up.",
        "Searching.",
    ]))
    webbrowser.open(f"https://www.google.com/search?{urlencode({'q': cmd})}")


def _clean(cmd, words):
    for w in words: cmd = cmd.replace(w,"")
    return cmd.strip()
