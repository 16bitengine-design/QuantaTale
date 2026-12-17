"""Fetch one openly licensed Commons picture per beat so every beat can show what it talks about.

Beats ask for a picture with ``visual.picture.query``. The best usable Commons result is downloaded
(only licences on the allow-list survive ``parse_candidates``) and recorded in a manifest with its
credit, licence and source page for the human reviewer. A beat with no usable picture simply keeps
its icon scene; nothing is invented.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any, Callable

from factflow.documentary_images import USER_AGENT, default_fetcher, parse_candidates, search_url

Downloader = Callable[[str], bytes]


def default_downloader(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - Commons https host
        return response.read()


def beat_key(chapter_index: int, beat_index: int) -> str:
    return f"{chapter_index}:{beat_index}"


def fetch_pictures(script: dict[str, Any], dest: str | Path, fetcher=default_fetcher,
                   downloader: Downloader = default_downloader) -> dict[str, Any]:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {}
    missing: list[str] = []
    for ci, chapter in enumerate(script.get("chapters", [])):
        for bi, beat in enumerate(chapter.get("beats", [])):
            query = ((beat.get("visual") or {}).get("picture") or {}).get("query")
            if not query:
                continue
            key = beat_key(ci, bi)
            try:
                candidates = [c for c in parse_candidates(fetcher(search_url(query, 12)))
                              if str(c.get("image_url", "")).lower().split("?")[0].endswith((".jpg", ".jpeg", ".png"))]
                if not candidates:
                    missing.append(f"{key} {query!r}: no openly licensed result")
                    continue
                chosen = candidates[0]
                path = dest / f"beat-{ci}-{bi}.img"
                path.write_bytes(downloader(chosen["image_url"]))
                manifest[key] = {"path": str(path), "query": query, "title": chosen["title"],
                                 "credit": chosen["image"]["credit"], "license": chosen["image"]["license"],
                                 "source_page": chosen["image"]["source_page"],
                                 "review_status": "candidate_requires_human_check"}
            except (OSError, ValueError) as exc:
                missing.append(f"{key} {query!r}: {exc}")
    (dest / "manifest.json").write_text(json.dumps({"pictures": manifest, "missing": missing}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"pictures": manifest, "missing": missing}


def load_manifest(dest: str | Path) -> dict[str, Any]:
    path = Path(dest) / "manifest.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("pictures", {})
