import copy
import json
from pathlib import Path

import pytest

from factflow.beats import check_beats
from factflow.workshop_labels import TONES, effective_overlay
from factflow.workshop_overlays import check_overlays, draw_overlays, load_overlay_fonts, overlay_states

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

SPEC = json.loads((Path(__file__).parent / "fixtures" / "workshop_demo.json").read_text())
SIZE = (360, 640)


def spec():
    return copy.deepcopy(SPEC)


def frame():
    return Image.new("RGB", SIZE, (120, 120, 120))


def render(ov, fill=1.0):
    fonts = load_overlay_fonts(SIZE[0])
    return draw_overlays(frame(), [{**ov, "alpha": 1.0, "fill": fill}], fonts)


def changed_rows(image):
    base = frame().tobytes()
    data = image.tobytes()
    w = SIZE[0] * 3
    rows = [y for y in range(SIZE[1]) if data[y * w:(y + 1) * w] != base[y * w:(y + 1) * w]]
    return rows[0], rows[-1]


def test_tag_hint_becomes_a_part_label_and_overlays_win_over_hints():
    assert effective_overlay({"tag": "the cofferdam"}) == {"kind": "label", "tone": "part", "text": "THE COFFERDAM"}
    ov = {"kind": "label", "tone": "state", "text": "EMPTY"}
    assert effective_overlay({"tag": "x", "overlay": ov}) is ov
    assert effective_overlay({"phrase": "no tag"}) is None


def test_tones_carry_meaning_and_are_drawn_in_their_colour():
    pixels = {}
    for tone in TONES:
        image = render({"kind": "label", "tone": tone, "text": "THE PIER"})
        pixels[tone] = image.getpixel((SIZE[0] // 2, round(SIZE[1] * 0.70) + 8))
    assert len(set(pixels.values())) == 3
    assert pixels["part"][0] > 200 and pixels["part"][2] < 120  # yellow
    assert pixels["quantity"][2] > pixels["quantity"][0]  # blue
    assert min(pixels["state"]) > 200  # white


def test_labels_sit_in_the_lower_third_and_never_touch_the_caption_zone():
    top, bottom = changed_rows(render({"kind": "label", "tone": "part", "text": "THE COFFERDAM"}))
    assert top > SIZE[1] * 0.5 and bottom < SIZE[1] * 0.85
    top, _ = changed_rows(render({"kind": "figure", "number": "15", "unit": "blinks / min", "text": "15 blinks / min"}))
    assert top > SIZE[1] * 0.4


def test_drawing_is_deterministic_and_pops_in():
    ov = {"kind": "label", "tone": "part", "text": "THE PIER", "icon": "rewind"}
    assert render(ov).tobytes() == render(ov).tobytes()
    early, done = render(ov, 0.1), render(ov, 1.0)
    assert early.tobytes() != done.tobytes()
    def area(image):
        data = image.tobytes()
        grey = bytes((120, 120, 120))
        return sum(1 for k in range(0, len(data), 3) if data[k:k + 3] != grey)
    assert area(early) < area(done)  # grows toward full size


def test_overlay_states_include_labels_from_tag_hints():
    s = spec()
    s["beats"][3]["tag"] = "the lid"
    times = [(i * 1.0, i * 1.0 + 1.0) for i in range(len(s["beats"]))]
    shown = [o for o in overlay_states(s, times, 3.5) if o["kind"] == "label"]
    assert shown and shown[0]["text"] == "THE LID"


def test_validation_of_labels_figures_and_hints():
    s = spec()
    s["beats"][3]["overlay"] = {"kind": "label", "tone": "neon", "text": "X"}
    assert any("tone" in p for p in check_overlays(s))
    s = spec()
    s["beats"][3]["overlay"] = {"kind": "label", "text": "A" * 40}
    assert any("keep tags to" in p for p in check_overlays(s))
    s = spec()
    s["beats"][3]["overlay"] = {"kind": "figure", "text": "15 blinks / min", "unit": "blinks / min"}
    assert any("needs a 'number'" in p for p in check_overlays(s))
    s["beats"][3]["overlay"] = {"kind": "figure", "number": "20", "text": "15 blinks / min"}
    assert any("must contain its number" in p for p in check_overlays(s))
    s = spec()
    s["beats"][3]["tag"] = "STEP 2"
    assert any("with a number is a figure" in p for p in check_overlays(s))


def test_numbers_in_labels_and_figures_need_a_source():
    s = spec()
    s["beats"][3]["overlay"] = {"kind": "label", "tone": "quantity", "text": "20,000 CONTAINERS"}
    assert any("needs an https 'source'" in p for p in check_beats(s))
    s["beats"][3]["overlay"]["source"] = "https://example.org/containers"
    assert not any("source" in p for p in check_beats(s))
    s["beats"][3]["overlay"] = {"kind": "label", "tone": "part", "text": "THE LID"}  # a name is not a figure
    assert not any("source" in p for p in check_beats(s))


def test_tag_hints_count_toward_the_restraint_limit():
    s = spec()
    for beat in s["beats"]:
        beat.pop("overlay", None)
        beat["tag"] = "A PART"
    assert any("use them only where" in p for p in check_overlays(s))
