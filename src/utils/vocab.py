"""
Dynamic vocabulary - mixes Hindi and English address words.
Every response feels fresh and desi-cool.
"""
import random

# Mix of English cool words + Hindi casual words
ADDRESS_POOL = [
    # English
    "chief", "legend", "champ", "captain", "ace",
    "rockstar", "genius", "homie", "king", "pro",
    # Hindi / Hinglish
    "bhai", "bro", "yaar", "dost", "mere bhai",
    "paaji", "champion", "hero", "buddy", "amigo",
]

# Exclamations for reactions (Hindi + English mix)
OUCH_WORDS = [
    "Ouch", "Ahhh", "Arre", "Oye", "Arey yaar",
    "Uff", "Hai rabba", "Oh no", "Ow", "Dude",
]

SURPRISE_WORDS = [
    "Whoa", "Arre wah", "Oho", "Kya baat hai",
    "Damn", "Yo", "Bhai bhai", "Arre",
]


def addr() -> str:
    """Random cool address word (Hindi/English mix)."""
    return random.choice(ADDRESS_POOL)


def ouch() -> str:
    """Random pain/surprise exclamation."""
    return random.choice(OUCH_WORDS)


def surprise() -> str:
    """Random surprise/excitement word."""
    return random.choice(SURPRISE_WORDS)
