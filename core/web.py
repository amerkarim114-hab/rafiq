"""Search and page reading. No API keys.

Search runs over Wikipedia's public API (Arabic first, then English); pages are
read through a public reader that returns clean text. Best-effort by design:
when a source is down the caller is told, never given an invented answer.
"""

from __future__ import annotations

import html
import re
from urllib.parse import quote, unquote

import requests

UA = {"User-Agent": "RafiqChat/1.0"}
TIMEOUT = (6, 20)
WIKI_LANGS = ("ar", "en")


def _strip(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    return html.unescape(text).strip()


def wiki_search(query: str, lang: str, limit: int = 3) -> list[dict]:
    params = {
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": limit, "origin": "*",
    }
    try:
        response = requests.get(f"https://{lang}.wikipedia.org/w/api.php",
                                params=params, headers=UA, timeout=TIMEOUT)
        response.raise_for_status()
        hits = response.json().get("query", {}).get("search", [])
    except Exception:  # noqa: BLE001 - a dead source is not an answer
        return []
    return [{
        "title": hit.get("title", ""),
        "snippet": _strip(hit.get("snippet", ""))[:300],
        "url": f"https://{lang}.wikipedia.org/wiki/{quote(hit.get('title', '').replace(' ', '_'))}",
        "lang": lang,
        "source": f"Wikipedia ({lang})",
    } for hit in hits]


def wiki_direct(query: str, lang: str) -> dict | None:
    """The page whose title is the query itself, if one exists."""
    params = {
        "action": "query", "titles": query, "redirects": 1,
        "format": "json", "origin": "*",
    }
    try:
        response = requests.get(f"https://{lang}.wikipedia.org/w/api.php",
                                params=params, headers=UA, timeout=TIMEOUT)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
    except Exception:  # noqa: BLE001
        return None
    for page in pages.values():
        title = page.get("title", "")
        if title and "missing" not in page:
            return {
                "title": title,
                "snippet": "",
                "url": f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                "lang": lang,
                "source": f"Wikipedia ({lang})",
            }
    return None


def _score(item: dict, query: str) -> int:
    """How well a hit answers the query: the closer the title, the higher."""
    title = (item.get("title") or "").lower()
    want = query.lower().strip()
    if title == want:
        return 3
    if want and (title.startswith(want) or want.startswith(title)):
        return 2
    words = [w for w in re.split(r"\W+", want) if len(w) > 3]
    if words and sum(1 for w in words if w in title) >= max(1, len(words) // 2):
        return 1
    return 0


def search(query: str, limit: int = 3, langs: tuple[str, ...] = WIKI_LANGS) -> list[dict]:
    query = (query or "").strip()
    if not query:
        return []
    found: list[dict] = []
    seen: set[str] = set()
    for lang in langs:
        direct = wiki_direct(query, lang)
        if direct and direct["title"].lower() not in seen:
            seen.add(direct["title"].lower())
            found.append(direct)
        for item in wiki_search(query, lang, limit=limit + 2):
            key = item["title"].lower()
            if key in seen:
                continue
            seen.add(key)
            found.append(item)
        if len(found) >= limit:
            break
    # best title match first, then keep the order the source returned
    found.sort(key=lambda item: -_score(item, query))
    return found[:limit]


def wiki_summary(title: str, lang: str) -> str:
    slug = quote(unquote(title).replace(" ", "_"), safe="")
    try:
        response = requests.get(
            f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{slug}",
            headers=UA, timeout=TIMEOUT)
        response.raise_for_status()
        return (response.json().get("extract") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def read(url: str, max_chars: int = 4000) -> str:
    """Fetch a page as readable text. Empty string when it cannot be read."""
    url = (url or "").strip()
    if not re.match(r"^https?://", url):
        return ""
    try:
        response = requests.get("https://r.jina.ai/" + url, headers=UA, timeout=(6, 25))
        if response.ok:
            text = re.sub(r"^(Title|URL Source|Published Time|Markdown Content):.*$",
                          "", response.text, flags=re.M)
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            if len(text) > 120:
                return text[:max_chars]
    except Exception:  # noqa: BLE001 - fall through to a raw fetch
        pass
    try:
        response = requests.get(url, headers=UA, timeout=TIMEOUT)
        response.raise_for_status()
        text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", response.text)
        return _strip(text)[:max_chars]
    except Exception:  # noqa: BLE001
        return ""


def research(query: str, limit: int = 3, read_top: int = 2,
             langs: tuple[str, ...] = WIKI_LANGS) -> tuple[list[dict], str]:
    """Search, then read the top hits. Returns (results, evidence_block)."""
    results = search(query, limit=limit, langs=langs)
    if not results:
        return [], ""
    blocks = []
    for item in results[:read_top]:
        body = wiki_summary(item["title"], item["lang"]) or item["snippet"]
        if body:
            blocks.append(f"### {item['title']} - {item['url']}\n{body[:1500]}")
    return results, "\n\n".join(blocks)


def weather(place: str) -> str:
    """Current weather for a place, keyless."""
    try:
        geo = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                           params={"name": place, "count": 1}, headers=UA, timeout=TIMEOUT)
        geo.raise_for_status()
        hits = geo.json().get("results") or []
        if not hits:
            return ""
        spot = hits[0]
        forecast = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": spot["latitude"], "longitude": spot["longitude"],
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "timezone": "auto", "forecast_days": 2},
            headers=UA, timeout=TIMEOUT)
        forecast.raise_for_status()
        data = forecast.json()
        now = data.get("current", {})
        daily = data.get("daily", {})
        return (f"{spot.get('name')}, {spot.get('country')}: now {now.get('temperature_2m')}C, "
                f"humidity {now.get('relative_humidity_2m')}%, wind {now.get('wind_speed_10m')} km/h; "
                f"today {daily.get('temperature_2m_min', ['?'])[0]}C to "
                f"{daily.get('temperature_2m_max', ['?'])[0]}C.")
    except Exception:  # noqa: BLE001
        return ""
