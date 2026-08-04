"""Helpers for normalizing spoken Spotify requests."""
import re
from urllib.parse import quote, unquote

SPOTIFY_COLLECTIONS = {
    "liked": ("spotify:collection:tracks", "your Liked Songs"),
    "liked song": ("spotify:collection:tracks", "your Liked Songs"),
    "liked songs": ("spotify:collection:tracks", "your Liked Songs"),
    "my liked song": ("spotify:collection:tracks", "your Liked Songs"),
    "my liked songs": ("spotify:collection:tracks", "your Liked Songs"),
    "playlist": ("spotify:collection:playlists", "your playlists"),
    "playlists": ("spotify:collection:playlists", "your playlists"),
    "my playlist": ("spotify:collection:playlists", "your playlists"),
    "my playlists": ("spotify:collection:playlists", "your playlists"),
    "album": ("spotify:collection:albums", "your albums"),
    "albums": ("spotify:collection:albums", "your albums"),
    "my albums": ("spotify:collection:albums", "your albums"),
    "artist": ("spotify:collection:artists", "your artists"),
    "artists": ("spotify:collection:artists", "your artists"),
    "my artists": ("spotify:collection:artists", "your artists"),
    "podcast": ("spotify:collection:podcasts", "your podcasts"),
    "podcasts": ("spotify:collection:podcasts", "your podcasts"),
    "my podcasts": ("spotify:collection:podcasts", "your podcasts"),
    "show": ("spotify:collection:podcasts", "your podcasts"),
    "shows": ("spotify:collection:podcasts", "your podcasts"),
}


def clean_spotify_query(query: str) -> str:
    query = (query or "").lower().strip()

    prefixes = [
        r"^can you\s+",
        r"^could you\s+",
        r"^please\s+",
        r"^i want to hear\s+",
        r"^i want to listen to\s+",
        r"^play me\s+",
        r"^play\s+",
        r"^put on\s+",
        r"^start\s+",
        r"^open\s+",
        r"^show\s+",
        r"^run\s+",
        r"^search\s+spotify\s+for\s+",
        r"^search\s+on\s+spotify\s+for\s+",
        r"^search\s+in\s+spotify\s+for\s+",
        r"^find\s+on\s+spotify\s+",
        r"^search for\s+",
        r"^search\s+",
        r"^find\s+",
    ]

    changed = True
    while changed:
        changed = False
        for prefix in prefixes:
            new_query = re.sub(prefix, "", query)
            if new_query != query:
                query = new_query
                changed = True
                break

    query = re.sub(r"\b(song|track|music|audio)\b", " ", query)
    query = re.sub(r"\b(singer|singers)\b", "artist", query)
    query = re.sub(r"\bon\s+spotify\b", " ", query)
    query = re.sub(r"\bfrom\s+spotify\b", " ", query)
    query = re.sub(r"^spotify\s+(for\s+)?", " ", query)
    query = re.sub(r"^(my|your)\s+", " ", query)
    query = re.sub(r"\bfor me\b", " ", query)
    query = re.sub(r"\bplease\b", " ", query)
    return re.sub(r"\s+", " ", query).strip()


def spotify_search_uri(kind: str, term: str) -> str:
    encoded = quote((term or "").strip(), safe="")
    if kind in {"artist", "album", "playlist", "track"}:
        return f"spotify:search:{kind}:{encoded}"
    return f"spotify:search:{encoded}"


def spotify_web_url_from_uri(uri: str) -> str:
    if uri.endswith(":play"):
        uri = uri[:-5]
    if not uri.startswith("spotify:"):
        return uri

    parts = uri.split(":")
    if len(parts) >= 3 and parts[1] == "search":
        kind = parts[2] if len(parts) >= 4 and parts[2] in {"artist", "album", "playlist", "track"} else ""
        term = unquote(":".join(parts[3:] if kind else parts[2:]))
        suffix = f"/{kind}s" if kind else ""
        return f"https://open.spotify.com/search/{quote(term, safe='')}{suffix}"
    if "internal:queue" in uri:
        return "https://open.spotify.com/queue"
    if len(parts) >= 3:
        return f"https://open.spotify.com/{'/'.join(parts[1:])}"
    return "https://open.spotify.com"


def classify_spotify_request(query: str) -> tuple[str, str]:
    q = clean_spotify_query(query)
    if q in SPOTIFY_COLLECTIONS:
        return "collection", q

    patterns = [
        (r"^(?:artist|singer)\s+(.+)$", "artist"),
        (r"^(.+?)\s+(?:artist|singer)$", "artist"),
        (r"^(?:songs\s+by|music\s+by|tracks\s+by)\s+(.+)$", "artist"),
        (r"^(.+?)\s+(?:songs|music|tracks)$", "artist"),
        (r"^(?:playlist)\s+(.+)$", "playlist"),
        (r"^(.+?)\s+playlist$", "playlist"),
        (r"^(?:album)\s+(.+)$", "album"),
        (r"^(.+?)\s+album$", "album"),
        (r"^(?:song|track)\s+(.+)$", "track"),
    ]
    for pattern, kind in patterns:
        match = re.search(pattern, q)
        if match:
            return kind, match.group(1).strip()

    return "track", q
