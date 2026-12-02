"""Overlay kit for the workshop scene (docs/video-direction.md, roll-out step 4).

Small, purposeful HUD elements that sit below the top-third captions: numbered chips, a gauge, a ratio meter,
a value tag, a counter and a progress bar. They use the QuantaTale holographic cyan so the brand stays
recognisable on top of the warm workshop world.

Like objects and effects, overlay *state* is a pure function of time (``overlay_states``) and drawing is
deterministic (``draw_overlays``). A beat shows its overlay from its start for ``hold`` beats (default 1)::

    beat["overlay"] = {"kind": "gauge", "value": 3050, "max": 6000, "text": "3,050 RPM", "label": "ENGINE",
                       "source": "https://...", "hold": 2}

Two further kinds, ``label`` (colour-coded name tag) and ``figure`` (number pill), live in ``workshop_labels`` and follow the
reference videos' look; a beat's ``tag`` hint is shorthand for a ``part`` label.

Every number shown needs an https ``source`` (enforced by ``beats.check_beats``); numbered ``chip`` overlays are
list markers, not facts, and are exempt.

Overlays are a menu, not a requirement. Use one only where the narration gives the viewer something to read off:
a quantity, a ratio, a sequence of numbered steps or a measurement. Many topics need none. To keep them purposeful,
``check_overlays`` allows overlays on at most a third of the beats, and the accent colour follows the topic
(``spec["theme"]["accent"]``, else a per-overlay ``color``, else the QuantaTale cyan as a neutral fallback).
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from .workshop_labels import SPRITE_KINDS, check_label_overlay, check_tag_hint, effective_overlay, sprite_layer

FADE_IN, FADE_OUT, FILL_SECONDS = 0.35, 0.25, 0.8
CYAN, WARM, WHITE, NAVY = (73, 226, 255), (255, 196, 110), (240, 250, 255), (8, 20, 44)
REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
BASE_WIDTH = 720  # all sizes below are for a 720-wide frame and scale with the real width
TOP = 330  # first row below the caption zone


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


MAX_OVERLAY_SHARE = 1 / 3  # overlays on more beats than this stop being purposeful


def check_overlays(spec: dict[str, Any]) -> list[str]:
    """Restraint, theme and kind-specific parameter checks (kinds, sources and numbers: beats.check_beats)."""
    problems: list[str] = []
    beats_list = [b for b in (spec.get("beats") or []) if isinstance(b, dict)]
    used = sum(1 for b in beats_list if effective_overlay(b) is not None)  # a "tag" hint counts as a label
    if beats_list and used > MAX_OVERLAY_SHARE * len(beats_list):
        problems.append(f"{used} of {len(beats_list)} beats have overlays; use them only where the narration gives a "
                        f"quantity, ratio, sequence or measurement (at most a third of the beats).")
    accent = (spec.get("theme") or {}).get("accent") if isinstance(spec.get("theme", {}), dict) else None
    if accent is not None and not re.match(r"^#[0-9a-fA-F]{6}$", str(accent)):
        problems.append("theme accent must look like #rrggbb.")
    for i, beat in enumerate(spec.get("beats") or [], start=1):
        if isinstance(beat, dict):
            problems += check_tag_hint(beat, f"beat {i}")
        ov = effective_overlay(beat) if isinstance(beat, dict) else None
        if not isinstance(ov, dict):
            continue
        kind, tag = ov.get("kind"), f"beat {i}: overlay"
        if not str(ov.get("text", "")).strip():
            problems.append(f"{tag} needs 'text'.")
        hold = ov.get("hold", 1)
        if not (isinstance(hold, int) and not isinstance(hold, bool) and 1 <= hold <= 6):
            problems.append(f"{tag} hold must be a whole number from 1 to 6.")
        if kind == "gauge" and not (_num(ov.get("value")) and _num(ov.get("max")) and ov["max"] > 0
                                    and 0 <= ov["value"] <= ov["max"]):
            problems.append(f"{tag} gauge needs value between 0 and a positive max.")
        elif kind == "counter" and not _num(ov.get("value")):
            problems.append(f"{tag} counter needs a numeric value.")
        elif kind == "bar" and not (_num(ov.get("value")) and 0 <= ov["value"] <= 1):
            problems.append(f"{tag} bar value must be between 0 and 1.")
        elif kind in SPRITE_KINDS:
            problems += check_label_overlay(ov, tag)
        elif kind == "ratio" and not (_num(ov.get("a")) and _num(ov.get("b")) and ov["a"] > 0 and ov["b"] > 0):
            problems.append(f"{tag} ratio needs positive a and b.")
    return problems


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def overlay_states(spec: dict[str, Any], times: list[tuple[float, float]], t: float) -> list[dict[str, Any]]:
    """Overlays visible at ``t``: the overlay plus ``alpha`` (fade) and ``fill`` (0-1 animation of its value)."""
    beats, out = spec["beats"], []
    for i, beat in enumerate(beats):
        ov = effective_overlay(beat)
        if not isinstance(ov, dict):
            continue
        start = times[i][0]
        end = times[min(len(beats) - 1, i + int(ov.get("hold", 1)) - 1)][1]
        if not start <= t <= end:
            continue
        alpha = min(_ease((t - start) / FADE_IN), _ease((end - t) / FADE_OUT))
        if alpha > 0.001:
            accent = (spec.get("theme") or {}).get("accent")
            item = {"color": accent, **ov} if accent and "color" not in ov else dict(ov)  # topic colour unless overridden
            out.append({**item, "alpha": alpha, "fill": _ease((t - start) / FILL_SECONDS)})
    return out


def load_overlay_fonts(width: int = BASE_WIDTH) -> dict[str, Any]:
    from PIL import ImageFont
    if not (Path(REGULAR).is_file() and Path(BOLD).is_file()):
        raise RuntimeError("DejaVu fonts are required for overlays; install fonts-dejavu-core.")
    u = width / BASE_WIDTH
    return {name: ImageFont.truetype(path, max(8, round(size * u))) for name, (path, size) in {
        "huge": (BOLD, 60), "big": (BOLD, 44), "text": (BOLD, 28), "label": (BOLD, 19), "small": (REGULAR, 18),
        "tag": (BOLD, 36), "figure_num": (BOLD, 66), "figure_unit": (BOLD, 26)}.items()}


def _fmt(value: float, decimals: int = 0) -> str:
    return f"{value:,.{decimals}f}"


def _panel(d: Any, box: tuple[float, float, float, float], u: float, accent: tuple[int, int, int]) -> None:
    d.rounded_rectangle(box, radius=round(18 * u), fill=(*NAVY, 190), outline=(*accent, 235), width=max(2, round(2 * u)))


def _centered(d: Any, xy: tuple[float, float], text: str, font: Any, fill: Any) -> None:
    d.text(xy, text, font=font, fill=fill, anchor="mm")


def _accent(ov: dict[str, Any]) -> tuple[int, int, int]:
    c = str(ov.get("color", ""))
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) if len(c) == 7 and c.startswith("#") else CYAN  # type: ignore[return-value]


def _draw_one(d: Any, ov: dict[str, Any], size: tuple[int, int], fonts: dict[str, Any]) -> None:
    W = size[0]
    u, kind, fill, accent = W / BASE_WIDTH, ov["kind"], ov["fill"], _accent(ov)
    margin, y0 = 40 * u, TOP * u
    label = str(ov.get("label", "")).upper()
    if kind == "chip":  # numbered step marker, left side
        r = 52 * u
        cx, cy = margin + r, y0 + r
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*NAVY, 200), outline=(*accent, 240), width=max(3, round(4 * u)))
        _centered(d, (cx, cy - 2 * u), str(ov["text"]), fonts["huge"], WHITE)
        if label:
            w = d.textlength(label, font=fonts["label"]) + 30 * u
            d.rounded_rectangle((cx - w / 2, cy + r + 8 * u, cx + w / 2, cy + r + 42 * u), radius=17 * u, fill=(*accent, 240))
            _centered(d, (cx, cy + r + 25 * u), label, fonts["label"], NAVY)
        return
    pw = {"tag": 0, "counter": 330, "ratio": 360, "gauge": 340, "bar": 380}[kind] * u
    text = str(ov["text"])
    if kind == "tag":
        pw = d.textlength(text, font=fonts["big"]) + 70 * u
    ph = {"tag": 84, "counter": 128, "ratio": 152, "gauge": 214, "bar": 112}[kind] * u
    x0, y1 = W - margin - pw, y0
    _panel(d, (x0, y1, x0 + pw, y1 + ph), u, accent)
    cx = x0 + pw / 2
    if label and kind != "tag":
        d.text((x0 + 22 * u, y1 + 12 * u), label, font=fonts["label"], fill=(*accent, 255))
    if kind == "tag":
        _centered(d, (cx, y1 + ph / 2), text, fonts["big"], WHITE)
    elif kind == "counter":
        shown = _fmt(float(ov["value"]) * fill, int(ov.get("decimals", 0)))
        _centered(d, (cx, y1 + ph * 0.55), f"{shown}", fonts["huge"], WHITE)
        if ov.get("unit"):
            d.text((x0 + pw - 22 * u, y1 + ph - 18 * u), str(ov["unit"]), font=fonts["small"], fill=(*accent, 255), anchor="rs")
    elif kind == "ratio":
        top, bottom = float(ov["a"]), float(ov["b"])
        _centered(d, (cx, y1 + 52 * u), text, fonts["big"], WHITE)
        bar_w, big = pw - 60 * u - (70 * u if (ov.get('a_label') or ov.get('b_label')) else 0), max(top, bottom)
        for row, (v, col, name) in enumerate(((top, accent, ov.get("a_label", "")), (bottom, WARM, ov.get("b_label", "")))):
            by = y1 + 96 * u + row * 24 * u
            d.rounded_rectangle((x0 + 30 * u, by, x0 + 30 * u + max(10 * u, bar_w * v / big * fill), by + 14 * u), radius=7 * u, fill=(*col, 245))
            if name:
                d.text((x0 + pw - 30 * u, by + 7 * u), str(name), font=fonts["small"], fill=WHITE, anchor="rm")
    elif kind == "gauge":
        gcx, gcy, gr = cx, y1 + 140 * u, 100 * u
        frac = float(ov["value"]) / float(ov["max"])
        d.arc((gcx - gr, gcy - gr, gcx + gr, gcy + gr), 180, 360, fill=(*WHITE, 90), width=max(6, round(12 * u)))
        d.arc((gcx - gr, gcy - gr, gcx + gr, gcy + gr), 180, 180 + 180 * frac * fill, fill=(*accent, 255), width=max(6, round(12 * u)))
        for k in range(0, 11):
            a = math.pi * (1 + k / 10)
            d.line((gcx + (gr - 20 * u) * math.cos(a), gcy + (gr - 20 * u) * math.sin(a),
                    gcx + (gr - 8 * u) * math.cos(a), gcy + (gr - 8 * u) * math.sin(a)), fill=(*WHITE, 200), width=max(2, round(2 * u)))
        a = math.pi * (1 + frac * fill)
        d.line((gcx, gcy, gcx + (gr - 24 * u) * math.cos(a), gcy + (gr - 24 * u) * math.sin(a)), fill=(*WARM, 255), width=max(4, round(5 * u)))
        d.ellipse((gcx - 8 * u, gcy - 8 * u, gcx + 8 * u, gcy + 8 * u), fill=(*WARM, 255))
        _centered(d, (gcx, gcy + 36 * u), text, fonts["text"], WHITE)
    elif kind == "bar":
        bx0, bx1, by = x0 + 24 * u, x0 + pw - 24 * u, y1 + 62 * u
        d.rounded_rectangle((bx0, by, bx1, by + 26 * u), radius=13 * u, fill=(*WHITE, 70))
        d.rounded_rectangle((bx0, by, bx0 + max(26 * u, (bx1 - bx0) * float(ov["value"]) * fill), by + 26 * u), radius=13 * u, fill=(*accent, 250))
        d.text((x0 + pw - 24 * u, y1 + 12 * u), text, font=fonts["label"], fill=WHITE, anchor="ra")


def draw_overlays(image: Any, states: list[dict[str, Any]], fonts: dict[str, Any] | None = None) -> Any:
    """Return ``image`` (RGB) with the overlay states composited on top. Drawing is deterministic."""
    from PIL import Image, ImageChops, ImageDraw
    if not states:
        return image
    fonts = fonts or load_overlay_fonts(image.width)
    base = image.convert("RGBA")
    for ov in states:
        if ov["kind"] in SPRITE_KINDS:
            layer = sprite_layer(ov, base.size, fonts)
        else:
            layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
            _draw_one(ImageDraw.Draw(layer), ov, base.size, fonts)
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), Image.new("L", base.size, round(255 * ov["alpha"]))))
        slide = round(14 * (base.width / BASE_WIDTH) * (1 - _ease(ov["fill"] * 3)))  # slides up slightly as it fades in
        base = Image.alpha_composite(base, ImageChops.offset(layer, 0, slide))
    return base.convert("RGB")
