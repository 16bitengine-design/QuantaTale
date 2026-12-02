import copy
import json
from pathlib import Path

import pytest

from factflow.beats import check_beats
from factflow.workshop import beat_timeline, check_workshop_spec, scene_state
from factflow.workshop_overlays import FADE_IN, check_overlays, draw_overlays, load_overlay_fonts, overlay_states

DURATION = 16.0
SPEC = json.loads((Path(__file__).parent / "fixtures" / "workshop_demo.json").read_text())
TIMES = beat_timeline(SPEC["beats"], DURATION)


def spec():
    return copy.deepcopy(SPEC)


def kinds(t):
    return [o["kind"] for o in scene_state(spec(), t, DURATION)["overlays"]]


def test_fixture_overlays_are_valid_and_chips_need_no_source():
    assert check_workshop_spec(spec()) == []
    s = spec()
    assert s["beats"][1]["overlay"]["kind"] == "chip" and "source" not in s["beats"][1]["overlay"]
    s["beats"][2]["overlay"] = {"kind": "tag", "text": "4,000 °F"}  # a real number as a tag still needs a source
    assert any("needs an https 'source'" in p for p in check_beats(s))


def test_bad_overlay_parameters_are_reported():
    s = spec()
    s["beats"][1]["overlay"] = {"kind": "chip", "text": " ", "hold": 0}
    s["beats"][2]["overlay"] = {"kind": "gauge", "text": "x", "value": 500, "max": 360}
    s["beats"][4]["overlay"] = {"kind": "bar", "text": "x", "value": 1.5}
    s["beats"][5]["overlay"] = {"kind": "ratio", "text": "x", "a": 0, "b": 1}
    s["beats"][6]["overlay"] = {"kind": "counter", "text": "x", "value": "many"}
    text = " | ".join(check_overlays(s))
    for needle in ("needs 'text'", "hold must be", "gauge needs value", "bar value", "ratio needs", "counter needs"):
        assert needle in text, needle


def test_overlay_fades_in_holds_for_its_beats_and_fades_out():
    start, end = TIMES[1]  # chip, one beat
    assert kinds(start - 0.01) == []
    state = overlay_states(spec(), TIMES, start + FADE_IN / 2)[0]
    assert 0 < state["alpha"] < 1
    assert overlay_states(spec(), TIMES, (start + end) / 2)[0]["alpha"] == pytest.approx(1.0)
    assert overlay_states(spec(), TIMES, end - 0.01)[0]["alpha"] < 0.1  # gone by the end of its beat
    assert "chip" not in kinds(end + 0.3)


def test_hold_keeps_an_overlay_over_following_beats_and_values_fill_up():
    gauge_start, _ = TIMES[5]
    _, hold_end = TIMES[6]  # hold: 2
    mid_next = (TIMES[6][0] + TIMES[6][1]) / 2
    assert "gauge" in kinds(mid_next)
    assert "gauge" not in kinds(hold_end + 0.3)
    early = overlay_states(spec(), TIMES, gauge_start + 0.1)[0]["fill"]
    late = overlay_states(spec(), TIMES, gauge_start + 1.5)[0]["fill"]
    assert early < 0.5 < late == pytest.approx(1.0)


def _frame():
    PIL = pytest.importorskip("PIL.Image")
    try:
        fonts = load_overlay_fonts(360)
    except RuntimeError as exc:
        pytest.skip(str(exc))
    return PIL.new("RGB", (360, 640), (180, 170, 150)), fonts


@pytest.mark.parametrize("ov", [
    {"kind": "chip", "text": "1", "label": "Step"},
    {"kind": "tag", "text": "HOT"},
    {"kind": "counter", "value": 25, "text": "25", "unit": "per second"},
    {"kind": "ratio", "a": 15, "b": 1, "text": "15 : 1", "a_label": "air", "b_label": "fuel"},
    {"kind": "gauge", "value": 50, "max": 100, "text": "50 %"},
    {"kind": "bar", "value": 0.5, "text": "50 %", "label": "Load", "color": "#ffc46e"},
])
def test_every_overlay_kind_draws_deterministically_and_only_in_its_zone(ov):
    base, fonts = _frame()
    state = [{**ov, "alpha": 1.0, "fill": 1.0}]
    a, b = draw_overlays(base, state, fonts), draw_overlays(base, state, fonts)
    assert a.tobytes() == b.tobytes()
    assert a.tobytes() != base.tobytes()
    assert a.crop((0, 0, 360, 160)).tobytes() == base.crop((0, 0, 360, 160)).tobytes()  # caption zone untouched
    assert a.crop((0, 520, 360, 640)).tobytes() == base.crop((0, 520, 360, 640)).tobytes()  # bottom stays free for action


def test_invisible_overlay_changes_nothing_and_partial_fill_differs_from_full():
    base, fonts = _frame()
    ov = {"kind": "gauge", "value": 50, "max": 100, "text": "50 %"}
    assert draw_overlays(base, [{**ov, "alpha": 0.0, "fill": 1.0}], fonts).tobytes() == base.tobytes()
    assert draw_overlays(base, [], fonts) is base
    half = draw_overlays(base, [{**ov, "alpha": 1.0, "fill": 0.3}], fonts)
    full = draw_overlays(base, [{**ov, "alpha": 1.0, "fill": 1.0}], fonts)
    assert half.tobytes() != full.tobytes()


def test_overlays_are_optional_and_most_beats_have_none():
    s = spec()
    for b in s["beats"]:
        b.pop("overlay", None)
    assert check_workshop_spec(s) == []  # a topic with nothing to read off needs no overlays
    assert scene_state(s, 5.0, DURATION)["overlays"] == []
    with_overlay = sum(1 for b in SPEC["beats"] if "overlay" in b)
    assert 0 < with_overlay <= len(SPEC["beats"]) / 3  # the fixture itself shows the restraint


def test_too_many_overlays_are_rejected_as_not_purposeful():
    s = spec()
    for b in s["beats"]:
        b["overlay"] = {"kind": "tag", "text": "NOTE"}
    problems = check_overlays(s)
    assert any("at most a third" in p for p in problems)
    assert any("at most a third" in p for p in check_workshop_spec(s))


def test_accent_colour_follows_the_topic_theme_unless_overridden():
    s = spec()
    start = TIMES[1][0] + 1.0
    assert overlay_states(s, TIMES, start)[0]["color"] == "#e07a3f"
    s["beats"][1]["overlay"]["color"] = "#112233"
    assert overlay_states(s, TIMES, start)[0]["color"] == "#112233"
    del s["theme"]
    s["beats"][1]["overlay"].pop("color")
    assert "color" not in overlay_states(s, TIMES, start)[0]  # falls back to the neutral QuantaTale cyan when drawn
    s["theme"] = {"accent": "orange"}
    assert any("theme accent" in p for p in check_overlays(s))


def test_themed_overlay_is_drawn_in_the_topic_colour():
    base, fonts = _frame()
    ov = {"kind": "tag", "text": "HOT", "alpha": 1.0, "fill": 1.0}
    themed = draw_overlays(base, [{**ov, "color": "#e07a3f"}], fonts)
    default = draw_overlays(base, [ov], fonts)
    assert themed.tobytes() != default.tobytes()
    def reds(im):
        raw = im.crop((150, 160, 360, 260)).tobytes()
        return sum(1 for i in range(0, len(raw), 3) if raw[i] > 200 and 90 < raw[i + 1] < 150 and raw[i + 2] < 90)
    assert reds(themed) > 20 and reds(default) == 0
