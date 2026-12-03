"""Caption v2 for the workshop scene (docs/video-direction.md, roll-out step 5).

Captions are the only text in the frame besides the optional topic overlays: no title, watermark, tagline or
label. Each beat's phrase is one caption of at most five words, centred in the top third. One key word can be
bold and, optionally, sit in a rounded selection box::

    beat = {"phrase": "But the lid pops once", "keyword": "pops", "box": true, ...}

Caption v3 (docs/reference-videos.md): words are revealed one after another, the text sits on a soft dark blur that
stays inside the top third, and the keyword box is a thin selection rectangle with square corner handles (topic
accent colour, default blue). State is a pure function of time and drawing is deterministic.
"""
from __future__ import annotations

import re
from typing import Any

from .workshop_overlays import BASE_WIDTH, BOLD, NAVY, REGULAR, WHITE, _accent

MAX_WORDS = 5
WORD_FADE = 0.12  # seconds for one word to fade in
REVEAL_MAX = 0.9  # a phrase is fully revealed within this long
BOX_BLUE = (80, 150, 255)
MAX_LINES = 2
ZONE = (70, 300)
TOP_LIMIT = 330  # the shade fades out before this row (overlays start here)
SHADE_INK = (10, 14, 24)  # top third at 720 wide: captions live between these y values, overlays start at 330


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


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def caption_state(spec: dict[str, Any], times: list[tuple[float, float]], t: float) -> dict[str, Any] | None:
    """The caption for the beat active at ``t`` (None before the first beat starts).

    Words are revealed one after another (``words`` holds each word's opacity); the reveal finishes within
    ``REVEAL_MAX`` seconds or 60 % of the beat, whichever is shorter. ``alpha`` is the first word's opacity.
    """
    active = max((i for i, (s, _) in enumerate(times) if s <= t), default=None)
    if active is None:
        return None
    beat = spec["beats"][active]
    phrase = str(beat.get("phrase", "")).strip()
    if not phrase:
        return None
    start, end = times[active]
    n = len(phrase.split())
    span = min(REVEAL_MAX, 0.6 * max(0.0, end - start))
    words = [_ease((t - start - span * k / n) / WORD_FADE) for k in range(n)]
    accent = (spec.get("theme") or {}).get("accent")
    return {"text": phrase, "keyword": beat.get("keyword"), "box": bool(beat.get("box")),
            "alpha": words[0], "words": words, "color": accent}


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


def _shade(size: tuple[int, int], block: tuple[float, float, float, float], u: float, strength: float) -> Any:
    """Soft dark blur behind the text so it reads on any background. Confined to the top-third band: it fades to
    nothing before the overlay area (TOP) and at the very top edge."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = size
    mask = Image.new("L", size, 0)
    x0, y0, x1, y1 = block
    ImageDraw.Draw(mask).rounded_rectangle((x0 - 24 * u, y0 - 22 * u, x1 + 24 * u, y1 + 22 * u), radius=40 * u, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(36 * u))
    top_edge, floor_end, floor_start = 30 * u, TOP_LIMIT * u, ZONE[1] * u
    rows = Image.new("L", (1, H), 0)
    for y in range(H):
        ramp_in = min(1.0, y / top_edge)
        ramp_out = 1.0 if y <= floor_start else max(0.0, (floor_end - y) / max(1.0, floor_end - floor_start))
        rows.putpixel((0, y), round(255 * ramp_in * ramp_out))
    from PIL import ImageChops
    mask = ImageChops.multiply(mask, rows.resize(size))
    mask = mask.point(lambda v: round(v * 0.45 * strength))
    layer = Image.new("RGBA", size, (*SHADE_INK, 0))
    layer.putalpha(mask)
    return layer


def _selection_box(d: Any, box: tuple[float, float, float, float], u: float, color: tuple[int, int, int], alpha: int) -> None:
    """Thin selection rectangle with small square corner handles, like a text-selection tool."""
    x0, y0, x1, y1 = box
    d.rectangle(box, outline=(*color, alpha), width=max(2, round(3 * u)))
    h = 8 * u
    for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        d.rectangle((cx - h / 2, cy - h / 2, cx + h / 2, cy + h / 2), fill=(*WHITE, alpha), outline=(*color, alpha), width=max(2, round(2 * u)))


def draw_caption(image: Any, state: dict[str, Any] | None) -> Any:
    """Return ``image`` (RGB) with the caption in the top third, on a soft dark blur, words revealed one by one.
    Nothing at or below the overlay area (``TOP``) is touched."""
    from PIL import Image, ImageDraw
    if not state or state["alpha"] <= 0.001:
        return image
    W = image.width
    u = W / BASE_WIDTH
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    words = str(state["text"]).split()
    opacity = list(state.get("words") or [state["alpha"]] * len(words))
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
    color = _accent({"color": state.get("color")}) if state.get("color") else BOX_BLUE
    widest = max(sum(w for _, _, w in line) + space * (len(line) - 1) for line in lines)
    shade = _shade(image.size, ((W - widest) / 2, top, (W + widest) / 2, top + block_h), u, sum(opacity) / len(opacity))  # the shade grows with the revealed words
    index = 0
    for li, line in enumerate(lines):
        total = sum(w for _, _, w in line) + space * (len(line) - 1)
        x, cy = (W - total) / 2, top + li * line_h + line_h / 2
        for word, font, width in line:
            a = round(255 * opacity[index])
            index += 1
            if a > 0:
                if keyword and _word_key(word) == keyword and state.get("box"):
                    pad = 12 * u
                    _selection_box(d, (x - pad, cy - size * 0.62, x + width + pad, cy + size * 0.62), u, color, a)
                d.text((x, cy), word, font=font, fill=(*WHITE, a), anchor="lm", stroke_width=max(2, round(3 * u)),
                       stroke_fill=(*NAVY, min(235, a)))
            x += width + space
    out = Image.alpha_composite(image.convert("RGBA"), shade)
    return Image.alpha_composite(out, layer).convert("RGB")
