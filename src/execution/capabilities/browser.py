import webbrowser, random, requests, re, os, subprocess, time, psutil, pyautogui
from src.config.websites import WEBSITES
from src.cognition.conversation.vocab import addr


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
            pass
    return False


def ensure_spotify_launched() -> bool:
    """Launches Spotify desktop app if it is not already running."""
    if is_spotify_running():
        return True
    
    spotify_path = find_spotify_exe()
    if spotify_path:
        try:
            subprocess.Popen(spotify_path)
            # Wait for Spotify to initialize
            time.sleep(4.0)
            return True
        except Exception:
            pass
            
    # Try shortcut lookup from app launcher capability
    try:
        from src.execution.capabilities.apps import find_app_shortcut
        shortcut_path = find_app_shortcut("spotify")
        if shortcut_path:
            os.startfile(shortcut_path)
            time.sleep(4.0)
            return True
    except Exception:
        pass

    # Try protocol activation
    try:
        webbrowser.open("spotify:")
        time.sleep(4.0)
        return True
    except Exception:
        pass
        
    return False


def trigger_playback():
    """Simulates a media key press to automatically trigger playback in Spotify."""
    time.sleep(2.5)
    pyautogui.press("playpause")


def handle_website(speech, cmd: str) -> bool:
    cmd_clean = cmd.lower().strip()
    for prefix in ["open to ", "open ", "launch ", "start ", "run ", "go to ", "visit "]:
        if cmd_clean.startswith(prefix):
            cmd_clean = cmd_clean[len(prefix):].strip()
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
    if " " not in cmd_clean and cmd_clean.isalnum():
        webbrowser.open(f"https://www.{cmd_clean}.com")
        speech.speak(f"Opening {cmd_clean} on the web.")
        return True

    return False


def _get_first_youtube_video(query: str) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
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
    url = f"https://search.yahoo.com/search?q=site:open.spotify.com/track+{query.replace(' ', '+')}"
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



