import random
import requests
from pathlib import Path
from config import (
    TEMP_DIR,
    PEXELS_API_KEY,
    PEXELS_PER_PAGE,
    PEXELS_VIDEO_QUALITY,
    PIXABAY_API_KEY,
    COVERR_API_KEY,
)

PEXELS_SEARCH_URL = "https://api.pexels.com/videos/search"
PEXELS_POPULAR_URL = "https://api.pexels.com/videos/popular"
PIXABAY_SEARCH_URL = "https://pixabay.com/api/videos/"
COVERR_SEARCH_URL = "https://api.coverr.co/videos/search"


def _pexels_headers() -> dict:
    return {"Authorization": PEXELS_API_KEY}


def search_pexels(query: str, count: int = 5) -> list[str]:
    """Search Pexels for portrait HD video URLs. Returns [] when no key."""
    if not PEXELS_API_KEY:
        return []

    params = {
        "query": query,
        "per_page": min(count * 2, PEXELS_PER_PAGE),
        "orientation": "portrait",
        "size": PEXELS_VIDEO_QUALITY,
    }
    try:
        resp = requests.get(PEXELS_SEARCH_URL, headers=_pexels_headers(), params=params, timeout=30)
        resp.raise_for_status()
        videos = resp.json().get("videos", [])
    except Exception as e:
        print(f"    Pexels search failed ({query}): {e}")
        return []

    random.shuffle(videos)
    urls = []
    for v in videos:
        for file in v.get("video_files", []):
            w, h = file.get("width", 0), file.get("height", 0)
            if w >= 720 and h >= 1280 and file.get("link"):
                urls.append(file["link"])
                break
        if len(urls) >= count:
            break
    return urls


def search_pixabay(query: str, count: int = 5) -> list[str]:
    """Search Pixabay for portrait HD video URLs. Returns [] when no key."""
    if not PIXABAY_API_KEY:
        return []

    params = {
        "key": PIXABAY_API_KEY,
        "q": query,
        "video_type": "film",
        "orientation": "vertical",
        "per_page": min(count * 2, 30),
    }
    try:
        resp = requests.get(PIXABAY_SEARCH_URL, params=params, timeout=30)
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
    except Exception as e:
        print(f"    Pixabay search failed ({query}): {e}")
        return []

    urls = []
    for v in hits:
        videos = v.get("videos", {})
        # prefer large (1080p), fall back to medium
        for size in ("large", "medium", "small"):
            entry = videos.get(size) or {}
            url = entry.get("url")
            w, h = entry.get("width", 0), entry.get("height", 0)
            if url and (w >= 720 and h >= 1280 or not w):
                urls.append(url)
                break
        if len(urls) >= count:
            break
    return urls


