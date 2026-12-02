import copy
import json
from pathlib import Path

import pytest

from factflow.beats import check_beats
from factflow.workshop import beat_timeline, check_workshop_spec, scene_state
from factflow.workshop_captions import MAX_WORDS, ZONE, caption_state, check_captions, draw_caption
from factflow.workshop_overlays import TOP, load_overlay_fonts

DURATION = 16.0
SPEC = json.loads((Path(__file__).parent / "fixtures" / "workshop_demo.json").read_text())
TIMES = beat_timeline(SPEC["beats"], DURATION)


def spec():
    return copy.deepcopy(SPEC)


def test_every_fixture_caption_is_at_most_five_words():
    assert MAX_WORDS == 5
    assert all(len(b["phrase"].split()) <= 5 for b in SPEC["beats"])
    assert check_workshop_spec(spec()) == []


def test_six_word_captions_are_rejected_by_both_checkers():
    s = spec()
    s["narration"] += " One two three four five six."
    s["beats"][0]["phrase"] = "Here is a can with a"
    assert any("1-5 words" in p for p in check_beats(s))
    s["beats"][0]["phrase"] = "one two three four five six"
    assert any("at most 5 words" in p for p in check_captions(s))


def test_keyword_must_be_in_the_phrase_and_box_needs_a_keyword():
    s = spec()
    s["beats"][2]["keyword"] = "explodes"
    s["beats"][3]["box"] = True
    problems = " | ".join(check_captions(s))
    assert "keyword 'explodes' is not a word" in problems and "'box' needs a keyword" in problems


def test_caption_follows_the_active_beat_and_fades_in_quickly():
    start, end = TIMES[2]
    assert caption_state(spec(), TIMES, start - 1e-6)["text"] == "with a loose lid"
    st = caption_state(spec(), TIMES, start + 0.05)
    assert st["text"] == "But the lid pops once" and st["keyword"] == "pops" and st["box"] is True and 0 < st["alpha"] < 1
    assert caption_state(spec(), TIMES, (start + end) / 2)["alpha"] == pytest.approx(1.0)
    assert scene_state(spec(), 5.0, DURATION)["caption"]["text"] in {b["phrase"] for b in SPEC["beats"]}


def _frame():
    PIL = pytest.importorskip("PIL.Image")
    try:
        load_overlay_fonts(360)
    except RuntimeError as exc:
        pytest.skip(str(exc))
    return PIL.new("RGB", (360, 640), (150, 160, 140))


def _changed_rows(out, base, step=2):
    a, b = out.tobytes(), base.tobytes()
    w = out.width * 3
    return [y for y in range(out.height) if a[y * w:(y + 1) * w] != b[y * w:(y + 1) * w]]


def test_caption_and_its_shade_stay_in_the_top_third_and_never_touch_the_overlay_area():
    base = _frame()
    out = draw_caption(base, {"text": "But the lid pops once", "keyword": "pops", "box": False, "alpha": 1.0, "color": None})
    assert out.tobytes() != base.tobytes()
    rows = _changed_rows(out, base)
    assert rows and rows[-1] < round(TOP * 0.5)  # nothing at or below the overlay area changes
    assert out.crop((0, round(TOP * 0.5), 360, 640)).tobytes() == base.crop((0, round(TOP * 0.5), 360, 640)).tobytes()


def test_soft_dark_blur_darkens_behind_the_text_and_fades_out_gradually():
    base = _frame()
    out = draw_caption(base, {"text": "But the lid pops once", "keyword": None, "box": False, "alpha": 1.0, "color": None})
    dark = lambda y: sum(base.getpixel((8, y))) - sum(out.getpixel((8, y)))  # margin column beside the text
    assert dark(80) > 10  # clearly darker at the caption
    column = [dark(y) for y in range(100, round(TOP * 0.5))]
    assert all(a >= b for a, b in zip(column, column[1:]))  # fades smoothly, never brightens again
    assert dark(round(TOP * 0.5) - 1) <= 1  # and is gone before the overlay area


def test_words_are_revealed_one_after_another_and_all_visible_by_the_end():
    start, end = TIMES[2]  # "But the lid pops once": five words
    early = caption_state(spec(), TIMES, start + 0.05)
    later = caption_state(spec(), TIMES, start + 0.4)
    done = caption_state(spec(), TIMES, end - 0.01)
    assert len(early["words"]) == 5 and early["words"][0] > early["words"][-1] == 0.0
    assert all(a >= b for a, b in zip(later["words"], later["words"][1:]))  # earlier words are never dimmer
    assert 0 < later["words"][1] and later["words"][-1] < 1.0
    assert done["words"] == [1.0] * 5 and done["alpha"] == 1.0
    base = _frame()
    half = draw_caption(base, later)
    full = draw_caption(base, done)
    assert half.tobytes() != full.tobytes()


def test_a_short_beat_still_reveals_all_its_words():
    times = [(0.0, 0.5)] + [(0.5 + i, 1.5 + i) for i in range(len(SPEC["beats"]) - 1)]
    state = caption_state(spec(), times, 0.49)
    assert state["words"][-1] > 0.9  # the reveal is squeezed into 60 % of the beat


def test_keyword_selection_box_is_an_outline_with_corner_handles_in_the_topic_colour():
    base = _frame()
    st = {"text": "But the lid pops once", "keyword": "pops", "box": False, "alpha": 1.0, "color": None}
    plain = draw_caption(base, st)
    boxed = draw_caption(base, {**st, "box": True, "color": "#e07a3f"})
    default = draw_caption(base, {**st, "box": True})
    assert plain.tobytes() != boxed.tobytes() and boxed.tobytes() != default.tobytes()
    raw = boxed.crop((0, 20, 360, 170)).tobytes()
    orange = sum(1 for i in range(0, len(raw), 3) if raw[i] > 200 and 90 < raw[i + 1] < 150 and raw[i + 2] < 90)
    assert orange > 60  # a thin line, not a filled box
    assert orange < 1500
    raw = default.crop((0, 20, 360, 170)).tobytes()
    assert sum(1 for i in range(0, len(raw), 3) if raw[i + 2] > 200 and raw[i] < 120) > 60  # default selection blue


def test_five_long_words_still_fit_on_at_most_two_lines_inside_the_frame():
    base = _frame()
    st = {"text": "extraordinary compartmentalized electrochemical misunderstandings everywhere", "keyword": None,
          "box": False, "alpha": 1.0, "color": None}
    out = draw_caption(base, st)
    raw = out.tobytes()
    rows = [y for y in range(640) if any(raw[(y * 360 + x) * 3:(y * 360 + x) * 3 + 3] != base.tobytes()[(y * 360 + x) * 3:(y * 360 + x) * 3 + 3] for x in range(0, 360, 2))]
    assert rows and rows[-1] < round(TOP * 0.5)  # stays above the overlays
    assert draw_caption(base, None) is base and draw_caption(base, {**st, "alpha": 0.0}) is base