def play(speech, cmd: str):
    cmd_lower = cmd.lower().strip()
    
    # Determine platform
    is_spotify = "spotify" in cmd_lower
    is_youtube = "youtube" in cmd_lower or "yt" in cmd_lower
    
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
    if q in ["song", "music", "video", "track", "playlist", "something"]:
        q = ""

    # Determine destination based on platform or specific query keywords
    is_spotify_target = is_spotify or (q in ["liked song", "liked songs", "my liked song", "my liked songs", "liked"])
    
    if is_spotify_target:
        spotify_path = find_spotify_exe()
        has_shortcut = False
        try:
            from src.execution.capabilities.apps import find_app_shortcut
            has_shortcut = find_app_shortcut("spotify") is not None
        except Exception:
            pass
        spotify_installed = (spotify_path is not None) or is_spotify_running() or has_shortcut
        
        # Ensure Spotify is launched first
        launched = False
        if spotify_installed:
            launched = ensure_spotify_launched()

        if not q or q in ["spotify"]:
            if spotify_installed:
                webbrowser.open("spotify:")
                speech.speak("Opening Spotify.")
                if launched:
                    trigger_playback()
            else:
                webbrowser.open("https://open.spotify.com")
                speech.speak("Opening Spotify Web player.")
        elif q in ["liked song", "liked songs", "my liked song", "my liked songs", "liked"]:
            if spotify_installed:
                webbrowser.open("spotify:collection:tracks")
                speech.speak("Opening your Liked Songs on Spotify.")
                if launched:
                    trigger_playback()
            else:
                webbrowser.open("https://open.spotify.com/collection/tracks")
                speech.speak("Opening your Liked Songs on Spotify Web player.")
        elif q in ["playlist", "playlists", "my playlists", "my playlist"]:
            if spotify_installed:
                webbrowser.open("spotify:collection:playlists")
                speech.speak("Opening your playlists on Spotify.")
                if launched:
                    trigger_playback()
            else:
                webbrowser.open("https://open.spotify.com/collection/playlists")
                speech.speak("Opening your playlists on Spotify Web player.")
        elif q in ["album", "albums", "my albums"]:
            if spotify_installed:
                webbrowser.open("spotify:collection:albums")
                speech.speak("Opening your albums on Spotify.")
                if launched:
                    trigger_playback()
            else:
                webbrowser.open("https://open.spotify.com/collection/albums")
                speech.speak("Opening your albums on Spotify Web player.")
        elif q in ["artist", "artists", "my artists"]:
            if spotify_installed:
                webbrowser.open("spotify:collection:artists")
                speech.speak("Opening your artists on Spotify.")
                if launched:
                    trigger_playback()
            else:
                webbrowser.open("https://open.spotify.com/collection/artists")
                speech.speak("Opening your artists on Spotify Web player.")
        elif q in ["podcast", "podcasts", "my podcasts", "show", "shows"]:
            if spotify_installed:
                webbrowser.open("spotify:collection:podcasts")
                speech.speak("Opening your podcasts on Spotify.")
                if launched:
                    trigger_playback()
            else:
                webbrowser.open("https://open.spotify.com/collection/podcasts")
                speech.speak("Opening your podcasts on Spotify Web player.")
        elif q in ["queue", "my queue", "playback queue"]:
            if spotify_installed:
                webbrowser.open("spotify:internal:queue")
                speech.speak("Opening your queue on Spotify.")
                if launched:
                    trigger_playback()
            else:
                webbrowser.open("https://open.spotify.com/queue")
                speech.speak("Opening your queue on Spotify Web player.")
        else:
            # Check for specific search types (artist, album, playlist, track)
            if q.startswith("artist "):
                term = q[7:].strip()
                if spotify_installed:
                    webbrowser.open(f"spotify:search:artist:{term.replace(' ', '%20')}")
                    speech.speak(f"Searching for artist {term} on Spotify.")
                    if launched:
                        trigger_playback()
                else:
                    webbrowser.open(f"https://open.spotify.com/search/{term.replace(' ', '%20')}")
                    speech.speak(f"Searching for artist {term} on Spotify Web player.")
            elif q.startswith("album "):
                term = q[6:].strip()
                if spotify_installed:
                    webbrowser.open(f"spotify:search:album:{term.replace(' ', '%20')}")
                    speech.speak(f"Searching for album {term} on Spotify.")
                    if launched:
                        trigger_playback()
                else:
                    webbrowser.open(f"https://open.spotify.com/search/{term.replace(' ', '%20')}")
                    speech.speak(f"Searching for album {term} on Spotify Web player.")
            elif q.startswith("playlist "):
                term = q[9:].strip()
                if spotify_installed:
                    webbrowser.open(f"spotify:search:playlist:{term.replace(' ', '%20')}")
                    speech.speak(f"Searching for playlist {term} on Spotify.")
                    if launched:
                        trigger_playback()
                else:
                    webbrowser.open(f"https://open.spotify.com/search/{term.replace(' ', '%20')}")
                    speech.speak(f"Searching for playlist {term} on Spotify Web player.")
            elif q.startswith("song ") or q.startswith("track "):
                term = q[5:].strip() if q.startswith("song ") else q[6:].strip()
                uri = _get_first_spotify_track(term)
                if uri:
                    if spotify_installed:
                        webbrowser.open(uri)
                        speech.speak(f"Playing song {term} on Spotify.")
                    else:
                        track_id = uri.split(":")[-1]
                        webbrowser.open(f"https://open.spotify.com/track/{track_id}")
                        speech.speak(f"Playing song {term} on Spotify Web player.")
                else:
                    # Fallback to search
                    if spotify_installed:
                        webbrowser.open(f"spotify:search:track:{term.replace(' ', '%20')}")
                        speech.speak(f"Searching for song {term} on Spotify.")
                        if launched:
                            trigger_playback()
                    else:
                        webbrowser.open(f"https://open.spotify.com/search/{term.replace(' ', '%20')}")
                        speech.speak(f"Searching for song {term} on Spotify Web player.")
            else:
                # General search query
                uri = _get_first_spotify_track(q)
                if uri:
                    if spotify_installed:
                        webbrowser.open(uri)
                        speech.speak(f"Playing {q} on Spotify.")
                    else:
                        track_id = uri.split(":")[-1]
                        webbrowser.open(f"https://open.spotify.com/track/{track_id}")
                        speech.speak(f"Playing {q} on Spotify Web player.")
                else:
                    # Fallback to search
                    if spotify_installed:
                        webbrowser.open(f"spotify:search:{q.replace(' ', '%20')}")
                        speech.speak(f"Searching for {q} on Spotify.")
                        if launched:
                            trigger_playback()
                    else:
                        webbrowser.open(f"https://open.spotify.com/search/{q.replace(' ', '%20')}")
                        speech.speak(f"Searching for {q} on Spotify Web player.")
    else:
        # YouTube direct autoplay or search
        if q in ["liked video", "liked videos", "my liked videos"]:
            webbrowser.open("https://www.youtube.com/playlist?list=LL")
            speech.speak(f"Opening your Liked Videos on YouTube.")
        else:
            q = q or "trending music"
            video_id = _get_first_youtube_video(q)
            if video_id:
                webbrowser.open(f"https://www.youtube.com/watch?v={video_id}")
                speech.speak(f"Playing {q} on YouTube.")
            else:
                webbrowser.open(f"https://www.youtube.com/results?search_query={q.replace(' ','+')}")
                speech.speak(f"Searching for {q} on YouTube.")


