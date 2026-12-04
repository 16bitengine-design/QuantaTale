"""Post title, description and hashtags for a video.

Owner rule: the first three keywords of the video title must appear in the description and must be the first three
hashtags. A keyword is a title word that carries meaning, so question words, articles and other glue words are skipped
("How does a microwave heat food?" gives microwave, heat, food).
"""
from __future__ import annotations

import re
from typing import Any

_GLUE = {
    "a", "an", "the", "and", "or", "but", "so", "of", "to", "in", "on", "at", "for", "with", "from", "by", "as", "into", "onto",
    "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these", "those", "your", "you", "our", "my", "their",
    "how", "why", "what", "when", "where", "which", "who", "whom", "does", "do", "did", "can", "could", "will", "would", "should",
    "we", "us", "i", "me", "he", "she", "they", "them", "his", "her", "him", "get", "gets", "happen", "happens",
    "really", "actually", "just", "than", "then", "there", "here", "about", "up", "out", "off", "not", "no", "vs",
}
EXTRA_TAGS = ("QuantaTale", "HowItWorks")


def title_keywords(title: str, count: int = 3) -> list[str]:
    """The first ``count`` meaningful words of a title, lower-case, in order, without repeats."""
    found: list[str] = []
    for word in re.findall(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*", title):
        clean = word.lower().replace("’", "'")
        if clean in _GLUE or len(clean) < 2 or clean in found:
            continue
        found.append(clean)
        if len(found) == count:
            break
    return found


def hashtag(word: str) -> str:
    return "#" + "".join(part.capitalize() for part in re.split(r"[^A-Za-z0-9]+", word) if part)


def build_description(title: str, summary: str, sources: list[tuple[str, str]] | None = None) -> str:
    """Description with every title keyword in it and the keywords as the first three hashtags.

    ``sources`` is a list of (publisher, url). The summary is used as written; any keyword it lacks is named in a short
    lead-in so the rule always holds.
    """
    keywords = title_keywords(title)
    text = " ".join(summary.split())
    missing = [k for k in keywords if not re.search(rf"\b{re.escape(k)}", text, re.I)]
    if missing:
        text = f"About {_join(missing)}. {text}".strip()
    parts = [text]
    if sources:
        parts.append("Sources: " + " and ".join(f"{p} {u}" for p, u in sources[:2]) + ".")
    tags = [hashtag(k) for k in keywords] + [f"#{t}" for t in EXTRA_TAGS]
    parts.append(" ".join(tags))
    return " ".join(parts)


def _join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def check_metadata(title: str, description: str) -> list[str]:
    """Problems with a post's title and description against the keyword rule; empty means it holds."""
    keywords = title_keywords(title)
    problems: list[str] = []
    if len(keywords) < 3:
        problems.append(f"The title needs at least three meaningful keywords, found {keywords}.")
        return problems
    for keyword in keywords:
        if not re.search(rf"\b{re.escape(keyword)}", description, re.I):
            problems.append(f"Title keyword '{keyword}' is missing from the description.")
    tags = re.findall(r"#\w+", description)
    expected = [hashtag(k) for k in keywords]
    if [t.lower() for t in tags[:3]] != [t.lower() for t in expected]:
        problems.append(f"The first three hashtags must be {' '.join(expected)}, found {' '.join(tags[:3]) or 'none'}.")
    return problems


def post_fields(title: str, summary: str, sources: list[tuple[str, str]] | None = None) -> dict[str, Any]:
    return {"post_title": f"{title} | QuantaTale", "post_description": build_description(title, summary, sources),
            "title_keywords": title_keywords(title)}
