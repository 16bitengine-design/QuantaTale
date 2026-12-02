import copy
import json
import math
import os
from pathlib import Path

import pytest

from factflow import video_render
from factflow.webgl_render import WebGLBackdrop, WebGLUnavailable
from factflow.workshop import beat_spans, check_workshop_spec, scene_state

ROOT = Path(__file__).parent.parent
PILOT = json.loads((ROOT / "examples" / "videos" / "earth-seasons-workshop.json").read_text())
LOWPOLY = json.loads((ROOT / "examples" / "videos" / "earth-seasons-lowpoly.json").read_text())
SENTENCES = 9


def pilot():
    return copy.deepcopy(PILOT)


def even_spans(n=SENTENCES, each=4.0, gap=0.4):
    return [(i * (each + gap), i * (each + gap) + each) for i in range(n)]


def test_pilot_is_a_valid_storyboard_and_keeps_the_reviewed_narration_and_sources():
    assert check_workshop_spec(pilot()) == []
    video_render.validate_sample_spec(pilot())
    assert PILOT["narration"] == LOWPOLY["narration"] and PILOT["sources"] == LOWPOLY["sources"]
    assert PILOT["editorial_approved"] is False and PILOT["publishing_enabled"] is False
    assert not any("overlay" in b for b in PILOT["beats"])  # this topic does not need overlays


def test_invalid_workshop_spec_is_refused_with_the_problems():
    s = pilot()
    s["beats"][0]["phrase"] = "Does summer arrive somewhere else entirely"
    with pytest.raises(ValueError, match="Workshop storyboard is invalid"):
        video_render.validate_sample_spec(s)


def test_captions_must_cover_the_whole_narration():
    s = pilot()
    del s["beats"][3]
    assert any("cover the narration" in p for p in check_workshop_spec(s))


def test_unknown_profiles_are_still_refused():
    s = pilot()
    s["visual_profile"] = "teapot_v9"
    with pytest.raises(ValueError, match="No renderer exists"):
        video_render.validate_sample_spec(s)


def test_beat_spans_follow_the_spoken_sentences():
    spans = even_spans()
    times = beat_spans(pilot(), spans)
    assert len(times) == len(PILOT["beats"]) and times[0][0] == pytest.approx(0.0)
    assert all(a[1] == pytest.approx(b[0]) for a, b in zip(times, times[1:]))
    assert all(a[0] < b[0] for a, b in zip(times, times[1:]))
    first_of_sentence_3 = next(i for i, b in enumerate(PILOT["beats"]) if b["phrase"] == "But that idea is incorrect")
    assert times[first_of_sentence_3][0] == pytest.approx(spans[2][0])  # a one-beat sentence starts with its sentence
    with pytest.raises(ValueError, match="timing spans"):
        beat_spans(pilot(), spans[:-1])


def test_orbit_keeps_earth_exactly_as_far_from_the_sun_and_the_axis_direction_fixed():
    spans = even_spans()
    times = beat_spans(pilot(), spans)
    duration = spans[-1][1]
    tilt_done = next(i for i, b in enumerate(PILOT["beats"]) if b["phrase"] == "tilted instead of standing")
    seen = []
    for k in range(0, int(duration * 10)):
        t = k / 10
        earth = next((o for o in scene_state(pilot(), t, duration, times)["objects"] if o["id"] == "earth"), None)
        if earth and t > times[tilt_done][1]:
            seen.append(earth)
            assert math.dist(earth["pos"], [0, 1.2, 0]) == pytest.approx(2.4, abs=1e-6)
            assert earth["rot"] == pytest.approx([0, 0, 23.5])  # the axis never turns toward a star
    xs = [e["pos"][0] for e in seen]
    assert min(xs) < -2.3 and max(xs) > 2.3  # it really goes round: from December side to June side and back
    assert seen[-1]["pos"][0] == pytest.approx(-2.4, abs=0.05)


def test_hold_keeps_an_object_unchanged_but_requires_it_to_exist():
    s = pilot()
    s["beats"][0]["object"] = {"id": "earth", "action": "hold"}  # earth is not yet in the scene
    assert any("earth" in p for p in check_workshop_spec(s))


def test_framing_is_validated():
    s = pilot()
    s["framing"] = {"frame_all": 3, "distance_scale": 1}
    assert any("framing" in p for p in check_workshop_spec(s))


def test_real_frames_show_only_the_caption_and_the_workshop_when_chromium_is_present():
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    spans = even_spans()
    times = beat_spans(pilot(), spans)
    try:
        backdrop = WebGLBackdrop(270, 480, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        t_mid = (times[14][0] + times[14][1]) / 2
        frame = video_render._draw_workshop_frame(pilot(), t_mid, spans[-1][1], times, backdrop)
        later = video_render._draw_workshop_frame(pilot(), (times[-1][0] + times[-1][1]) / 2, spans[-1][1], times, backdrop)
    finally:
        backdrop.__exit__(None, None, None)
    assert frame.size == (270, 480) and frame.tobytes() != later.tobytes()
    bottom = frame.crop((0, 300, 270, 480))  # no panels, footers, titles or watermarks below the scene
    assert len(bottom.getcolors(maxcolors=1 << 20)) > 20  # a lit 3D floor, not a flat banner


def test_missing_chromium_fails_clearly_instead_of_falling_back(monkeypatch):
    class Boom:
        def __init__(self, *a, **k): pass
        def __enter__(self): raise WebGLUnavailable("no chromium here")
    monkeypatch.setattr("factflow.webgl_render.WebGLBackdrop", Boom)
    with pytest.raises(RuntimeError, match="needs headless Chromium"):
        video_render._open_backdrop(pilot())
