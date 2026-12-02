"""Label tags and number pills in the reference-video look (docs/reference-videos.md, signature items 4 and 5).

* ``label``: a rounded, bold, all-caps tag in the lower third, tilted a couple of degrees, with a dark outline and
  soft shadow. Colour carries meaning (``tone``): ``part`` yellow for a named part ("THE COFFERDAM"), ``quantity``
  light blue for an amount ("20,000 CONTAINERS"), ``state`` white for a condition ("EMPTY"). ``icon: "rewind"``
  adds the flashback marker.
* ``figure``: a dark pill with a big number and a small unit ("15" + "blinks / min").

Both are ordinary beat overlays, so they share the topic-dependent restraint (at most a third of the beats) and the
source rule: text containing a number needs an https ``source``. A beat may also carry the shorthand
``"tag": "THE COFFERDAM"`` (produced by the script stage from "That's the cofferdam."), which is shown as a
``part`` label.

Drawing is deterministic: the same state always produces the same pixels.
"""
from __future__ import annotations

from typing import Any

TONES = {"part": (255, 214, 64), "quantity": (150, 200, 255), "state": (255, 255, 255)}
INK, OUTLINE = (28, 28, 38), (22, 22, 32)
PILL = (24, 28, 44)
ICONS = ("rewind",)
MAX_LABEL_CHARS = 28
LABEL_Y, FIGURE_Y, TILT = 0.70, 0.58, 2.0  # fractions of frame height, degrees
SPRITE_KINDS = ("label", "figure")


def effective_overlay(beat: dict[str, Any]) -> dict[str, Any] | None:
    """The beat's overlay, or a ``part`` label made from its ``tag`` hint."""
    overlay = beat.get("overlay")
    if isinstance(overlay, dict):
        return overlay
    tag = beat.get("tag")
    if isinstance(tag, str) and tag.strip():
        return {"kind": "label", "tone": "part", "text": tag.strip().upper()}
    return None


def check_label_overlay(ov: dict[str, Any], where: str) -> list[str]:
    problems: list[str] = []
    text = str(ov.get("text", "")).strip()
    if ov.get("kind") == "label":
        if ov.get("tone", "part") not in TONES:
            problems.append(f"{where} label tone must be one of {', '.join(TONES)}.")
        if len(text) > MAX_LABEL_CHARS:
            problems.append(f"{where} label text is {len(text)} characters; keep tags to {MAX_LABEL_CHARS} or fewer.")
        if ov.get("icon") is not None and ov["icon"] not in ICONS:
            problems.append(f"{where} label icon must be one of {', '.join(ICONS)}.")
    else:
        number = str(ov.get("number", "")).strip()
        if not number:
            problems.append(f"{where} figure needs a 'number' (the big text).")
        elif number not in text:
            problems.append(f"{where} figure text must contain its number '{number}'.")
        if len(str(ov.get("unit", ""))) > MAX_LABEL_CHARS:
            problems.append(f"{where} figure unit is too long.")
    return problems


def check_tag_hint(beat: dict[str, Any], where: str) -> list[str]:
    tag = beat.get("tag")
    if tag is None:
        return []
    if not isinstance(tag, str) or not tag.strip() or len(tag) > MAX_LABEL_CHARS:
        return [f"{where}: 'tag' must be text of at most {MAX_LABEL_CHARS} characters."]
    if any(ch.isdigit() for ch in tag) and not isinstance(beat.get("overlay"), dict):
        return [f"{where}: a tag with a number is a figure; write it as an overlay with an https 'source'."]
    return []


def _back(x: float) -> float:
    """Ease-out with a small overshoot, for the pop-in."""
    x = max(0.0, min(1.0, x)) - 1.0
    return 1.0 + 2.2 * x ** 3 + 1.2 * x ** 2


def _rewind(d: Any, x: float, cy: float, h: float, fill: Any) -> float:
    w = h * 0.5
    for k in range(2):
        left = x + k * w
        d.polygon([(left + w, cy - h / 2), (left + w, cy + h / 2), (left, cy)], fill=fill)
    return 2 * w + h * 0.35


def sprite_layer(ov: dict[str, Any], size: tuple[int, int], fonts: dict[str, Any]) -> Any:
    """A full-frame RGBA layer holding the tag or pill (alpha is applied by the caller)."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = size
    u = W / 720
    text = str(ov.get("text", "")).strip()
    is_label = ov["kind"] == "label"
    pad_x, pad_y = (34 * u, 18 * u) if is_label else (40 * u, 14 * u)
    scratch = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    if is_label:
        font = fonts["tag"]
        icon_w = 0.0
        text_w = scratch.textlength(text, font=font)
        h = font.size * 1.25 + 2 * pad_y
        if ov.get("icon") == "rewind":
            icon_w = font.size * 1.35
        w = text_w + icon_w + 2 * pad_x
    else:
        number, unit = str(ov["number"]), str(ov.get("unit", ""))
        nw = scratch.textlength(number, font=fonts["figure_num"])
        uw = scratch.textlength(unit, font=fonts["figure_unit"]) if unit else 0.0
        w = nw + (22 * u + uw if unit else 0) + 2 * pad_x
        h = fonts["figure_num"].size * 1.1 + 2 * pad_y
    margin = 30 * u
    sw, sh = int(w + 2 * margin), int(h + 2 * margin)
    sprite = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    box = (margin, margin, margin + w, margin + h)
    radius = h * (0.28 if is_label else 0.5)
    ImageDraw.Draw(shadow).rounded_rectangle((box[0], box[1] + 7 * u, box[2], box[3] + 7 * u), radius=radius, fill=(0, 0, 0, 110))
    shadow = shadow.filter(ImageFilter.GaussianBlur(6 * u))
    d = ImageDraw.Draw(sprite)
    if is_label:
        fill = TONES.get(ov.get("tone", "part"), TONES["part"])
        d.rounded_rectangle(box, radius=radius, fill=(*fill, 255), outline=(*OUTLINE, 255), width=max(3, round(4 * u)))
        cx, cy = margin + w / 2, margin + h / 2
        x = margin + pad_x
        if icon_w:
            x += _rewind(d, x, cy, font.size * 0.8, (*INK, 255))
        d.text((x, cy), text, font=font, fill=(*INK, 255), anchor="lm")
    else:
        d.rounded_rectangle(box, radius=radius, fill=(*PILL, 235), outline=(255, 255, 255, 60), width=max(1, round(2 * u)))
        cy = margin + h / 2
        x = margin + pad_x
        d.text((x, cy), number, font=fonts["figure_num"], fill=(255, 255, 255, 255), anchor="lm")
        if unit:
            d.text((x + nw + 22 * u, cy + 8 * u), unit, font=fonts["figure_unit"], fill=(210, 220, 240, 255), anchor="lm")
    sprite = Image.alpha_composite(shadow, sprite)
    scale = 0.65 + 0.35 * _back(ov["fill"] * 1.6)
    angle = TILT if is_label else 0.0
    if angle:
        sprite = sprite.rotate(angle, resample=Image.BICUBIC, expand=True)
    if abs(scale - 1) > 0.002:
        sprite = sprite.resize((max(1, round(sprite.width * scale)), max(1, round(sprite.height * scale))), Image.LANCZOS)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    cy_frac = LABEL_Y if is_label else FIGURE_Y
    layer.alpha_composite(sprite, (max(0, round((W - sprite.width) / 2)), max(0, round(H * cy_frac - sprite.height / 2))))
    return layer
