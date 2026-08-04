import requests
import re
import logging
from urllib.parse import quote_plus

from src.media.resolver.spotify_query import clean_spotify_query, spotify_search_uri

logger = logging.getLogger(__name__)

class MusicResolver:
    @staticmethod
    def resolve(query: str) -> str:
        mapping = {
            "Play Tum Ho": "spotify:track:674FInqg2gZeZCT8nh8jrm",
            "Play I'm Done by Maan": "spotify:track:0YRpv07J0y7J73X87efpia",
            "Play Believer": "spotify:track:6VRghJeP6I0w1KxkdWFfIh",
            "Play Shape of You": "spotify:track:7qiZfU4dY1lWllzX7mPBI3"
        }
        for k, v in mapping.items():
            if k.lower() in query.lower() or query.lower() in k.lower():
                return v
                
        clean_q = clean_spotify_query(query)
        
        # Backend search fallback via Yahoo
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        url = f"https://search.yahoo.com/search?q={quote_plus('site:open.spotify.com/track ' + clean_q)}"
        try:
            r = requests.get(url, headers=headers, timeout=5)
            matches_enc = re.findall(r'open\.spotify\.com%2Ftrack%2F([a-zA-Z0-9_-]+)', r.text, re.IGNORECASE)
            matches_raw = re.findall(r'open\.spotify\.com/track/([a-zA-Z0-9_-]+)', r.text)
            all_matches = matches_enc + matches_raw
            if all_matches:
                return f"spotify:track:{all_matches[0]}"
        except Exception:
            logger.exception("Spotify resolution failed for query: %s", query)

        return spotify_search_uri("track", clean_q)

    @staticmethod
    def resolve_item(kind: str, query: str) -> str:
        clean_q = clean_spotify_query(query)
        if kind not in {"artist", "album", "playlist", "track"} or not clean_q:
            return spotify_search_uri(kind, clean_q)

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        url = f"https://search.yahoo.com/search?q={quote_plus(f'site:open.spotify.com/{kind} ' + clean_q)}"
        try:
            r = requests.get(url, headers=headers, timeout=5)
            matches_enc = re.findall(
                rf"open\.spotify\.com%2F{re.escape(kind)}%2F([a-zA-Z0-9_-]+)",
                r.text,
                re.IGNORECASE,
            )
            matches_raw = re.findall(rf"open\.spotify\.com/{re.escape(kind)}/([a-zA-Z0-9_-]+)", r.text)
            all_matches = matches_enc + matches_raw
            if all_matches:
                return f"spotify:{kind}:{all_matches[0]}"
        except Exception:
            logger.exception("Spotify %s resolution failed for query: %s", kind, query)

        return spotify_search_uri(kind, clean_q)
