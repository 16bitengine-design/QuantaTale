"""Fast 2D cartoon explainer renderer.

Draws every frame with Pillow: a consistent hooded, headphone-wearing avatar with bold
outlines and blocky cel shading, flat room or striped backdrops, crisp outlined icons and
UI mockups, snappy pop-in animation with impact effects, whip-pan transitions with motion
blur and thick kinetic text. Everything is a function of the scene and the time, so a
render is reproducible. Sober scenes (sensitive history) turn the loud effects down.
"""

from __future__ import annotations

import json
import math
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

STYLE_PATH = Path(__file__).resolve().parents[2] / "data" / "visual_style.json"
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def load_style(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or STYLE_PATH).read_text(encoding="utf-8"))


STYLE = load_style()
P = STYLE["palette"]


def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size)


def ease_out_back(x: float, bounce: float = 1.0) -> float:
    """0 -> 1 with an overshoot; the overshoot shrinks for sober scenes."""
    x = min(max(x, 0.0), 1.0)
    c1 = 1.70158 * bounce
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


class Canvas:
    """A drawing surface whose sizes scale with its width so both formats look alike."""

    def __init__(self, size: tuple[int, int]):
        self.w, self.h = size
        self.u = self.w / 1080  # one unit = 1px on the vertical format
        self.img = Image.new("RGB", size, P["paper"])
        self.d = ImageDraw.Draw(self.img)
        self.ow = max(3, round(STYLE["outline_px"] * self.u))

    def poly(self, pts, fill, outline=True):
        self.d.polygon(pts, fill=fill)
        if outline:
            self.d.line(list(pts) + [pts[0]], fill=P["ink"], width=self.ow, joint="curve")

    def rect(self, box, fill, radius=0):
        if radius:
            self.d.rounded_rectangle(box, radius=radius, fill=fill, outline=P["ink"], width=self.ow)
        else:
            self.d.rectangle(box, fill=fill, outline=P["ink"], width=self.ow)

    def oval(self, box, fill):
        self.d.ellipse(box, fill=fill, outline=P["ink"], width=self.ow)

    def line(self, pts, width=None, fill=None):
        self.d.line(pts, fill=fill or P["ink"], width=width or self.ow, joint="curve")


# --- backgrounds -----------------------------------------------------------------------------