def search_coverr(query: str, count: int = 5) -> list[str]:
    """Search Coverr for portrait HD video URLs. Returns [] when no key."""
    if not COVERR_API_KEY:
        return []

    params = {
        "api_key": COVERR_API_KEY,
        "query": query,
        "orientation": "portrait",
        "per_page": min(count * 2, 30),
    }
    try:
        resp = requests.get(COVERR_SEARCH_URL, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        videos = data if isinstance(data, list) else data.get("videos", data.get("data", []))
    except Exception as e:
        print(f"    Coverr search failed ({query}): {e}")
        return []

    urls = []
    for v in videos:
        url = (v.get("url") or v.get("mp4") or "").strip()
        if url and url.startswith("http"):
            urls.append(url)
        if len(urls) >= count:
            break
    return urls


def _search_all_sources(query: str, count: int = 3) -> list[str]:
    """Search every configured free source for one keyword, deduped."""
    urls = []
    for search in (search_pexels, search_pixabay, search_coverr):
        urls.extend(search(query, count=count))
    seen, out = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def download_video(url: str, filename: str) -> Path | None:
    out = TEMP_DIR / filename
    try:
        resp = requests.get(url, stream=True, timeout=60)
        resp.raise_for_status()
        with open(out, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        return out if out.stat().st_size > 1024 else None
    except Exception as e:
        print(f"  Download failed: {e}")
        return None


# ── Topic → Pexels keyword mapping ──────────────────────────────
# Pexels has limited AI-generated content; these mapped terms yield
# visually on-topic results for common historical / mythological themes.
_TOPIC_MAP: dict[tuple[str, ...], list[str]] = {
    ("odyssey", "odysseus", "homer", "greek mythology", "greek myth",
     "trojan war", "ancient greece", "hellenic", "greece"): [
        "greek statue", "ancient greek", "athens ruins", "greek sculpture",
        "greek mythology art", "marble statue museum", "greek temple ruins",
        "socrates statue", "ancient marble bust",
    ],
    ("pyramid", "giza", "egypt", "ancient egypt", "pharaoh"): [
        "pyramid giza", "egypt pyramid", "ancient egypt temple",
        "sphinx", "egypt desert", "egyptian statue", "egypt archaeology",
    ],
    ("antarctica", "arctic", "south pole", "ice", "snow", "frozen"): [
        "snow mountain", "arctic landscape", "ice glacier", "winter nature",
        "frozen lake", "snow storm", "aurora borealis",
    ],
    ("4th dimension", "fourth dimension", "dark matter", "dark energy",
     "gravity", "gravitational", "relativity", "quantum", "cosmos",
     "cosmology", "universe", "spacetime", "space time", "black hole",
     "string theory", "einstein", "physics", "dimension", "galaxies",
     "telescope", "nebula", "supernova", "time", "light", "energy"): [
        "galaxy nebula", "deep space", "milky way night sky",
        "starfield", "black hole simulation", "space galaxy",
        "stars milky way", "astronomy telescope", "solar system",
        "earth from space", "cosmic nebula", "universe stars",
    ],
    ("ai", "artificial intelligence", "language model", "open weight",
     "open-weight", "nemotron", "grok", "gpt", "llm", "chatgpt",
     "neural network", "machine learning", "deep learning", "chatbot",
     "ai model", "model price", "technology", "tech", "software",
     "data center", "supercomputer", "chip", "semiconductor",
     "robot", "future technology", "innovation"): [
        "artificial intelligence robot", "neural network abstract",
        "computer circuit board", "server room data center",
        "supercomputer", "microchip", "futuristic technology",
        "digital network", "cyber technology", "robot hand",
        "technology abstract", "artificial intelligence",
    ],
}


def _map_keywords(topic_hint: str, tags: str) -> list[str]:
    """Map topic + tags to effective Pexels search keywords."""
    import re
    combined = (topic_hint + " " + tags).lower()
    mapped = []
    for triggers, terms in _TOPIC_MAP.items():
        if any(re.search(rf"\b{re.escape(t.strip())}\b", combined) for t in triggers):
            mapped.extend(terms)
    if mapped:
        return mapped[:8]

    # Fallback: extract meaningful words from topic_hint
    stopwords = {
        "the", "a", "an", "of", "and", "its", "is", "to",
        "in", "for", "with", "on", "by", "at", "about",
        "this", "that", "unsolved", "hidden", "mysteries",
        "mystery", "secrets", "great", "legend", "behind",
        "now", "still", "why", "his", "her", "him", "been",
        "has", "had", "but", "not", "are", "was", "were",
        "story", "tale", "hero", "epic", "journey", "home",
    }
    words = []
    for w in topic_hint.lower().replace("#", "").replace(",", " ").split():
        w = w.strip().strip("#—'.,")
        if w and w not in stopwords:
            words.append(w)
    return words[:5] if words else ["nature", "landscape"]


def fetch_stock_videos(tags: str, scenes: int, topic_hint: str = "", keywords: list[str] | None = None) -> list[Path]:
    queries = list(keywords or [])
    for mapped in _map_keywords(topic_hint, tags):
        if mapped not in queries:
            queries.append(mapped)
    print(f"    Stock search keywords: {queries}")

    downloaded = []
    seen = set()
    for kw in queries:
        urls = _search_all_sources(kw, count=max(2, scenes))
        for url in urls:
            if url in seen:
                continue
            seen.add(url)
            slug = kw.replace(" ", "_").replace(",", "_")[:40]
            fname = f"stock_{len(downloaded):03d}_{slug}.mp4"
            path = download_video(url, fname)
            if path:
                downloaded.append(path)
            if len(downloaded) >= scenes:
                return downloaded[:scenes]

    return downloaded[:scenes]
