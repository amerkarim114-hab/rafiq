"""Image generation through a public keyless endpoint.

The visitor's own words become a detailed prompt, then the picture is fetched
and saved so the chat can show it.
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from urllib.parse import quote

import requests

ENDPOINT = "https://image.pollinations.ai/prompt/"
UA = {"User-Agent": "RafiqChat/1.0"}
MAX_WAIT = 50  # seconds we are willing to sit on the free tier's queue
OUT_DIR = os.environ.get("RAFIQ_IMAGE_DIR", "/tmp/rafiq-images")

DETAIL = ("ultra detailed, high resolution, sharp focus, cinematic lighting, "
          "rich texture, professional composition")


def _headers() -> dict[str, str]:
    key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    headers = dict(UA)
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _wait_seconds(response) -> int:
    header = response.headers.get("Retry-After", "").strip()
    if header.isdigit():
        return int(header)
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        body = {}
    error = body.get("error") if isinstance(body, dict) else None
    text = str(error or body)
    found = re.search(r"every (\d+) seconds", text)
    return int(found.group(1)) if found else 45


def image_url(prompt: str, width: int = 1024, height: int = 1024,
              model: str = "flux", seed: int | None = None) -> str:
    prompt = (prompt or "").strip()[:800]
    url = (f"{ENDPOINT}{quote(prompt)}?width={width}&height={height}"
           f"&model={model}&nologo=true&enhance=true")
    return url + (f"&seed={seed}" if seed is not None else "")


def generate(prompt: str, width: int = 1024, height: int = 1024) -> tuple[str | None, str]:
    """Return (path_to_image, url). Path is None when generation failed."""
    prompt = (prompt or "").strip()
    if not prompt:
        return None, ""
    url = image_url(prompt, width=width, height=height)
    os.makedirs(OUT_DIR, exist_ok=True)
    name = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".jpg"
    path = os.path.join(OUT_DIR, name)
    if os.path.exists(path) and os.path.getsize(path) > 5000:
        return path, url
    for attempt in range(3):
        try:
            response = requests.get(url, headers=_headers(), timeout=(8, 120))
            if response.status_code in (402, 429):
                wait = min(_wait_seconds(response), MAX_WAIT)
                if attempt < 2 and wait <= MAX_WAIT:
                    time.sleep(wait + 1)
                    continue
                return None, url
            response.raise_for_status()
            if len(response.content) < 2000:
                return None, url
            with open(path, "wb") as handle:
                handle.write(response.content)
            return path, url
        except Exception:  # noqa: BLE001 - a failed picture is reported, never faked
            if attempt == 2:
                return None, url
            time.sleep(2)
    return None, url