def search(speech, cmd: str):
    if any(w in cmd for w in ["youtube","on youtube"]):
        q = _clean(cmd, ["search","on youtube","youtube","find","for"])
        webbrowser.open(f"https://www.youtube.com/results?search_query={q.replace(' ','+')}")
        speech.speak(f"YouTube search: {q}.")
    else:
        q = _clean(cmd, ["search","google","find","look up","lookup","for me"])
        webbrowser.open(f"https://www.google.com/search?q={q.replace(' ','+')}" if q else "https://www.google.com")
        speech.speak(f"Searching {q}." if q else f"Opening Google.")


def browse(speech, cmd: str):
    q = _clean(cmd, ["show me","browse","go to","visit","navigate","open","in browser"])
    if not q:
        webbrowser.open("https://www.google.com"); speech.speak(f"Opening browser."); return
    if "." in q and " " not in q:
        webbrowser.open(q if q.startswith("http") else f"https://{q}")
        speech.speak(f"Opening {q}.")
    else:
        webbrowser.open(f"https://www.google.com/search?q={q.replace(' ','+')}")
        speech.speak(f"Searching {q}.")


def maps(speech, cmd: str):
    q = _clean(cmd, ["map","maps","direction","directions","navigate to","where is","show","open","to"])
    url = f"https://www.google.com/maps/search/{q.replace(' ','+')}" if q else "https://www.google.com/maps"
    webbrowser.open(url)
    speech.speak(f"Maps: {q}." if q else f"Opening Maps.")


def news(speech, cmd: str):
    q = _clean(cmd, ["news","show","latest","open","about","headlines","today"])
    url = f"https://news.google.com/search?q={q.replace(' ','+')}" if q else "https://news.google.com"
    webbrowser.open(url)
    speech.speak(f"News about {q}." if q else f"Opening news.")


def translate(speech, cmd: str):
    q = _clean(cmd, ["translate","translation","meaning of","what is"])
    url = f"https://translate.google.com/?sl=auto&tl=en&text={q.replace(' ','+')}" if q else "https://translate.google.com"
    webbrowser.open(url)
    speech.speak(f"Translating {q}." if q else f"Opening Translate.")


def fallback(speech, cmd: str):
    speech.speak(random.choice([
        f"Let me search that.",
        f"Looking that up.",
        f"Searching.",
    ]))
    webbrowser.open(f"https://www.google.com/search?q={cmd.replace(' ','+')}")


def _clean(cmd, words):
    for w in words: cmd = cmd.replace(w,"")
    return cmd.strip()
