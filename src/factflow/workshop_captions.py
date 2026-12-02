"""Caption v2 for the workshop scene (docs/video-direction.md, roll-out step 5).

Captions are the only text in the frame besides the optional topic overlays: no title, watermark, tagline or
label. Each beat's phrase is one caption of at most five words, centred in the top third. One key word can be
bold and, optionally, sit in a rounded selection box::

    beat = {"phrase": "But the lid pops once", "keyword": "pops", "box": true, ...}

State is a pure function of time and drawing is deterministic.
"""
from __future__ import annotations

import re
from typing import Any

from .workshop_overlays import BASE_WIDTH, BOLD, NAVY, REGULAR, WARM, WHITE, _accent

MAX_WORDS = 5
FADE_IN = 0.15
MAX_LINES = 2
ZONE = (70, 300)  # top third at 720 wide: captions live between these y values, overlays start at 330


def _word_key(word: str) -> str:
    return re.sub(r"[^\w'’°%]", "", word.casefold())


def check_captions(spec: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for i, beat in enumerate(spec.get("beats") or [], start=1):
        if not isinstance(beat, dict):
            continue
        words = [_word_key(w) for w in str(beat.get("phrase", "")).split()]
        if len(words) > MAX_WORDS:
            problems.append(f"beat {i}: captions show at most {MAX_WORDS} words at a time, got {len(words)}.")
        keyword = beat.get("keyword")
        if keyword is not None and _word_key(str(keyword)) not in words:
            problems.append(f"beat {i}: keyword '{keyword}' is not a word of the phrase.")
        if beat.get("box") and keyword is None:
            problems.append(f"beat {i}: 'box' needs a keyword.")
    return problems


def check_caption_coverage(spec: dict[str, Any]) -> list[str]:
    """Captions must cover the whole narration, in order, so the video stays understandable with the sound off."""
    narration = [_word_key(w) for w in str(spec.get("narration", "")).split()]
    phrases = [_word_key(w) for b in spec.get("beats") or [] if isinstance(b, dict) for w in str(b.get("phrase", "")).split()]
    narration, phrases = [w for w in narration if w], [w for w in phrases if w]
    if narration == phrases:
        return []
    at = next((i for i, (a, b) in enumerate(zip(narration, phrases)) if a != b), min(len(narration), len(phrases)))
    return [f"beat phrases do not cover the narration word for word; first difference at word {at + 1} "
            f"(narration: '{narration[at] if at < len(narration) else '<end>'}', "
            f"captions: '{phrases[at] if at < len(phrases) else '<end>'}')."]


def caption_state(spec: dict[str, Any], times: list[tuple[float, float]], t: float) -> dict[str, Any] | None:
    """The caption for the beat active at ``t`` (None before the first beat starts)."""
    active = max((i for i, (s, _) in enumerate(times) if s <= t), default=None)
    if active is None:
        return None
    beat = spec["beats"][active]
    phrase = str(beat.get("phrase", "")).strip()
    if not phrase:
        return None
    x = max(0.0, min(1.0, (t - times[active][0]) / FADE_IN))
    accent = (spec.get("theme") or {}).get("accent")
    return {"text": phrase, "keyword": beat.get("keyword"), "box": bool(beat.get("box")),
            "alpha": x * x * (3 - 2 * x), "color": accent}


def _layout(draw: Any, words: list[str], keyword: str, size: int, max_w: float) -> tuple[list[list[tuple[str, Any, float]]], int]:
    from PIL import ImageFont
    regular, bold = ImageFont.truetype(REGULAR, size), ImageFont.truetype(BOLD, size)
    space = draw.textlength(" ", font=bold)
    lines: list[list[tuple[str, Any, float]]] = [[]]
    used = 0.0
    for w in words:
        font = bold if keyword and _word_key(w) == keyword else regular
        width = draw.textlength(w, font=font)
        if lines[-1] and used + space + width > max_w:
            lines.append([])
            used = 0.0
        used += (space if lines[-1] else 0.0) + width
        lines[-1].append((w, font, width))
    return lines, size


def draw_caption(image: Any, state: dict[str, Any] | None) -> Any:
    """Return ``image`` (RGB) with the caption in the top third. The bottom of the frame is never touched."""
    from PIL import Image, ImageChops, ImageDraw
    if not state or state["alpha"] <= 0.001:
        return image
    W = image.width
    u = W / BASE_WIDTH
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    words = str(state["text"]).split()
    keyword = _word_key(str(state["keyword"])) if state.get("keyword") else ""
    max_w = W - 90 * u
    size = round(52 * u)
    while True:  # shrink until the phrase fits on at most two lines
        lines, _ = _layout(d, words, keyword, size, max_w)
        if len(lines) <= MAX_LINES or size <= round(28 * u):
            break
        size -= max(1, round(2 * u))
    line_h = size * 1.28
    block_h = line_h * len(lines)
    top = (ZONE[0] + ((ZONE[1] - ZONE[0]) - block_h / u) / 2) * u
    space = d.textlength(" ", font=lines[0][0][1])
    accent = _accent({"color": state.get("color")}) if state.get("color") else WARM
    for li, line in enumerate(lines):
        total = sum(w for _, _, w in line) + space * (len(line) - 1)
        x, cy = (W - total) / 2, top + li * line_h + line_h / 2
        for word, font, width in line:
            is_key = bool(keyword) and _word_key(word) == keyword
            if is_key and state.get("box"):
                pad = 10 * u
                d.rounded_rectangle((x - pad, cy - size * 0.62, x + width + pad, cy + size * 0.62), radius=12 * u, fill=(*accent, 255))
                d.text((x, cy), word, font=font, fill=(*NAVY, 255), anchor="lm")
            else:
                d.text((x, cy), word, font=font, fill=(*WHITE, 255), anchor="lm", stroke_width=max(2, round(3 * u)),
                       stroke_fill=(*NAVY, 235))
            x += width + space
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), Image.new("L", image.size, round(255 * state["alpha"]))))
    return Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")
