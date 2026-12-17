"""Find openly licensed archive images for a documentary episode.

Wikimedia Commons publishes the licence, author and credit text of every file, so a
candidate can be checked mechanically against ``ALLOWED_IMAGE_LICENSES``. A candidate
is only a lead: a person confirms the picture really shows what the narration says
before it goes into a script.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from typing import Any, Callable

from factflow.documentary import ALLOWED_IMAGE_LICENSES

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "QuantaTale/0.1 (https://github.com/16bitengine-design/QuantaTale; documentary image research)"
Fetcher = Callable[[str], dict[str, Any]]


def default_fetcher(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https host
        return json.loads(response.read().decode("utf-8"))


def search_url(query: str, limit: int = 20) -> str:
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": "6",
        "gsrsearch": query, "gsrlimit": str(limit), "prop": "imageinfo",
        "iiprop": "url|extmetadata|mime", "iiurlwidth": "1280",
    }
    return API + "?" + urllib.parse.urlencode(params)


def normalise_license(short_name: str) -> str | None:
    """Map a Commons licence label to an allowed licence id, or ``None`` if not allowed."""
    text = short_name.strip().lower().replace("_", " ")
    if text == "no restrictions":  # Flickr Commons / library scans released without known restrictions
        return "public-domain"
    if "public domain" in text or text in {"pd", "pdm"} or text.startswith("pd-"):
        return "public-domain"
    if text in {"cc0", "cc0 1.0"} or text.startswith("cc0"):
        return "CC0"
    match = re.fullmatch(r"cc[ -]by(?:[ -](sa))?[ -](\d\.\d)", text)
    if match:
        candidate = "CC-BY-" + ("SA-" if match.group(1) else "") + match.group(2)
        return candidate if candidate in ALLOWED_IMAGE_LICENSES else None
    return None


def _plain(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def parse_candidates(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn a Commons API response into usable candidates; unusable licences are dropped."""
    found: list[dict[str, Any]] = []
    for page in (payload.get("query", {}).get("pages") or {}).values():
        info = (page.get("imageinfo") or [None])[0]
        if not info or not str(info.get("mime", "")).startswith("image/"):
            continue
        meta = info.get("extmetadata") or {}
        licence = normalise_license(_plain((meta.get("LicenseShortName") or {}).get("value", "")))
        if licence is None:
            continue
        artist = _plain((meta.get("Artist") or {}).get("value", "")) or "Unknown author"
        found.append({
            "title": page.get("title", ""),
            "description": _plain((meta.get("ImageDescription") or {}).get("value", "")),
            "image_url": info.get("thumburl") or info.get("url"),
            "image": {
                "license": licence,
                "credit": f"{artist}, Wikimedia Commons, {licence}",
                "source_page": info.get("descriptionurl"),
            },
            "date_taken": _plain((meta.get("DateTimeOriginal") or {}).get("value", "")),
            "review_status": "candidate_requires_human_check",
        })
    return found


def find_images(queries: list[str], fetcher: Fetcher = default_fetcher, per_query: int = 20) -> dict[str, Any]:
    report: dict[str, Any] = {"queries": {}, "errors": {}}
    for query in queries:
        try:
            report["queries"][query] = parse_candidates(fetcher(search_url(query, per_query)))
        except (OSError, ValueError) as exc:
            report["errors"][query] = str(exc)
    return report


def diagnose(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Why each raw search hit was or was not usable (for the probe workflow)."""
    rows = []
    for page in (payload.get("query", {}).get("pages") or {}).values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        label = _plain((meta.get("LicenseShortName") or {}).get("value", ""))
        rows.append({"title": page.get("title", ""), "mime": str(info.get("mime", "")), "licence_label": label,
                     "usable": str(normalise_license(label) is not None and str(info.get("mime", "")).startswith("image/"))})
    return rows
