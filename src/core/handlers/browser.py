"""Browser handler - websites, search, play, maps, news, translate."""
import webbrowser, random
from src.config.websites import WEBSITES
from src.utils.vocab import addr


def handle_website(speech, cmd: str) -> bool:
    for name, url in WEBSITES.items():
        if name in cmd:
            webbrowser.open(url)
            speech.speak(f"Opening {name}, {addr()}.")
            return True
    return False


def play(speech, cmd: str):
    q = cmd
    for w in ["play","on youtube","for me","please","video","song","music"]: q = q.replace(w,"")
    q = q.strip() or "trending music"
    webbrowser.open(f"https://www.youtube.com/results?search_query={q.replace(' ','+')}")
    speech.speak(f"Playing {q} on YouTube, {addr()}.")


def search(speech, cmd: str):
    if any(w in cmd for w in ["youtube","on youtube"]):
        q = _clean(cmd, ["search","on youtube","youtube","find","for"])
        webbrowser.open(f"https://www.youtube.com/results?search_query={q.replace(' ','+')}")
        speech.speak(f"YouTube search: {q}, {addr()}.")
    else:
        q = _clean(cmd, ["search","google","find","look up","lookup","for me"])
        webbrowser.open(f"https://www.google.com/search?q={q.replace(' ','+')}" if q else "https://www.google.com")
        speech.speak(f"Searching {q}, {addr()}." if q else f"Opening Google, {addr()}.")


def browse(speech, cmd: str):
    q = _clean(cmd, ["show me","browse","go to","visit","navigate","open","in browser"])
    if not q:
        webbrowser.open("https://www.google.com"); speech.speak(f"Opening browser, {addr()}."); return
    if "." in q and " " not in q:
        webbrowser.open(q if q.startswith("http") else f"https://{q}")
        speech.speak(f"Opening {q}, {addr()}.")
    else:
        webbrowser.open(f"https://www.google.com/search?q={q.replace(' ','+')}")
        speech.speak(f"Searching {q}, {addr()}.")


def maps(speech, cmd: str):
    q = _clean(cmd, ["map","maps","direction","directions","navigate to","where is","show","open","to"])
    url = f"https://www.google.com/maps/search/{q.replace(' ','+')}" if q else "https://www.google.com/maps"
    webbrowser.open(url)
    speech.speak(f"Maps: {q}, {addr()}." if q else f"Opening Maps, {addr()}.")


def news(speech, cmd: str):
    q = _clean(cmd, ["news","show","latest","open","about","headlines","today"])
    url = f"https://news.google.com/search?q={q.replace(' ','+')}" if q else "https://news.google.com"
    webbrowser.open(url)
    speech.speak(f"News about {q}, {addr()}." if q else f"Opening news, {addr()}.")


def translate(speech, cmd: str):
    q = _clean(cmd, ["translate","translation","meaning of","what is"])
    url = f"https://translate.google.com/?sl=auto&tl=en&text={q.replace(' ','+')}" if q else "https://translate.google.com"
    webbrowser.open(url)
    speech.speak(f"Translating {q}, {addr()}." if q else f"Opening Translate, {addr()}.")


def fallback(speech, cmd: str):
    speech.speak(random.choice([
        f"Let me search that, {addr()}.",
        f"Looking that up, {addr()}.",
        f"Searching, {addr()}.",
    ]))
    webbrowser.open(f"https://www.google.com/search?q={cmd.replace(' ','+')}")


def _clean(cmd, words):
    for w in words: cmd = cmd.replace(w,"")
    return cmd.strip()
