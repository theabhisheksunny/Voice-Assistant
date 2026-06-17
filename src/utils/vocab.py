"""
Dynamic vocabulary in clean, professional English.
"""
import random

# Siri/Google Assistant-like professional, clean exclamations/responses.
ADDRESS_POOL = [""]

OUCH_WORDS = [
    "Ouch", "Ow", "Oh no",
]

SURPRISE_WORDS = [
    "Whoa", "Oh", "Interesting",
]


def addr() -> str:
    """Empty address string for professional Siri/Google-like tone."""
    return ""


def ouch() -> str:
    """Random pain/surprise exclamation in professional English."""
    return random.choice(OUCH_WORDS)


def surprise() -> str:
    """Random surprise/excitement word in professional English."""
    return random.choice(SURPRISE_WORDS)
