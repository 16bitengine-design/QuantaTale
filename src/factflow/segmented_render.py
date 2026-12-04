"""Render a long workshop video in independent segments, so one GitHub Actions job never has to hold a whole documentary.

Three steps, each its own command and each safe to run in a separate job:

1. ``prepare``: validate the spec, make the narration once, and write ``plan.json`` (timing, frame rate, and the exact frame
   range of every segment) plus ``captions.srt``.
2. ``render_segment``: render frames ``[start, end)`` of one segment to ``segments/seg-NNN.mp4`` (video only). A frame depends
   only on its time, so segments can be rendered in any order, in parallel, on different machines.
3. ``join``: check every segment is present and has its expected frames, concatenate them, add the narration, and run the same
   quality check as the single-job render (video and audio streams, size, and length within 1 s of the narration).

Only the workshop profile is segmented. Segment boundaries are whole frames, so the joined video has exactly the frame count
the single-job render would have.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import video_render as vr
from .production_standards import PRODUCTION_STANDARDS, validate_production_voice

DEFAULT_SEGMENT_SECONDS = 60.0
MIN_SEGMENT_SECONDS = 2.0
PLAN_NAME = "plan.json"


def plan_segments(frame_count: int, fps: int, segment_seconds: float) -> list[dict[str, int]]:
    """Consecutive whole-frame ranges that cover ``frame_count`` exactly, with no gap or overlap."""
    if frame_count < 1:
        raise ValueError("A video needs at least one frame.")
    if segment_seconds < MIN_SEGMENT_SECONDS:
        raise ValueError(f"Segments must be at least {MIN_SEGMENT_SECONDS:g} seconds long.")
    per = max(1, round(segment_seconds * fps))
    count = math.ceil(frame_count / per)
    return [{"index": i, "start_frame": i * per, "end_frame": min(frame_count, (i + 1) * per)} for i in range(count)]


def _require_tools(*names: str) -> None:
    for name in names:
        if shutil.which(name) is None:
            raise RuntimeError(f"Required free system tool '{name}' was not found.")


def _load_plan(out_dir: Path) -> dict[str, Any]:
    path = out_dir / PLAN_NAME
    if not path.is_file():
        raise RuntimeError(f"No {PLAN_NAME} in {out_dir}; run 'prepare' first.")
    return json.loads(path.read_text(encoding="utf-8"))


def prepare(spec_path: str | Path, out_dir: str | Path, segment_seconds: float = DEFAULT_SEGMENT_SECONDS) -> dict[str, Any]:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    vr.validate_sample_spec(spec)
    if spec.get("visual_profile") != vr.WORKSHOP_PROFILE:
        raise ValueError("Segmented rendering supports the workshop profile only.")
    _require_tools("ffmpeg", "ffprobe", "espeak-ng")
    out_dir = Path(out_dir)
    (out_dir / "segments").mkdir(parents=True, exist_ok=True)
    audio_path = out_dir / "narration.wav"
    spans = vr._generate_kokoro_audio(spec["narration"], audio_path, voice=validate_production_voice(spec))
    import soundfile as sf
    duration = float(sf.info(str(audio_path)).duration)
    if duration <= 0:
        raise RuntimeError("Narration audio is empty; nothing to render.")
    from .workshop import beat_spans
    beats = beat_spans(spec, spans)
    beats[0] = (0.0, beats[0][1])
    fps = vr.fps_for(spec)
    frame_count = math.ceil(duration * fps)
    plan = {"schema_version": 1, "width": vr.WIDTH, "height": vr.HEIGHT, "fps": fps, "duration": duration, "frame_count": frame_count,
            "spans": [list(s) for s in spans], "beat_times": [list(b) for b in beats],
            "segments": plan_segments(frame_count, fps, segment_seconds), "spec": Path(spec_path).name}
    (out_dir / PLAN_NAME).write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    with (out_dir / "captions.srt").open("w", encoding="utf-8") as handle:
        for n, ((a, b), beat) in enumerate(zip(beats, spec["beats"]), 1):
            handle.write(f"{n}\n{vr._timestamp(a)} --> {vr._timestamp(b)}\n{beat['phrase']}\n\n")
    return plan


def render_segment(spec_path: str | Path, out_dir: str | Path, index: int) -> dict[str, Any]:
    out_dir = Path(out_dir)
    plan = _load_plan(out_dir)
    if not 0 <= index < len(plan["segments"]):
        raise ValueError(f"Segment {index} does not exist; this plan has {len(plan['segments'])} segment(s).")
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    vr.validate_sample_spec(spec)
    if (plan["width"], plan["height"]) != (vr.WIDTH, vr.HEIGHT):
        raise RuntimeError("The render size changed since 'prepare'; run it again.")
    _require_tools("ffmpeg")
    seg = plan["segments"][index]
    fps, duration = plan["fps"], plan["duration"]
    beats = [tuple(b) for b in plan["beat_times"]]
    frames = seg["end_frame"] - seg["start_frame"]
    path = out_dir / "segments" / f"seg-{index:03d}.mp4"
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
               "-s:v", f"{vr.WIDTH}x{vr.HEIGHT}", "-r", str(fps), "-i", "-", "-frames:v", str(frames), "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "20", "-bf", "0", "-pix_fmt", "yuv420p", "-an", str(path)]  # no B-frames: their delay shifts timestamps when segments are joined
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    web_scene, _ = vr._open_backdrop(spec)
    try:
        assert process.stdin is not None
        for frame_index in range(seg["start_frame"], seg["end_frame"]):
            frame = vr._draw_workshop_frame(spec, frame_index / fps, duration, beats, web_scene)
            process.stdin.write(frame.tobytes())
        process.stdin.close()
        stderr = process.stderr.read().decode("utf-8", errors="replace") if process.stderr else ""
        if process.wait() != 0:
            raise RuntimeError(f"FFmpeg segment encoding failed: {stderr[-2000:]}")
    except Exception:
        process.kill()
        process.wait()
        raise
    finally:
        if web_scene is not None:
            web_scene.__exit__(None, None, None)
    return {"segment": index, "frames": frames, "path": str(path)}


def _probe(path: Path, entries: str) -> dict[str, Any]:
    out = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", entries, "-of", "json", str(path)],
                         check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def join(spec_path: str | Path, out_dir: str | Path) -> dict[str, Any]:
    out_dir = Path(out_dir)
    plan = _load_plan(out_dir)
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    _require_tools("ffmpeg", "ffprobe")
    parts: list[Path] = []
    for seg in plan["segments"]:
        path = out_dir / "segments" / f"seg-{seg['index']:03d}.mp4"
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"Segment {seg['index']} is missing or empty; render it before joining.")
        info = _probe(path, "stream=nb_read_frames")
        got = int((info.get("streams") or [{}])[0].get("nb_read_frames", -1))
        want = seg["end_frame"] - seg["start_frame"]
        if got != want:
            raise RuntimeError(f"Segment {seg['index']} has {got} frames but the plan expects {want}.")
        parts.append(path)
    listing = out_dir / "segments" / "list.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    video_path = out_dir / "quantatale-sample-vertical.mp4"
    # No -shortest: the video may run under one frame past the narration, but it is never trimmed, so every planned frame is kept.
    result = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                             "-i", str(out_dir / "narration.wav"), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                             "-b:a", "128k", "-movflags", "+faststart", str(video_path)], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg join failed: {result.stderr[-2000:]}")
    thumbnail = out_dir / "thumbnail.png"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1", "-i", str(video_path), "-frames:v", "1", str(thumbnail)],
                   check=True)
    probe = _probe(video_path, "stream=codec_type,codec_name,width,height,nb_read_frames:format=duration")
    video = next((s for s in probe["streams"] if s.get("codec_type") == "video"), None)
    audio = next((s for s in probe["streams"] if s.get("codec_type") == "audio"), None)
    encoded = float(probe.get("format", {}).get("duration", 0))
    if not video or not audio:
        raise RuntimeError("Quality check failed: encoded MP4 must contain both video and audio.")
    if (video.get("width"), video.get("height")) != (plan["width"], plan["height"]):
        raise RuntimeError("Quality check failed: video dimensions do not match the 9:16 preset.")
    if int(video.get("nb_read_frames", -1)) != plan["frame_count"]:
        raise RuntimeError(f"Quality check failed: joined video has {video.get('nb_read_frames')} frames, expected {plan['frame_count']}.")
    if abs(encoded - plan["duration"]) > 1.0 or not video_path.stat().st_size:
        raise RuntimeError(f"Quality check failed: encoded video lasts {encoded:.1f}s but the narration lasts {plan['duration']:.1f}s, "
                           "or the file is empty.")
    metadata = {
        "schema_version": 1, "project": "QuantaTale", "title": spec["title"], "format": "vertical_9_16",
        "width": plan["width"], "height": plan["height"], "fps": plan["fps"], "duration_seconds": round(encoded, 3),
        "video_codec": video.get("codec_name"), "audio_codec": audio.get("codec_name"),
        "segments": len(plan["segments"]), "narration_engine": PRODUCTION_STANDARDS["narration_engine"],
        "narration_voice": validate_production_voice(spec), "visual_profile": vr.WORKSHOP_PROFILE,
        "animation": "one continuous three.js workshop take driven by a beat storyboard, rendered in segments",
        "visual_scenes": [str(b["phrase"]) for b in spec["beats"]], "render_engine": "FFmpeg", "sources": spec["sources"],
        "publication_status": "sample_not_approved_for_publication", "editorial_review_required": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files": [video_path.name, "narration.wav", "captions.srt", thumbnail.name],
    }
    (out_dir / "sample-metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"video": str(video_path), "duration_seconds": round(encoded, 3), "fps": plan["fps"], "frames": plan["frame_count"],
            "segments": len(plan["segments"]), "size_bytes": video_path.stat().st_size, "metadata": str(out_dir / "sample-metadata.json")}
