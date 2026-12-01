import copy
import json
import math
import os
from pathlib import Path

import pytest

from factflow.webgl_render import WebGLBackdrop, WebGLUnavailable
from factflow.workshop import beat_timeline, check_workshop_spec, scene_state

DURATION = 16.0
SPEC = json.loads((Path(__file__).parent / "fixtures" / "workshop_demo.json").read_text())


def spec():
    return copy.deepcopy(SPEC)


def ids(state):
    return [o["id"] for o in state["objects"]]


def test_fixture_is_a_valid_workshop_storyboard():
    assert check_workshop_spec(spec()) == []


def test_undefined_objects_shapes_and_bad_changes_are_reported():
    s = spec()
    s["beats"][1]["object"]["id"] = "ghost"
    s["objects"]["can"]["shape"] = "teapot"
    s["beats"][2]["object"]["to"] = {"mass": 5}
    problems = " | ".join(check_workshop_spec(s))
    assert "'ghost' has no definition" in problems
    assert "shape must be one of" in problems
    assert "'to' may only set" in problems


def test_beat_timeline_is_contiguous_and_follows_word_counts_or_audio_spans():
    times = beat_timeline(SPEC["beats"], DURATION)
    assert times[0][0] == 0.0 and times[-1][1] == DURATION
    assert all(a[1] == b[0] for a, b in zip(times, times[1:]))
    long_beat = [i for i, b in enumerate(SPEC["beats"]) if len(b["phrase"].split()) == 8][0]
    short_beat = [i for i, b in enumerate(SPEC["beats"]) if len(b["phrase"].split()) == 4][0]
    assert times[long_beat][1] - times[long_beat][0] > times[short_beat][1] - times[short_beat][0]
    spans = [(i * 2.0, i * 2.0 + 1.5) for i in range(len(SPEC["beats"]))]
    assert [round(s, 3) for s, _ in beat_timeline(SPEC["beats"], DURATION, spans)] == [i * 2.0 for i in range(len(spans))]


def test_objects_are_added_once_and_then_persist():
    seen = {}
    for i in range(int(DURATION * 10) + 1):
        for oid in ids(scene_state(spec(), i / 10, DURATION)):
            seen.setdefault(oid, i / 10)
    assert list(seen) == ["can", "lid", "piston", "wheel"]  # appear in beat order
    final = ids(scene_state(spec(), DURATION, DURATION))
    assert final == ["can", "lid", "piston", "wheel"]  # nothing swapped out or lost


def test_added_objects_pop_in_with_overshoot_and_settle():
    t_lid = beat_timeline(SPEC["beats"], DURATION)[1][0]
    scale = lambda t: next(o for o in scene_state(spec(), t, DURATION)["objects"] if o["id"] == "lid")["scale"]
    assert scale(t_lid + 0.01) < 0.2
    assert max(scale(t_lid + k / 50) for k in range(1, 40)) > 1.0
    assert scale(t_lid + 1.5) == pytest.approx(1.0)


def test_changes_accumulate_and_finish_inside_their_beat():
    start, end = beat_timeline(SPEC["beats"], DURATION)[2]  # lid pops upward
    lid = lambda t: next(o for o in scene_state(spec(), t, DURATION)["objects"] if o["id"] == "lid")
    assert lid(start)["pos"][1] == pytest.approx(1.28)
    assert lid(end)["pos"][1] == pytest.approx(3.2)
    assert lid(DURATION)["pos"][1] == pytest.approx(3.2)  # stays where the story left it
    piston = next(o for o in scene_state(spec(), DURATION, DURATION)["objects"] if o["id"] == "piston")
    assert piston["pos"][1] == pytest.approx(0.8) and piston["color"] == "#c9473a"
    wheel = next(o for o in scene_state(spec(), DURATION, DURATION)["objects"] if o["id"] == "wheel")
    assert wheel["spin"] == pytest.approx(360.0)


def test_removed_objects_shrink_away():
    s = spec()
    s["narration"] += " Now the lid is gone."
    s["beats"].append({"phrase": "Now the lid is gone", "role": "setup",
                       "object": {"id": "lid", "action": "remove"}, "camera": "hold"})
    assert check_workshop_spec(s) == []
    assert "lid" not in ids(scene_state(s, DURATION, DURATION))


def test_camera_is_one_continuous_take_and_stays_inside_the_room():
    prev, worst = None, 0.0
    for i in range(int(DURATION * 30) + 1):
        cam = scene_state(spec(), i / 30, DURATION)["camera"]
        assert -6.5 < cam["pos"][0] < 12 and cam["pos"][2] > -5.0 and 0.5 < cam["pos"][1] < 8
        flat = cam["pos"] + cam["look"]
        if prev:
            worst = max(worst, math.dist(flat[:3], prev[:3]), math.dist(flat[3:], prev[3:]))
        prev = flat
    assert worst < 0.2  # 30 fps: no cuts or jumps between frames


def test_camera_shows_every_object_on_stage_when_pulling_back():
    beat = next(i for i, b in enumerate(SPEC["beats"]) if b["camera"] == "pull_back" and b["object"]["id"] == "wheel")
    _, end = beat_timeline(SPEC["beats"], DURATION)[beat]
    state = scene_state(spec(), end - 0.01, DURATION)
    cam, look = state["camera"]["pos"], state["camera"]["look"]
    forward = [look[i] - cam[i] for i in range(3)]
    norm = math.sqrt(sum(c * c for c in forward))
    half_h = math.radians(state["camera"]["fov"] / 2)
    for o in state["objects"]:
        if o["id"] == "lid":
            continue  # the lid has popped out of the top of the shot on purpose
        v = [o["pos"][i] - cam[i] for i in range(3)]
        angle = math.acos(sum(a * b for a, b in zip(v, forward)) / (norm * math.sqrt(sum(c * c for c in v))))
        assert angle < half_h * 1.2, o["id"]


def test_real_workshop_frames_when_chromium_is_present():
    pytest.importorskip("playwright")
    pytest.importorskip("PIL")
    try:
        backdrop = WebGLBackdrop(270, 480, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        a = backdrop.state_frame(scene_state(spec(), 3.0, DURATION))
        b = backdrop.state_frame(scene_state(spec(), 3.0, DURATION))
        c = backdrop.state_frame(scene_state(spec(), 13.0, DURATION))
    finally:
        backdrop.__exit__(None, None, None)
    assert a.size == (270, 480)
    assert a.tobytes() == b.tobytes()  # deterministic
    assert a.tobytes() != c.tobytes()  # the story visibly progressed
    assert len(a.getcolors(maxcolors=1 << 20)) > 50  # a drawn scene, not a flat colour
