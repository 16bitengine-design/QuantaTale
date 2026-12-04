import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

from factflow import segmented_render as seg
from factflow import video_render
from factflow.cli import main

sf = pytest.importorskip("soundfile", reason="soundfile is needed for the stand-in audio")
PILOT = json.loads((Path(__file__).parents[1] / "examples" / "videos" / "earth-seasons-workshop.json").read_text())


@pytest.mark.parametrize("frames,fps,seconds", [(1, 30, 60), (1800, 30, 60), (1801, 30, 60), (95, 4, 10), (7, 4, 2), (123456, 30, 45.5)])
def test_segments_cover_every_frame_exactly_once(frames, fps, seconds):
    parts = seg.plan_segments(frames, fps, seconds)
    assert parts[0]["start_frame"] == 0 and parts[-1]["end_frame"] == frames
    assert all(a["end_frame"] == b["start_frame"] for a, b in zip(parts, parts[1:]))
    assert [p["index"] for p in parts] == list(range(len(parts)))
    assert all(p["end_frame"] > p["start_frame"] for p in parts)
    assert all(p["end_frame"] - p["start_frame"] <= max(1, round(seconds * fps)) for p in parts)


def test_nonsense_segment_plans_are_refused():
    with pytest.raises(ValueError):
        seg.plan_segments(0, 30, 60)
    with pytest.raises(ValueError, match="at least"):
        seg.plan_segments(100, 30, 0.5)


def test_only_the_workshop_profile_can_be_segmented(tmp_path):
    spec = dict(PILOT, visual_profile="sky_blue_v1")
    path = tmp_path / "s.json"
    path.write_text(json.dumps(spec))
    with pytest.raises(ValueError):
        seg.prepare(path, tmp_path / "out")


def test_steps_refuse_to_run_out_of_order(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(PILOT))
    with pytest.raises(RuntimeError, match="run 'prepare' first"):
        seg.render_segment(path, tmp_path / "out", 0)
    with pytest.raises(RuntimeError, match="run 'prepare' first"):
        seg.join(path, tmp_path / "out")


@pytest.fixture
def tiny(monkeypatch):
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


def _skip_without_chromium(call):
    try:
        return call()
    except RuntimeError as exc:
        if "Chromium" in str(exc) and not os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            pytest.skip(str(exc))
        raise


def test_prepare_segment_join_gives_the_same_frame_count_as_the_single_job_render(tiny, tmp_path):
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(PILOT))
    whole = _skip_without_chromium(lambda: video_render.render_sample_video(spec_path, tmp_path / "whole"))
    out = tmp_path / "parts"
    plan = seg.prepare(spec_path, out, segment_seconds=10)
    assert len(plan["segments"]) >= 2 and plan["fps"] == 4
    for part in plan["segments"]:
        seg.render_segment(spec_path, out, part["index"])
    joined = seg.join(spec_path, out)
    assert joined["frames"] == plan["frame_count"] and abs(joined["duration_seconds"] - whole["duration_seconds"]) < 0.6
    assert abs(joined["duration_seconds"] - whole["duration_seconds"]) < 0.6
    meta = json.loads(Path(joined["metadata"]).read_text())
    assert meta["segments"] == len(plan["segments"]) and meta["publication_status"] == "sample_not_approved_for_publication"
    assert (out / "captions.srt").read_text().startswith("1\n00:00:00,000")


def test_a_missing_or_wrong_segment_stops_the_join(tiny, tmp_path):
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(PILOT))
    out = tmp_path / "parts"
    plan = seg.prepare(spec_path, out, segment_seconds=10)
    _skip_without_chromium(lambda: seg.render_segment(spec_path, out, 0))
    with pytest.raises(RuntimeError, match="Segment 1 is missing"):
        seg.join(spec_path, out)
    for part in plan["segments"][1:]:
        seg.render_segment(spec_path, out, part["index"])
    last = plan["segments"][-1]["index"]
    shutil.copy(out / "segments" / f"seg-{last:03d}.mp4", out / "segments" / "seg-000.mp4")  # right file type, wrong frame count
    with pytest.raises(RuntimeError, match="Segment 0 has .* frames but the plan expects 40"):
        seg.join(spec_path, out)


def test_cli_steps_report_errors_cleanly(tmp_path, monkeypatch, capsys):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(PILOT))
    monkeypatch.setattr(sys, "argv", ["quantatale", "render-segmented", "segment", str(path), "--output-dir", str(tmp_path / "o")])
    assert main() == 1 and "--index is required" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["quantatale", "render-segmented", "join", str(path), "--output-dir", str(tmp_path / "o")])
    assert main() == 1 and "SEGMENTED RENDER ERROR" in capsys.readouterr().err
