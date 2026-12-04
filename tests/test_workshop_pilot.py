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


def test_full_render_loop_with_stand_in_audio_produces_a_checked_video(tmp_path, monkeypatch):
    """Runs the real render_sample_video path (frame loop, FFmpeg, quality check) with silent audio at small size."""
    import shutil
    import re
    sf = pytest.importorskip("soundfile")
    pytest.importorskip("playwright")
    if any(shutil.which(x) is None for x in ("ffmpeg", "ffprobe", "espeak-ng")) or not Path(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").is_file():
        pytest.skip("FFmpeg, espeak-ng or DejaVu fonts are not installed.")
    monkeypatch.setattr(video_render, "WIDTH", 270)
    monkeypatch.setattr(video_render, "HEIGHT", 480)
    monkeypatch.setattr(video_render, "FPS", 4)
    monkeypatch.setattr(video_render, "WORKSHOP_FPS", 4)

    def fake_audio(text, path, voice="af_heart", **_):
        spans, t = [], 0.0
        for sentence in [x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x]:
            spans.append((t, t + len(sentence.split()) * 0.32))
            t = spans[-1][1] + 0.3
        sf.write(str(path), [0.0] * int(24000 * t), 24000)
        return spans

    monkeypatch.setattr(video_render, "_generate_kokoro_audio", fake_audio)
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(PILOT))
    try:
        result = video_render.render_sample_video(spec_path, tmp_path / "out")
    except RuntimeError as exc:
        if "Chromium" in str(exc) and not os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            pytest.skip(str(exc))
        raise
    meta = json.loads(Path(result["metadata"]).read_text())
    assert meta["visual_profile"] == "warm_workshop_low_poly_v1" and "workshop" in meta["animation"]
    assert meta["fps"] == 4 and result["fps"] == 4
    srt = Path(result["captions"]).read_text()
    assert "But that idea is incorrect" in srt and max(len(l.split()) for l in srt.splitlines() if l and not l[0].isdigit()) <= 5
    assert Path(result["video"]).stat().st_size > 0


def test_frame_rate_defaults_to_thirty_for_the_workshop_and_can_be_set_per_spec():
    assert video_render.fps_for({"visual_profile": video_render.WORKSHOP_PROFILE}) == 30
    assert video_render.fps_for({"visual_profile": "sky_blue_v1"}) == video_render.FPS == 24
    assert video_render.fps_for({"visual_profile": video_render.WORKSHOP_PROFILE, "fps": 24}) == 24
    assert video_render.fps_for({"fps": 60}) == 60


@pytest.mark.parametrize("bad", [0, 5, 61, 29.97, "30", True, -30])
def test_an_unusable_frame_rate_is_refused_before_rendering(bad):
    with pytest.raises(ValueError, match="fps must be a whole number"):
        video_render.fps_for({"fps": bad})
    spec = json.loads(json.dumps(PILOT))
    spec["fps"] = bad
    with pytest.raises(ValueError, match="fps must be"):
        video_render.validate_sample_spec(spec)
