"""Web navigation capabilities: open sites, search, browse, maps, news,
translate, and the generic web-search fallback.

Extracted from the former ``browser`` monolith. Behavior is unchanged; the
``browser`` module re-exports these names so existing imports and tests keep
working.
"""
import logging
import random
import re
import webbrowser
from urllib.parse import quote_plus, urlencode

import requests

from src.config.websites import WEBSITES

logger = logging.getLogger(__name__)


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


def search(speech, cmd: str):
    if any(w in cmd for w in ["youtube", "on youtube"]):
        q = _clean(cmd, ["search", "on youtube", "youtube", "find", "for"])
        webbrowser.open(f"https://www.youtube.com/results?{urlencode({'search_query': q})}")
        speech.speak(f"YouTube search: {q}.")
    else:
        q = _clean(cmd, ["search", "google", "find", "look up", "lookup", "for me"])
        webbrowser.open(f"https://www.google.com/search?{urlencode({'q': q})}" if q else "https://www.google.com")
        speech.speak(f"Searching {q}." if q else "Opening Google.")


def browse(speech, cmd: str):
    q = _clean(cmd, ["show me", "browse", "go to", "visit", "navigate", "open", "in browser"])
    if not q:
        webbrowser.open("https://www.google.com")
        speech.speak("Opening browser.")
        return
    if "." in q and " " not in q:
        webbrowser.open(q if q.startswith("http") else f"https://{q}")
        speech.speak(f"Opening {q}.")
    else:
        webbrowser.open(f"https://www.google.com/search?{urlencode({'q': q})}")
        speech.speak(f"Searching {q}.")


def maps(speech, cmd: str):
    q = _clean(cmd, ["map", "maps", "direction", "directions", "navigate to", "where is", "show", "open", "to"])
    url = f"https://www.google.com/maps/search/{quote_plus(q)}" if q else "https://www.google.com/maps"
    webbrowser.open(url)
    speech.speak(f"Maps: {q}." if q else "Opening Maps.")


def news(speech, cmd: str):
    q = _clean(cmd, ["news", "show", "latest", "open", "about", "headlines", "today"])
    url = f"https://news.google.com/search?{urlencode({'q': q})}" if q else "https://news.google.com"
    webbrowser.open(url)
    speech.speak(f"News about {q}." if q else "Opening news.")


def translate(speech, cmd: str):
    q = _clean(cmd, ["translate", "translation", "meaning of", "what is"])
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
    for w in words:
        cmd = cmd.replace(w, "")
    return cmd.strip()
