"""Short spoken answers for places, landmarks, people, and topics."""
import logging
import re
from urllib.parse import quote

import requests

from src.utils.vocab import addr

logger = logging.getLogger(__name__)

TRIGGERS = [
    "tell me about", "what is", "what's", "who is", "who was",
    "where is", "information about", "info about", "guide me about",
    "describe", "explain", "basic information about",
]

STOP_WORDS = [
    "please", "briefly", "short", "shortly", "in short", "quickly",
    "as guide", "like a guide", "guide", "basic information", "basic info",
]


def answer_knowledge(speech, cmd: str) -> bool:
    topic = _topic_from_command(cmd)
    if not topic:
        return False

    summary = _fetch_summary(topic)
    if not summary:
        return False

    title, description, extract = summary
    spoken = _spoken_summary(title, description, extract)
    speech.speak(f"{spoken} {addr()}.")
    return True


def is_knowledge_query(cmd: str) -> bool:
    return any(trigger in cmd for trigger in TRIGGERS)


def _topic_from_command(cmd: str) -> str:
    text = cmd.lower().strip()
    for trigger in sorted(TRIGGERS, key=len, reverse=True):
        if text.startswith(trigger):
            text = text[len(trigger):].strip()
            break
        marker = f" {trigger} "
        if marker in text:
            text = text.split(marker, 1)[1].strip()
            break

    for word in STOP_WORDS:
        text = text.replace(word, " ")

    text = re.sub(r"\b(the|a|an)\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" ?.")
    return text


def _fetch_summary(topic: str):
    try:
        search_url = "https://en.wikipedia.org/w/api.php"
        search = requests.get(
            search_url,
            params={
                "action": "query",
                "list": "search",
                "srsearch": topic,
                "srlimit": 1,
                "format": "json",
            },
            timeout=8,
            headers={"User-Agent": "BabyVoiceAssistant/1.0"},
        )
        search.raise_for_status()
        results = search.json().get("query", {}).get("search", [])
        if not results:
            return None

        title = results[0]["title"]
        summary = requests.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title)}",
            timeout=8,
            headers={"User-Agent": "BabyVoiceAssistant/1.0"},
        )
        summary.raise_for_status()
        data = summary.json()
        extract = data.get("extract", "").strip()
        if not extract:
            return None
        return data.get("title", title), data.get("description", ""), extract
    except Exception:
        logger.exception("Knowledge lookup failed for topic: %s", topic)
        return None


def _spoken_summary(title: str, description: str, extract: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", extract)
    short_extract = " ".join(sentences[:2]).strip()
    if len(short_extract) > 420:
        short_extract = short_extract[:417].rsplit(" ", 1)[0] + "..."
    if description:
        return f"{title} is {description}. {short_extract}"
    return f"{title}: {short_extract}"
