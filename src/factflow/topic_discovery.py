"""Source discovery for any topic: from a plain question to pages of registered publishers.

Wikipedia is used only as a *lead*: its reference lists point at real publisher pages. Wikipedia text is never quoted or
cited. The leads are filtered to registry publishers (and institutional .edu/.gov domains), fetched, scored for how well
they talk about the topic, and kept only when at least two independent publisher groups remain.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Any, Callable

from factflow.fact_research import _publisher_for_url
from factflow.topic_authoring import default_fetcher, fetch_passages, Fetcher

API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "QuantaTaleResearchBot/0.1 (+https://github.com/16bitengine-design/QuantaTale)"
STOP = {"a", "an", "the", "of", "to", "in", "on", "and", "or", "is", "are", "do", "does", "how", "why", "what", "work", "works",
        "it", "its", "for", "with", "from", "by", "at", "as", "that", "this", "you", "your", "we", "can", "be"}
JsonGetter = Callable[[str], dict[str, Any]]


def http_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - fixed https host
        return json.loads(resp.read(2_000_000).decode("utf-8", "replace"))


def keywords(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2]


def _stem(word: str) -> str:
    return re.sub(r"(ing|es|s|ed)$", "", word) if len(word) > 4 else word


def relevance(page: dict[str, Any], topic_words: list[str]) -> float:
    """Share of the topic's keywords that the page's title and paragraphs mention (stem match)."""
    if not topic_words:
        return 0.0
    text = " ".join([page.get("title", "")] + page["paragraphs"]).lower()
    stems = {_stem(w) for w in re.findall(r"[a-z]+", text)}
    return sum(1 for w in topic_words if _stem(w) in stems) / len(topic_words)


def lead_vocabulary(question: str, get_json: JsonGetter = http_json, size: int = 14) -> list[str]:
    """Words the top Wikipedia article's introduction repeats (compressor, condenser ...): a lens for choosing pages that explain the
    mechanism. The words only rank pages; Wikipedia text is never quoted or used as evidence."""
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": " ".join(keywords(question)), "srlimit": 1, "format": "json"})
    hits = (get_json(f"{API}?{q}").get("query") or {}).get("search") or []
    if not hits:
        return []
    p = urllib.parse.urlencode({"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "titles": hits[0]["title"], "format": "json"})
    pages = (get_json(f"{API}?{p}").get("query") or {}).get("pages") or {}
    text = " ".join(str(v.get("extract", "")) for v in pages.values())
    counts: dict[str, int] = {}
    for w in keywords(text):
        if len(w) >= 6:
            counts[w] = counts.get(w, 0) + 1
    topic = set(keywords(question))
    return [w for w, c in sorted(counts.items(), key=lambda t: -t[1]) if c >= 2 and w not in topic][:size]


def mechanism_hits(page: dict[str, Any], vocabulary: list[str]) -> int:
    text = " ".join(page["paragraphs"]).lower()
    return sum(1 for w in vocabulary if w in text)


def wikipedia_leads(question: str, get_json: JsonGetter = http_json, pages: int = 6) -> list[str]:
    """External reference URLs found on the best-matching Wikipedia articles (leads only)."""
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": " ".join(keywords(question)), "srlimit": pages,
                                "format": "json"})
    hits = (get_json(f"{API}?{q}").get("query") or {}).get("search") or []
    urls: list[str] = []
    for hit in hits[:pages]:
        p = urllib.parse.urlencode({"action": "parse", "page": hit["title"], "prop": "externallinks", "format": "json"})
        for link in (get_json(f"{API}?{p}").get("parse") or {}).get("externallinks") or []:
            link = "https:" + link if link.startswith("//") else link
            if link.startswith("http") and link not in urls:
                urls.append(link)
    return urls


SUGGEST_SYSTEM = ("You suggest reading, you do not answer. Reply with JSON only: {\"urls\":[\"https://...\"]}. List up to 10 web pages from reputable "
                  "institutions (universities, government agencies, science museums, engineering and scientific societies, standards bodies) that "
                  "explain how the thing in the question works, step by step. Only pages you believe exist; never invent addresses.")


def suggested_urls(chain: Any, question: str) -> list[str]:
    """Leads from a language model. They are only addresses to try: each is fetched, must belong to a registered publisher and must talk
    about the topic, so a made-up address simply fails to load and is dropped."""
    try:
        reply = chain.complete_json(SUGGEST_SYSTEM, f"Question: {question}", max_tokens=700, temperature=0.2)
    except Exception:  # quota or network trouble: discovery goes on with the other leads
        return []
    return [u for u in (reply.get("urls") if isinstance(reply, dict) else None) or [] if isinstance(u, str) and u.startswith("https://")][:10]


def discover_sources(question: str, registry: dict[str, Any], *, get_json: JsonGetter = http_json, fetcher: Fetcher = default_fetcher,
                     max_pages: int = 5, min_relevance: float = 0.5, max_fetches: int = 30, extra_urls: list[str] | None = None,
                     chain: Any = None) -> dict[str, Any]:
    """``{"sources", "groups", "notes"}``. ``sources`` are fetched, relevant pages; usable only when ``groups`` has two or more."""
    notes: list[str] = []
    leads: list[str] = list(extra_urls or [])  # the owner's own pages come first
    try:
        leads += wikipedia_leads(question, get_json)
    except Exception as exc:  # network or API trouble is reported; the other leads still count
        notes.append(f"lead search failed: {type(exc).__name__}: {str(exc)[:150]}")
    if chain is not None:
        leads += suggested_urls(chain, question)
    candidates = [u for i, u in enumerate(leads) if u not in leads[:i] and _publisher_for_url(u, registry)]
    notes.append(f"{len(leads)} leads, {len(candidates)} from registered publishers")
    try:
        vocabulary = lead_vocabulary(question, get_json)
    except Exception:  # ranking aid only; discovery still works without it
        vocabulary = []
    words, scored, fetched = keywords(question), [], 0
    for url in candidates:
        if fetched >= max_fetches:
            break
        publisher = _publisher_for_url(url, registry)
        group = publisher.get("independence_group") or publisher.get("id")
        if sum(1 for s, _ in scored if s["group"] == group) >= 2:
            continue  # two pages from one publisher add no independence
        fetched += 1
        why: list[str] = []
        page = fetch_passages(url, registry, fetcher, why)
        if page is None:
            notes.append("; ".join(why)[:160])
            continue
        score = relevance(page, words) + mechanism_hits(page, vocabulary) / max(1, len(vocabulary)) + min(len(page["paragraphs"]), 30) / 300  # on-topic, explains the mechanism, has more to quote
        if relevance(page, words) < min_relevance:
            notes.append(f"{url}: off topic (relevance {relevance(page, words):.2f})")
            continue
        scored.append((page, score))
    scored.sort(key=lambda t: -t[1])
    sources, groups = [], []
    for page, _ in scored:
        if len(sources) < max_pages:
            sources.append(page)
            if page["group"] not in groups:
                groups.append(page["group"])
    return {"sources": sources, "groups": groups, "notes": notes}
