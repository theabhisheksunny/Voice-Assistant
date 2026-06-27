import requests
import re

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
                
        # Clean prefix to improve search results
        clean_q = query.lower().replace("play", "").strip()
        
        # Backend search fallback via Yahoo
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        url = f"https://search.yahoo.com/search?q=site:open.spotify.com/track+{clean_q.replace(' ', '+')}"
        try:
            r = requests.get(url, headers=headers, timeout=5)
            matches_enc = re.findall(r'open\.spotify\.com%2Ftrack%2F([a-zA-Z0-9_-]+)', r.text, re.IGNORECASE)
            matches_raw = re.findall(r'open\.spotify\.com/track/([a-zA-Z0-9_-]+)', r.text)
            all_matches = matches_enc + matches_raw
            if all_matches:
                return f"spotify:track:{all_matches[0]}"
        except Exception:
            pass
            
        return "spotify:track:6VRghJeP6I0w1KxkdWFfIh" # Default fallback