def draw_background(c: Canvas, kind: str, t: float) -> None:
    if kind == "stripes":
        step = int(110 * c.u)
        for i in range(-2, c.w // step + c.h // step + 3):
            x = i * step - int((t * 40 * c.u) % (step * 2))
            c.d.polygon([(x, 0), (x + step, 0), (x + step - c.h, c.h), (x - c.h, c.h)],
                        fill=P["wall_stripe"] if i % 2 else P["wall"])
        return
    if kind == "solid":
        c.d.rectangle([0, 0, c.w, c.h], fill=P["accent"])
        return
    # room: flat wall, floor, window, shelf, desk -- semi-flat with a soft blur on the far wall
    wall = Image.new("RGB", (c.w, c.h), P["wall"])
    wd = ImageDraw.Draw(wall)
    win = [c.w * .08, c.h * .12, c.w * .42, c.h * .36]
    wd.rectangle(win, fill=P["sky"], outline=P["ink"], width=c.ow)
    wd.line([(win[0] + (win[2] - win[0]) / 2, win[1]), (win[0] + (win[2] - win[0]) / 2, win[3])], fill=P["ink"], width=c.ow)
    for i, col in enumerate((P["hoodie"], P["accent"], P["pop"], P["warn"], P["hoodie_shade"])):
        x = c.w * .58 + i * c.w * .075
        wd.rectangle([x, c.h * .2 - (i % 2) * 20 * c.u, x + c.w * .06, c.h * .27], fill=col, outline=P["ink"], width=c.ow)
    wd.rectangle([c.w * .54, c.h * .27, c.w * .96, c.h * .285], fill=P["floor"], outline=P["ink"], width=c.ow)
    c.img.paste(wall.filter(ImageFilter.GaussianBlur(2.2 * c.u)))
    c.d = ImageDraw.Draw(c.img)
    c.d.rectangle([0, c.h * .74, c.w, c.h], fill=P["floor"])
    c.line([(0, c.h * .74), (c.w, c.h * .74)])
    c.rect([c.w * .05, c.h * .66, c.w * .95, c.h * .7], P["accent_shade"])  # desk top


# --- avatar ----------------------------------------------------------------------------------

def draw_avatar(c: Canvas, cx: float, cy: float, scale: float, pose: str, t: float, talking: bool = True,
                tone: str = "lively") -> None:
    """The recurring host: hoodie, headphones, big readable face. cx, cy = centre of the head."""
    s = scale * c.u
    sway = math.sin(t * 5) * 6 * s * (0.4 if tone == "sober" else 1)
    cx += sway
    body_top = cy + 120 * s
    # body (hoodie) with blocky cel shade on the right side
    c.rect([cx - 170 * s, body_top, cx + 170 * s, body_top + 330 * s], P["hoodie"], radius=int(60 * s))
    c.d.polygon([(cx + 60 * s, body_top + 14 * s), (cx + 160 * s, body_top + 70 * s), (cx + 160 * s, body_top + 320 * s),
                 (cx + 60 * s, body_top + 320 * s)], fill=P["hoodie_shade"])
    c.rect([cx - 170 * s, body_top, cx + 170 * s, body_top + 330 * s], None, radius=int(60 * s)) if False else None
    c.rect([cx - 70 * s, body_top + 200 * s, cx + 70 * s, body_top + 270 * s], P["hoodie_shade"], radius=int(20 * s))  # pocket
    # hood behind head
    c.oval([cx - 150 * s, cy - 150 * s, cx + 150 * s, cy + 150 * s], P["hoodie_shade"])
    # arms
    arm_w = int(58 * s)
    left_hand = (cx - 250 * s, body_top + 250 * s)
    right_hand = (cx + 250 * s, body_top + 250 * s)
    if pose == "point":
        right_hand = (cx + 330 * s, body_top - 40 * s + math.sin(t * 8) * 10 * s)
    elif pose == "wave":
        right_hand = (cx + 260 * s, body_top - 80 * s + math.sin(t * 14) * 40 * s)
    elif pose == "shrug":
        left_hand = (cx - 260 * s, body_top + 60 * s)
        right_hand = (cx + 260 * s, body_top + 60 * s)
    elif pose == "think":
        right_hand = (cx + 70 * s, cy + 150 * s)
    for (sx, hand) in ((cx - 150 * s, left_hand), (cx + 150 * s, right_hand)):
        c.line([(sx, body_top + 60 * s), hand], width=arm_w + c.ow * 2, fill=P["ink"])
        c.line([(sx, body_top + 60 * s), hand], width=arm_w, fill=P["hoodie"])
        c.oval([hand[0] - 40 * s, hand[1] - 40 * s, hand[0] + 40 * s, hand[1] + 40 * s], P["skin"])
    # head
    c.oval([cx - 115 * s, cy - 125 * s, cx + 115 * s, cy + 120 * s], P["skin"])
    c.d.pieslice([cx - 115 * s, cy - 125 * s, cx + 115 * s, cy + 120 * s], -60, 70, fill=P["skin_shade"])
    c.oval([cx - 115 * s, cy - 125 * s, cx + 115 * s, cy + 120 * s], None) if False else None
    # headphones: band + ear cups
    c.d.arc([cx - 135 * s, cy - 165 * s, cx + 135 * s, cy + 70 * s], 180, 360, fill=P["ink"], width=int(26 * s))
    c.d.arc([cx - 135 * s, cy - 165 * s, cx + 135 * s, cy + 70 * s], 180, 360, fill=P["accent"], width=int(14 * s))
    for side in (-1, 1):
        c.rect([cx + side * 128 * s - 28 * s, cy - 30 * s, cx + side * 128 * s + 28 * s, cy + 55 * s], P["accent"], radius=int(18 * s))
    # eyes + brows
    blink = (t * 2.2) % 3 > 2.9
    look = {"think": -1, "point": 1}.get(pose, 0) * 8 * s
    for side in (-1, 1):
        ex = cx + side * 45 * s
        if blink:
            c.line([(ex - 20 * s, cy - 10 * s), (ex + 20 * s, cy - 10 * s)])
        else:
            c.oval([ex - 22 * s, cy - 35 * s, ex + 22 * s, cy + 15 * s], P["white"])
            c.d.ellipse([ex - 8 * s + look, cy - 22 * s, ex + 10 * s + look, cy - 2 * s], fill=P["ink"])
        raise_ = -14 * s if pose in ("shrug", "think") else 0
        c.line([(ex - 26 * s, cy - 52 * s + raise_), (ex + 26 * s, cy - 58 * s + raise_ * side)], width=int(10 * s))
    # mouth flaps while talking
    open_ = (math.sin(t * 16) + 1) / 2 if talking else 0
    my = cy + 62 * s
    if open_ > 0.35:
        c.d.ellipse([cx - 28 * s, my - 8 * s, cx + 28 * s, my + (14 + 30 * open_) * s], fill=P["ink"])
        c.d.ellipse([cx - 14 * s, my + 12 * s, cx + 14 * s, my + (14 + 26 * open_) * s], fill=P["hoodie"])
    else:
        c.line([(cx - 28 * s, my), (cx, my + 14 * s), (cx + 28 * s, my)], width=int(9 * s))


# --- icons and UI mockups ----------------------------------------------------------------------

def draw_icon(c: Canvas, kind: str, cx: float, cy: float, size: float, label: str = "") -> None:
    s = size * c.u / 2
    x0, y0, x1, y1 = cx - s, cy - s, cx + s, cy + s
    if kind == "calendar":
        c.rect([x0, y0 + s * .2, x1, y1], P["white"], radius=int(s * .15))
        c.rect([x0, y0 + s * .2, x1, y0 + s * .75], P["hoodie"], radius=int(s * .15))
        for dx in (-.5, .5):
            c.rect([cx + dx * s - s * .08, y0, cx + dx * s + s * .08, y0 + s * .4], P["ink"])
        for r in range(2):
            for k in range(3):
                c.d.rectangle([x0 + s * (.2 + k * .6), y0 + s * (1.0 + r * .45), x0 + s * (.55 + k * .6), y0 + s * (1.3 + r * .45)], fill=P["accent"])
    elif kind == "speech":
        c.rect([x0, y0, x1, cy + s * .35], P["white"], radius=int(s * .35))
        c.poly([(cx - s * .5, cy + s * .3), (cx - s * .6, y1), (cx - s * .1, cy + s * .3)], P["white"])
        for k in range(3):
            c.oval([cx - s * .55 + k * s * .55, cy - s * .2, cx - s * .25 + k * s * .55, cy + s * .1], P["ink"])
    elif kind == "browser":
        c.rect([x0, y0 + s * .2, x1, y1 - s * .2], P["white"], radius=int(s * .12))
        c.rect([x0, y0 + s * .2, x1, y0 + s * .6], P["accent"], radius=int(s * .12))
        for k in range(3):
            c.oval([x0 + s * (.15 + k * .22), y0 + s * .3, x0 + s * (.3 + k * .22), y0 + s * .45], P["white"])
        c.d.rectangle([x0 + s * .2, y0 + s * .85, x1 - s * .2, y0 + s * 1.05], fill=P["ink"])
        c.d.rectangle([x0 + s * .2, y0 + s * 1.2, x0 + s * 1.2, y0 + s * 1.4], fill=P["ink"])
    elif kind == "badge":
        pts = [(cx + math.cos(a * math.pi / 8) * s * (1 if a % 2 == 0 else .78), cy + math.sin(a * math.pi / 8) * s * (1 if a % 2 == 0 else .78)) for a in range(16)]
        c.poly(pts, P["warn"])
        c.oval([cx - s * .5, cy - s * .5, cx + s * .5, cy + s * .5], P["hoodie"])
        c.line([(cx - s * .22, cy), (cx - s * .05, cy + s * .2), (cx + s * .25, cy - s * .2)], width=int(s * .14), fill=P["white"])
    elif kind == "chart":
        c.rect([x0, y0, x1, y1], P["white"], radius=int(s * .1))
        for k, hgt in enumerate((.35, .6, .5, .9)):
            c.rect([x0 + s * (.2 + k * .45), y1 - s * 2 * hgt, x0 + s * (.5 + k * .45), y1 - s * .15], P["pop"] if k == 3 else P["accent"])
    elif kind == "pin":
        c.poly([(cx, y1), (cx - s * .6, cy - s * .2), (cx + s * .6, cy - s * .2)], P["hoodie"])
        c.oval([cx - s * .62, y0, cx + s * .62, cy + s * .3], P["hoodie"])
        c.oval([cx - s * .25, cy - s * .55, cx + s * .25, cy - s * .05], P["white"])
    elif kind == "book":
        c.rect([x0, y0 + s * .15, cx - s * .04, y1 - s * .15], P["accent"], radius=int(s * .08))
        c.rect([cx + s * .04, y0 + s * .15, x1, y1 - s * .15], P["pop"], radius=int(s * .08))
        for k in range(3):
            c.line([(x0 + s * .2, cy - s * .3 + k * s * .3), (cx - s * .25, cy - s * .3 + k * s * .3)], width=max(2, int(s * .06)))
    elif kind == "clock":
        c.oval([x0, y0, x1, y1], P["white"])
        c.line([(cx, cy), (cx, y0 + s * .3)], width=int(s * .1))
        c.line([(cx, cy), (cx + s * .4, cy + s * .15)], width=int(s * .1))
    elif kind == "question":
        c.oval([x0, y0, x1, y1], P["warn"])
        c.d.text((cx, cy), "?", font=font(int(s * 1.6)), fill=P["ink"], anchor="mm", stroke_width=max(2, int(s * .06)), stroke_fill=P["ink"])
    elif kind == "check":
        c.oval([x0, y0, x1, y1], P["pop"])
        c.line([(cx - s * .4, cy), (cx - s * .1, cy + s * .35), (cx + s * .5, cy - s * .35)], width=int(s * .2), fill=P["white"])
    else:  # unknown kinds (map, timeline, diagram...) become a labelled outlined card
        c.rect([x0, y0, x1, y1], P["white"], radius=int(s * .12))
        c.d.text((cx, cy), kind.upper(), font=font(int(s * .35)), fill=P["ink"], anchor="mm")
    if label:
        c.d.text((cx, y1 + s * .35), label, font=font(int(s * .38)), fill=P["ink"], anchor="mm", stroke_width=max(2, int(s * .05)), stroke_fill=P["white"])


# --- effects ---------------------------------------------------------------------------------

def draw_burst(c: Canvas, cx: float, cy: float, radius: float, progress: float, seed: int = 1) -> None:
    """Comic impact star: spikes grow and fade quickly."""
    rng = random.Random(seed)
    r = radius * c.u * min(1.0, progress * 3.0)
    n = 14
    pts = []
    for i in range(n * 2):
        a = i * math.pi / n
        rr = r * (1.0 if i % 2 == 0 else .55) * (0.9 + rng.random() * .2)
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    if progress < 0.7:
        c.poly(pts, P["warn"])
        inner = [(cx + (x - cx) * .6, cy + (y - cy) * .6) for x, y in pts]
        c.d.polygon(inner, fill=P["white"])


def draw_crack(c: Canvas, cx: float, cy: float, size: float, progress: float, seed: int = 2) -> None:
    rng = random.Random(seed)
    for k in range(7):
        a = k * math.tau / 7 + rng.random() * .4
        pts = [(cx, cy)]
        x, y = cx, cy
        for _ in range(4):
            a += (rng.random() - .5) * .8
            step = size * c.u * .22 * min(1, progress * 2.5)
            x, y = x + math.cos(a) * step, y + math.sin(a) * step
            pts.append((x, y))
        c.line(pts, width=max(2, c.ow // 2))


def pixelate(img: Image.Image, box: tuple[int, int, int, int], block: int) -> None:
    region = img.crop(box)
    small = region.resize((max(1, region.width // block), max(1, region.height // block)), Image.NEAREST)
    img.paste(small.resize(region.size, Image.NEAREST), box[:2])


def glitch(img: Image.Image, t: float, strength: int = 24, seed: int = 3) -> None:
    rng = random.Random(seed + int(t * 12))
    for _ in range(6):
        y = rng.randrange(0, img.height - 40)
        h = rng.randrange(10, 60)
        dx = rng.randrange(-strength, strength) * 2
        band = img.crop((0, y, img.width, y + h))
        img.paste(ImageChops.offset(band, dx, 0), (0, y))
    r, g, b = img.split()
    img.paste(Image.merge("RGB", (ImageChops.offset(r, strength // 2, 0), g, ImageChops.offset(b, -strength // 2, 0))))


# --- kinetic text -------------------------------------------------------------------------------

def draw_kinetic_text(c: Canvas, words: list[str], t: float, angle: float = -4.0, cy: float | None = None,
                      bounce: float = 1.0) -> None:
    """Thick outlined display text, stacked, popping in one word at a time."""
    if not words:
        return
    size = int((170 if len(words) <= 2 else 130) * c.u)
    f = font(size)
    layer = Image.new("RGBA", (c.w, c.h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    stroke = max(4, int(size * STYLE["text"]["stroke_ratio"]))
    line_h = int(size * 1.08)
    top = (cy if cy is not None else c.h * .2) - line_h * (len(words) - 1) / 2
    for i, word in enumerate(words):
        local = (t - i * 0.18) / STYLE["motion"]["pop_in_seconds"]
        if local <= 0:
            continue
        k = ease_out_back(local, bounce)
        fill = P["warn"] if i % 2 == 0 else P["white"]
        word_layer = Image.new("RGBA", (c.w, line_h * 2), (0, 0, 0, 0))
        wd = ImageDraw.Draw(word_layer)
        wd.text((c.w / 2, line_h), word.upper(), font=f, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=P["ink"])
        word_layer = word_layer.resize((max(1, int(c.w * k)), max(1, int(line_h * 2 * k))), Image.LANCZOS)
        layer.alpha_composite(word_layer, (int((c.w - word_layer.width) / 2), int(top + i * line_h - word_layer.height / 2)))
    layer = layer.rotate(angle, resample=Image.BICUBIC, center=(c.w / 2, c.h * .3))
    c.img.paste(layer, (0, 0), layer)
    c.d = ImageDraw.Draw(c.img)


# --- scene and transition --------------------------------------------------------------------

def draw_picture(c: Canvas, picture: dict[str, Any], t: float, bounce: float) -> None:
    """A thick-outlined photo card that pops in, slightly tilted, in the upper-middle of the frame."""
    try:
        photo = Image.open(picture["path"]).convert("RGB")
    except (OSError, KeyError, ValueError):
        return
    vertical = c.h >= c.w
    box_w = int(c.w * (.92 if vertical else .62))
    box_h = int(c.h * (.38 if vertical else .66))
    scale = max(box_w / photo.width, box_h / photo.height)  # cover-crop
    photo = photo.resize((max(1, int(photo.width * scale)), max(1, int(photo.height * scale))))
    left, top = (photo.width - box_w) // 2, (photo.height - box_h) // 2
    photo = photo.crop((left, top, left + box_w, top + box_h))
    border = int(c.ow * 1.6)
    card = Image.new("RGB", (box_w + 2 * border, box_h + 2 * border), P["ink"])
    card.paste(photo, (border, border))
    k = ease_out_back(t / 0.4, bounce)
    if k <= 0.02:
        return
    card = card.convert("RGBA").rotate(2.5, expand=True, resample=Image.BICUBIC)
    card = card.resize((max(1, int(card.width * k)), max(1, int(card.height * k))))
    cx, cy = c.w * (.5 if vertical else .4), c.h * (.50 if vertical else .52)
    c.img.paste(card, (int(cx - card.width / 2), int(cy - card.height / 2)), card)


def render_scene(scene: dict[str, Any], t: float, size: tuple[int, int]) -> Image.Image:
    """One frame of a scene at *t* seconds. Scene keys are all optional; see docs/cartoon-style.md."""
    themes = STYLE.get("themes") or []
    saved = {k: P[k] for k in ("wall", "wall_stripe", "floor")}
    if themes and scene.get("theme") is not None:
        P.update({k: v for k, v in themes[scene["theme"] % len(themes)].items() if k in saved})
    try:
        return _render_scene(scene, t, size)
    finally:
        P.update(saved)


def _render_scene(scene: dict[str, Any], t: float, size: tuple[int, int]) -> Image.Image:
    tone = scene.get("tone", "lively")
    tone_cfg = STYLE["tones"][tone]
    bounce = tone_cfg["bounce"]
    c = Canvas(size)
    vertical = size[1] >= size[0]
    draw_background(c, scene.get("background", "room"), t)
    if scene.get("avatar", True):  # the narrator stays in the corner from first frame to last
        ax, ay = (c.w * .80, c.h * .84) if vertical else (c.w * .88, c.h * .68)
        draw_avatar(c, ax, ay, (.62 if vertical else .6), scene.get("pose", "idle"), t, talking=True, tone=tone)
    if scene.get("picture"):
        draw_picture(c, scene["picture"], t, bounce)
    for n, icon in enumerate(scene.get("icons", []) if not scene.get("picture") else []):
        local = (t - icon.get("appear", 0.15 + 0.2 * n)) / STYLE["motion"]["pop_in_seconds"]
        if local <= 0:
            continue
        k = ease_out_back(local, bounce)
        x = c.w * icon.get("x", [.3, .66, .3][n % 3] if vertical else [.3, .55, .3][n % 3])
        y = c.h * icon.get("y", [.52, .52, .68][n % 3] if vertical else [.55, .55, .75][n % 3])
        draw_icon(c, icon["kind"], x, y, icon.get("size", 320) * k, icon.get("label", ""))
        effect = icon.get("effect", scene.get("effect", "none"))
        if effect in tone_cfg["effects_allowed"] and 0 < local < 1.6:
            if effect == "burst":
                draw_burst(c, x, y, 260, local / 1.6, seed=n + 1)
            elif effect == "crack":
                draw_crack(c, x, y, 300, local / 1.6, seed=n + 1)
    effect = scene.get("effect", "none")
    if effect == "pixelate" and "pixelate" in tone_cfg["effects_allowed"]:
        block = max(2, int(40 * max(0.0, 1 - t / 0.8)))
        if block > 2:
            pixelate(c.img, (0, int(c.h * .5), c.w, c.h), block)
    if effect == "glitch" and "glitch" in tone_cfg["effects_allowed"] and (t % 1.2) < 0.25:
        glitch(c.img, t)
    words = scene.get("words", [])[: STYLE["motion"]["max_words_on_screen"]]
    draw_kinetic_text(c, words, t, angle=scene.get("angle", -4.0), cy=c.h * (.2 if vertical else .22), bounce=bounce)
    label = scene.get("label")
    if label:  # e.g. the mandatory WHAT IF tag
        f = font(int(64 * c.u))
        c.d.rounded_rectangle([c.w * .06, c.h * .04, c.w * .06 + f.getlength(label) + 60 * c.u, c.h * .04 + 100 * c.u],
                              radius=int(24 * c.u), fill=P["hoodie"], outline=P["ink"], width=c.ow)
        c.d.text((c.w * .06 + 30 * c.u, c.h * .04 + 50 * c.u), label, font=f, fill=P["white"], anchor="lm")
    credit = scene.get("credit")
    if credit:
        c.d.text((c.w / 2, c.h * .97), credit, font=font(int(30 * c.u)), fill=P["ink"], anchor="mm", stroke_width=3, stroke_fill=P["white"])
    return c.img


def whip_pan(a: Image.Image, b: Image.Image, progress: float, direction: int = 1) -> Image.Image:
    """Slide a out and b in sideways with horizontal motion blur that peaks mid-move."""
    w, h = a.size
    ease = progress * progress * (3 - 2 * progress)
    shift = int(ease * w) * direction
    strip = Image.new("RGB", (w, h))
    strip.paste(a, (-shift, 0))
    strip.paste(b, (-shift + w * direction, 0))
    blur = int(abs(math.sin(progress * math.pi)) * w * 0.08)
    if blur < 2:
        return strip
    out = Image.blend(strip, strip, 0)
    acc = [ImageChops.offset(strip, int(blur * (k / 4 - .5)), 0) for k in range(5)]
    out = acc[0]
    for i, frame in enumerate(acc[1:], start=2):
        out = Image.blend(out, frame, 1 / i)
    return out


def frames_for_scenes(scenes: list[dict[str, Any]], size: tuple[int, int], fps: int = 24):
    """Yield frames for scenes in order; each scene has ``seconds``. Whip-pans join scenes."""
    pan = STYLE["motion"]["whip_pan_seconds"]
    for index, scene in enumerate(scenes):
        total = max(0.5, float(scene["seconds"]))
        count = max(1, round(total * fps))
        nxt = scenes[index + 1] if index + 1 < len(scenes) else None
        pan_frames = round(pan * fps) if nxt else 0
        for f in range(count):
            t = f / fps
            if nxt and f >= count - pan_frames:
                p = (f - (count - pan_frames) + 1) / (pan_frames + 1)
                yield whip_pan(render_scene(scene, t, size), render_scene(nxt, 0.0, size), p, 1 if index % 2 == 0 else -1)
            else:
                yield render_scene(scene, t, size)


def render_video(scenes: list[dict[str, Any]], output: str | Path, size: tuple[int, int] = (1080, 1920), fps: int = 24,
                 audio: str | Path | None = None) -> Path:
    """Pipe frames to FFmpeg (H.264). Needs ffmpeg on PATH; GitHub's runners have it."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required to assemble the video")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", str(audio), "-shortest", "-c:a", "aac"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(output)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for frame in frames_for_scenes(scenes, size, fps):
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed to encode the video")
    return output


# --- from a documentary script ---------------------------------------------------------------

EMPHASIS_SKIP = {"the", "and", "that", "with", "from", "this", "were", "was", "had", "for", "its", "their", "than", "where", "which", "when", "they", "them", "then", "there", "here", "also", "into", "have", "been", "will", "said", "says", "quote"}


def key_words(narration: str, limit: int = 3) -> list[str]:
    """Pick the words to punch up, in spoken order: numbers, then names, then the longest content words. No repeats."""
    words = [w.strip(".,;:!?\"'()") for w in narration.split()]
    seen: set[str] = set()
    scored = []
    for i, w in enumerate(words):
        low = w.lower()
        if not w or low in EMPHASIS_SKIP or len(w) <= 3 or low in seen:
            continue
        seen.add(low)
        rank = 0 if any(ch.isdigit() for ch in w) else (1 if w[0].isupper() and i > 0 else 2)
        scored.append((rank, -len(w), i, w))
    return [w for _, _, _, w in sorted(sorted(scored)[:limit], key=lambda x: x[2])]


def scenes_from_script(script: dict[str, Any], pictures: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """One scene per beat. Beat visuals may carry a ``scene`` dict that overrides the defaults."""
    from factflow.documentary import estimate_seconds

    sober = "sober" if (set(script.get("sensitivity", [])) & {"conflict", "violence", "politics"}) else "lively"
    scenes: list[dict[str, Any]] = []
    for ci, chapter in enumerate(script.get("chapters", [])):
        for bi, beat in enumerate(chapter.get("beats", [])):
            visual = beat.get("visual") or {}
            spec = dict(visual.get("scene") or {})
            icons = spec.get("icons") or ([{"kind": visual["type"]}] if visual.get("type") in ("map", "timeline", "chart", "diagram") else [])
            base = {
                "seconds": max(1.5, estimate_seconds(beat["narration"])),
                "background": "stripes", "theme": ci,
                "pose": ["point", "idle", "shrug", "think"][(ci + bi) % 4],
                "icons": icons, "words": key_words(beat["narration"]), "tone": sober,
                "effect": "none" if sober == "sober" else ("burst" if bi == 0 else "none"),
            }
            if visual.get("label"):
                base["label"] = visual["label"]
            if visual.get("type") == "archival_image" and visual.get("image"):
                base["credit"] = visual["image"].get("credit", "")
            pic = (pictures or {}).get(f"{ci}:{bi}")
            if pic:
                base["picture"] = {"path": pic["path"]}
                base["credit"] = pic["credit"]
                base["background"] = "stripes"
                if pic.get("ai_generated") and "label" not in base:
                    base["label"] = pic.get("label", "AI ILLUSTRATION")
            base.update(spec)
            scenes.append(base)
    return scenes
