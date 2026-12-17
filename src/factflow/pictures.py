"""Fetch one openly licensed Commons picture per beat so every beat can show what it talks about.

Beats ask for a picture with ``visual.picture.query``. The best usable Commons result is downloaded
(only licences on the allow-list survive ``parse_candidates``) and recorded in a manifest with its
credit, licence and source page for the human reviewer. A beat with no usable picture simply keeps
its icon scene; nothing is invented.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

from factflow.documentary_images import USER_AGENT, default_fetcher, parse_candidates, search_url

Downloader = Callable[[str], bytes]
Generator = Callable[..., bytes]

STYLE_SUFFIX = ", flat 2D cartoon illustration, bold black outlines, simple cel shading, no text, no people"
SCENE_SUFFIX = ", flat 2D cartoon illustration, bold black outlines, simple cel shading, no text, simplified stylised figures with plain faces, not realistic likenesses"


LOCAL_MODEL = "nota-ai/bk-sdm-small"  # small Stable Diffusion; CreativeML OpenRAIL-M licence
_pipeline: Any = None


def local_generator(prompt: str, model: str = LOCAL_MODEL, steps: int = 25, suffix: str = STYLE_SUFFIX) -> bytes:
    """Open-source model on the runner's CPU: no outside service. Needs the ``images`` extra; first use downloads the weights."""
    global _pipeline
    import io

    if _pipeline is None:
        from diffusers import StableDiffusionPipeline  # lazy: heavy optional dependency

        _pipeline = StableDiffusionPipeline.from_pretrained(model)  # keep the safety checker on
        _pipeline.set_progress_bar_config(disable=True)
    image = _pipeline(prompt + suffix, num_inference_steps=steps, width=512, height=384).images[0]
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def get_generator(engine: str) -> "Generator":
    if engine == "local":
        return local_generator
    if engine == "hosted":
        return default_generator
    raise ValueError(f"unknown image engine {engine!r}; use 'local' or 'hosted'")


def default_generator(prompt: str, suffix: str = STYLE_SUFFIX) -> bytes:
    """Free, key-less image service (Pollinations). A hosted service with no guarantees: swap it via ``generator``."""
    import urllib.parse

    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt + suffix) + "?width=1024&height=768&nologo=true"
    return default_downloader(url)


def default_downloader(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - Commons https host
        return response.read()


BAD_WORDS = ("stamp", "flag", "signature", "autograph", "logo", "coat of arms", "banner", "grave", "calle")


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in {"the", "file", "and", "jpg", "uganda"}}


def rank(candidates: list[dict[str, Any]], queries: list[str]) -> list[dict[str, Any]]:
    """Best first: title words that match the queries, photos over drawings, no stamps/flags/signatures."""
    wanted = set().union(*(_tokens(q) for q in queries)) or set()

    def score(c: dict[str, Any]) -> float:
        title = c["title"].lower()
        hits = len(wanted & _tokens(title))
        penalty = 3 if any(w in title for w in BAD_WORDS) else 0
        return hits - penalty + (0.5 if title.endswith((".jpg", ".jpeg")) else 0)

    return sorted(candidates, key=score, reverse=True)


def _search(query: str, fetcher, attempts: int = 3, pause: float = 1.5) -> list[dict[str, Any]]:
    """Commons sometimes answers a busy burst with an empty result; retry before believing it."""
    for attempt in range(attempts):
        found = parse_candidates(fetcher(search_url(query, 40)))
        if found:
            return found
        if attempt < attempts - 1:
            time.sleep(pause * (attempt + 1))
    return []


def beat_key(chapter_index: int, beat_index: int) -> str:
    return f"{chapter_index}:{beat_index}"


def fetch_pictures(script: dict[str, Any], dest: str | Path, fetcher=default_fetcher,
                   downloader: Downloader = default_downloader, generator: Generator = default_generator) -> dict[str, Any]:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {}
    missing: list[str] = []
    for ci, chapter in enumerate(script.get("chapters", [])):
        for bi, beat in enumerate(chapter.get("beats", [])):
            spec = (beat.get("visual") or {}).get("picture") or {}
            query = spec.get("query")
            if not query:
                continue
            key = beat_key(ci, bi)
            path = dest / f"beat-{ci}-{bi}.img"
            if spec.get("ai_first"):
                _illustrate(spec, key, path, generator, manifest, missing)
                continue
            try:
                queries = [query] + list(spec.get("alt_queries", []))
                pool: dict[str, dict[str, Any]] = {}
                for q in queries:
                    for c in _search(q, fetcher):
                        if str(c.get("image_url", "")).lower().split("?")[0].endswith((".jpg", ".jpeg", ".png")):
                            pool.setdefault(c["title"], c)
                    if len(pool) >= 10:
                        break
                candidates = rank(list(pool.values()), queries)
                if not candidates:
                    missing.append(f"{key} {query!r}: no openly licensed result")
                    _illustrate(spec, key, path, generator, manifest, missing)
                    continue
                chosen = candidates[0]
                path.write_bytes(downloader(chosen["image_url"]))
                manifest[key] = {"path": str(path), "query": query, "title": chosen["title"],
                                 "credit": chosen["image"]["credit"], "license": chosen["image"]["license"],
                                 "source_page": chosen["image"]["source_page"],
                                 "review_status": "candidate_requires_human_check"}
            except (OSError, ValueError) as exc:
                missing.append(f"{key} {query!r}: {exc}")
                _illustrate(spec, key, path, generator, manifest, missing)
    (dest / "manifest.json").write_text(json.dumps({"pictures": manifest, "missing": missing}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"pictures": manifest, "missing": missing}


def _illustrate(spec: dict[str, Any], key: str, path: Path, generator: Generator,
                manifest: dict[str, Any], missing: list[str]) -> None:
    """Fallback: a labelled AI illustration, only when the script allowed one for a generic subject."""
    from factflow.documentary import AI_ILLUSTRATION_SUBJECTS

    prompt = spec.get("ai_prompt")
    if not prompt or spec.get("depicts") not in AI_ILLUSTRATION_SUBJECTS:
        return
    try:
        scene = spec.get("depicts") == "historical_scene"
        path.write_bytes(generator(prompt, suffix=SCENE_SUFFIX) if scene else generator(prompt))
    except (OSError, ValueError) as exc:
        missing.append(f"{key} AI illustration failed: {exc}")
        return
    manifest[key] = {"path": str(path), "query": spec.get("query"), "title": "AI reconstruction" if scene else "AI illustration", "ai_generated": True,
                     "label": "AI RECONSTRUCTION" if scene else "AI ILLUSTRATION",
                     "credit": "AI-generated illustration, not a photograph", "license": "generated",
                     "source_page": None, "prompt": prompt, "review_status": "candidate_requires_human_check"}


def load_manifest(dest: str | Path) -> dict[str, Any]:
    path = Path(dest) / "manifest.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("pictures", {})
