import copy
import json
import os
from pathlib import Path

import pytest

from factflow.webgl_render import WebGLBackdrop, WebGLUnavailable
from factflow.workshop import beat_timeline, check_workshop_spec, scene_state
from factflow.workshop_effects import FADE_SECONDS, MAX_COUNT, check_effects

DURATION = 16.0
SPEC = json.loads((Path(__file__).parent / "fixtures" / "workshop_demo.json").read_text())


def spec():
    return copy.deepcopy(SPEC)


def level(s, eid, t):
    return next((e["intensity"] for e in scene_state(s, t, DURATION)["effects"] if e["id"] == eid), 0.0)


def test_fixture_with_effects_is_valid():
    assert check_effects(spec()) == []
    assert check_workshop_spec(spec()) == []


def test_bad_effect_definitions_and_beat_references_are_reported():
    s = spec()
    s["effects"]["mix"]["count"] = MAX_COUNT + 1
    s["effects"]["mix"]["region"]["size"] = [0, 1, 1]
    s["effects"]["belt"]["path"] = [[0, 0, 0]]
    s["effects"]["spark"]["radius"] = -1
    s["effects"]["extra"] = {"kind": "fire", "color": "#ffffff"}
    s["beats"][0]["effect"] = {"id": "nope", "action": "start"}
    s["beats"][1]["effect"] = {"id": "mix", "action": "explode"}
    text = " | ".join(check_effects(s))
    for needle in ("count must be", "region needs", "path needs", "positive radius", "kind must be one of",
                   "'nope' has no definition", "action in start, stop"):
        assert needle in text, needle


def test_effects_fade_in_hold_and_fade_out_with_their_beats():
    s = spec()
    times = beat_timeline(s["beats"], DURATION)
    start_spark, _ = times[2]  # 'spark' starts here and stops at the next beat
    stop_spark, _ = times[3]
    assert level(s, "spark", start_spark - 0.01) == 0.0
    assert 0.0 < level(s, "spark", start_spark + FADE_SECONDS / 2) < 1.0
    assert level(s, "spark", stop_spark) > 0.0  # still glowing when the stop beat begins, then fades
    assert level(s, "spark", stop_spark + FADE_SECONDS * 2) == 0.0
    assert level(s, "mix", DURATION) == pytest.approx(1.0)  # never stopped, so it stays on


def test_a_quick_stop_fades_from_the_current_level_without_a_jump():
    s = spec()
    times = beat_timeline(s["beats"], DURATION)
    s["beats"][2]["effect"] = {"id": "spark", "action": "start"}
    s["beats"][3]["effect"] = {"id": "spark", "action": "stop"}
    before = level(s, "spark", times[3][0] - 1e-6)
    after = level(s, "spark", times[3][0] + 1e-6)
    assert abs(before - after) < 1e-3


def test_effect_state_carries_its_definition_for_the_renderer():
    state = scene_state(spec(), 4.2, DURATION)
    mix = next(e for e in state["effects"] if e["id"] == "mix")
    assert mix["kind"] == "particles" and mix["count"] == 60 and mix["region"]["size"] == [0.8, 0.9, 0.8]
    assert state["effects"] == scene_state(spec(), 4.2, DURATION)["effects"]  # pure function of time


def test_effects_are_optional():
    s = spec()
    del s["effects"]
    for b in s["beats"]:
        b.pop("effect", None)
    assert check_workshop_spec(s) == []
    assert scene_state(s, 5.0, DURATION)["effects"] == []


def test_effects_change_real_pixels_when_chromium_is_present():
    pytest.importorskip("playwright")
    pytest.importorskip("PIL")
    try:
        backdrop = WebGLBackdrop(270, 480, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        with_fx = scene_state(spec(), 4.2, DURATION)
        without = {**with_fx, "effects": []}
        a = backdrop.state_frame(with_fx)
        b = backdrop.state_frame(with_fx)
        c = backdrop.state_frame(without)
        d = backdrop.state_frame(scene_state(spec(), 4.5, DURATION))
    finally:
        backdrop.__exit__(None, None, None)
    assert a.tobytes() == b.tobytes()  # deterministic
    assert a.tobytes() != c.tobytes()  # the glow and particles are actually drawn
    assert a.tobytes() != d.tobytes()  # and they move over time


def test_flow_colour_end_and_size_are_validated():
    from factflow.workshop_effects import check_effects
    base = {"kind": "flow", "path": [[0, 0, 0], [1, 0, 0]], "count": 5, "color": "#ff0000"}
    assert check_effects({"effects": {"f": {**base, "color_end": "#0000ff", "size": 0.3}}}) == []
    bad = check_effects({"effects": {"f": {**base, "color_end": "blue", "size": -1}}})
    assert any("color_end" in p for p in bad) and any("size" in p for p in bad)


def test_new_symbols_validate_and_render():
    base = {"color": "#ffb347"}
    ok = {"effects": {"r": {"kind": "rings", "pos": [0, 1, 0], "radius": 1.0, **base},
                      "b": {"kind": "burst", "pos": [0, 1, 0], "radius": 0.8, "count": 20, **base},
                      "a": {"kind": "arrow", "path": [[0, 0, 0], [2, 0, 0]], "count": 4, **base}}}
    assert check_effects(ok) == []
    bad = check_effects({"effects": {"r": {"kind": "rings", "radius": 1.0, **base}, "a": {"kind": "arrow", "path": [[0, 0, 0]], **base}}})
    assert len(bad) == 2
    pytest.importorskip("playwright")
    try:
        backdrop = WebGLBackdrop(270, 480, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        pytest.skip(f"Chromium not available: {exc}")
    try:
        s = scene_state(spec(), 4.2, DURATION)
        plain = backdrop.state_frame({**s, "effects": []})
        shown = backdrop.state_frame({**s, "effects": [{"id": k, **v, "intensity": 1.0, "pos": v.get("pos", [0, 1, 0])}
                                                       for k, v in ok["effects"].items()]})
        assert plain.tobytes() != shown.tobytes()  # the rings, sparks and arrow actually draw something
    finally:
        backdrop.__exit__(None, None, None)
