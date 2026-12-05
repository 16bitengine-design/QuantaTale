"""Batch preview authoring: many topics, each with its own ladder script and planned spec.

For every proposed topic the pages are fetched (at least two independent publishers), ``write_ladder`` drafts and gates a
ladder script in the reference-video style, and an accepted topic is written to ``<previews_dir>/<slug>/script.json`` and
``spec.json``. Previews never touch the topic library or the publishing ledger: they are samples to judge against the
reference quality, and publishing stays off until the owner says the quality matches.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from factflow.ladder_structure import check_video_seconds
from factflow.ladder_writer import write_ladder
from factflow.llm_providers import AllProvidersFailed, ProviderChain
from factflow.workshop_models import MODELS, model_for_subject
from factflow.topic_authoring import (subject_of, Fetcher, _norm, check_duplicate_subject, default_fetcher, fetch_passages, propose_topics, slugify)


def _preview_dirs(previews_dir: Path) -> list[Path]:
    return sorted(p for p in previews_dir.glob("*/spec.json")) if previews_dir.exists() else []


def used_preview_urls(previews_dir: Path) -> set[str]:
    used: set[str] = set()
    for path in _preview_dirs(previews_dir):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        used.update(str(s.get("url")) for s in data.get("sources", []) if isinstance(s, dict) and s.get("url"))
    return used


def preview_titles(previews_dir: Path) -> set[str]:
    titles: set[str] = set()
    for path in _preview_dirs(previews_dir):
        try:
            titles.add(str(json.loads(path.read_text(encoding="utf-8")).get("title", "")))
        except (OSError, ValueError):
            continue
    return {t for t in titles if t}


def author_previews(chain: ProviderChain, registry: dict[str, Any], previews_dir: Path, *, count: int = 3,
                    fetcher: Fetcher = default_fetcher, seeds: list[dict[str, str]] | None = None,
                    existing_titles: set[str] | None = None, max_attempts: int | None = None) -> dict[str, Any]:
    """Write up to ``count`` gated preview topics; returns a report of accepted and rejected topics."""
    previews_dir = Path(previews_dir)
    report: dict[str, Any] = {"accepted": [], "rejected": [], "provider_usage": {}}
    titles = {_norm(t) for t in (existing_titles or set()) | preview_titles(previews_dir)}
    if seeds is not None:
        used = used_preview_urls(previews_dir)
        seeds = [s for s in seeds if s["url"] not in used]
        if len({s["group"] for s in seeds}) < 2:
            report["note"] = "no unused verified pages left in the source seeds; run the source probe and add more"
            return report
    budget = max_attempts or count * 3
    try:
        proposals = propose_topics(chain, sorted(titles), budget, seeds)
    except AllProvidersFailed as exc:
        report["error"] = str(exc)
        return report
    for proposal in proposals[:budget]:
        if len(report["accepted"]) >= count:
            break
        question = str(proposal["question"])
        if seeds is not None:  # decide from the seed table, before spending fetches on pages that cannot give two groups
            group_of = {x["url"]: x["group"] for x in seeds}
            if len({group_of.get(str(u)) for u in proposal["source_urls"][:4]} - {None}) < 2:
                report["rejected"].append({"question": question, "reason": "proposed pages come from fewer than two independent seed groups"})
                continue
        sources, groups, why = [], set(), []
        for url in proposal["source_urls"][:4]:
            page = fetch_passages(str(url), registry, fetcher, why)
            if page and page["url"] not in {s["url"] for s in sources}:
                sources.append(page)
                groups.add(page["group"])
        if len(groups) < 2:
            loaded = ", ".join(f"{pg['publisher']} ({pg['group']})" for pg in sources) or "none"
            report["rejected"].append({"question": question, "reason": (
                f"fewer than two independent publisher groups loaded; loaded: {loaded}" + (f"; failed: {'; '.join(why)[:200]}" if why else ""))})
            continue
        model = model_for_subject(subject_of([str(u) for u in proposal["source_urls"]], seeds)) if seeds is not None else None
        if seeds is not None and not model:
            report["rejected"].append({"question": question, "reason": "no topic model draws this subject yet; plain boxes would not explain it"})
            continue
        result = write_ladder(chain, question, sources, model)
        if not result["accepted"]:
            report["rejected"].append({"question": question, "reason": "; ".join(result["problems"])[:400]})
            if any(p.startswith("no model available") for p in result["problems"]):
                report["error"] = result["problems"][0]
                break
            continue
        title = str(result["script"].get("title", question))
        dup = check_duplicate_subject(title, titles)
        if dup:
            report["rejected"].append({"question": question, "reason": "; ".join(dup)})
            continue
        folder = _save_preview(previews_dir, title, result)
        titles.add(_norm(title))
        report["accepted"].append({"title": title, "folder": folder.as_posix(), "world": result["spec"].get("world"),
                                   "attempts": result["attempts"]})
    report["provider_usage"] = dict(chain.usage)
    return report


def _save_preview(previews_dir: Path, title: str, result: dict[str, Any]) -> Path:
    slug = slugify(title)
    folder = previews_dir / slug
    n = 2
    while folder.exists():
        folder, n = previews_dir / f"{slug}-{n}", n + 1
    folder.mkdir(parents=True)
    for name, data in (("script.json", result["script"]), ("spec.json", result["spec"])):
        (folder / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return folder


def catalog_model_for(question: str) -> str | None:
    """A catalog model whose name or ``best_for`` words the question uses, else None (then a model is designed for it)."""
    from factflow.topic_discovery import keywords
    words = set(keywords(question))
    best, score = None, 0
    for name, m in MODELS.items():
        if m.get("source") == "designed":
            continue
        terms = set(keywords(name + " " + m.get("best_for", "")))
        hits = len(words & terms)
        if hits > score:
            best, score = name, hits
    return best


def author_requested(chain: ProviderChain, registry: dict[str, Any], previews_dir: Path, questions: list[str], *,
                     get_json=None, fetcher: Fetcher = default_fetcher) -> dict[str, Any]:
    """Preview topics for questions the owner asks for, any subject: sources are discovered, a catalog model is used when one fits
    and a model is designed otherwise, then the same writer gates apply. Every failure is reported with its reason."""
    from factflow.model_design import design_model
    from factflow.topic_discovery import discover_sources, http_json
    previews_dir = Path(previews_dir)
    report: dict[str, Any] = {"accepted": [], "rejected": [], "provider_usage": {}}
    titles = {_norm(t) for t in preview_titles(previews_dir)}
    for question in questions:
        found = discover_sources(question, registry, get_json=get_json or http_json, fetcher=fetcher)
        if len(found["groups"]) < 2:
            report["rejected"].append({"question": question, "reason": f"fewer than two independent publisher groups found ({', '.join(found['groups']) or 'none'}); " + " | ".join(found["notes"])[:500]})
            continue
        try:
            model = catalog_model_for(question)
            designed = None
            if model is None:
                designed = design_model(chain, question, found["sources"])
                if designed["problems"]:
                    report["rejected"].append({"question": question, "reason": "model design failed: " + "; ".join(designed["problems"])[:400]})
                    continue
                model = designed["name"]
            result = write_ladder(chain, question, found["sources"], model)
        except AllProvidersFailed as exc:
            report["rejected"].append({"question": question, "reason": f"no model available: {exc}"})
            report["error"] = str(exc)
            break
        if not result["accepted"]:
            report["rejected"].append({"question": question, "reason": "; ".join(result["problems"])[:900]})
            continue
        title = str(result["script"].get("title", question))
        dup = check_duplicate_subject(title, titles)
        if dup:
            report["rejected"].append({"question": question, "reason": "; ".join(dup)})
            continue
        folder = _save_preview(previews_dir, title, result)
        if designed:
            (folder / "model.json").write_text(json.dumps(designed["design"], indent=2) + "\n", encoding="utf-8")
        titles.add(_norm(title))
        report["accepted"].append({"title": title, "folder": folder.as_posix(), "world": result["spec"].get("world"),
                                   "attempts": result["attempts"], "model": model, "model_source": "designed" if designed else "catalog"})
    report["provider_usage"] = dict(chain.usage)
    return report


def render_previews(previews_dir: Path, output_dir: Path, render=None) -> dict[str, Any]:
    """Render every ``<previews_dir>/<slug>/spec.json`` to ``<output_dir>/<slug>/``. One failure never hides the others:
    each topic is reported as rendered or failed with its error."""
    if render is None:
        from factflow.video_render import render_sample_video as render
    report: dict[str, Any] = {"rendered": [], "failed": []}
    for spec_path in _preview_dirs(Path(previews_dir)):
        slug = spec_path.parent.name
        started = time.monotonic()
        try:
            result = render(spec_path, Path(output_dir) / slug)
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            report["failed"].append({"topic": slug, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
            continue
        seconds = result["duration_seconds"]
        estimated = (json.loads(spec_path.read_text(encoding="utf-8")) or {}).get("estimated_seconds")
        late = check_video_seconds(seconds)  # the measured length is the authority; the script-stage estimate only predicts it
        if late:
            report["failed"].append({"topic": slug, "error": late[0], "video": str(result["video"]), "estimated_seconds": estimated})
            continue
        report["rendered"].append({"topic": slug, "video": str(result["video"]), "duration_seconds": seconds, "estimated_seconds": estimated,
                                   "render_seconds": round(time.monotonic() - started, 1)})
    return report
