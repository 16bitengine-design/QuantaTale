import math
import wave

import pytest

from factflow import cartoon, narration

SCRIPT = {"chapters": [
    {"id": "hook", "beats": [{"narration": "Every river starts somewhere."}, {"narration": "This one starts at Jinja."}]},
    {"id": "ch1", "beats": [{"narration": "Look closer."}]},
]}


def fake_engine(text, voice):
    n = int(24000 * 0.1 * len(text.split()))  # 0.1 s per word
    return [math.sin(i / 20) * 0.3 for i in range(n)], 24000, None


def test_timeline_has_real_durations_start_offsets_and_estimated_word_timing(tmp_path):
    tl = narration.synthesize(SCRIPT, tmp_path, engine=fake_engine)
    assert [b["file"] for b in tl["beats"]] == ["c01b01.wav", "c01b02.wav", "c02b01.wav"]
    assert tl["beats"][0]["seconds"] == pytest.approx(0.4 + 0.12)
    assert tl["beats"][1]["start"] == pytest.approx(tl["beats"][0]["seconds"])
    assert tl["total_seconds"] == pytest.approx(sum(b["seconds"] for b in tl["beats"]))
    words = tl["beats"][0]["words"]
    assert [w["word"] for w in words] == ["Every", "river", "starts", "somewhere."]
    assert words[0]["start"] == 0 and words[-1]["end"] == pytest.approx(tl["beats"][0]["seconds"])
    assert tl["beats"][0]["timing"] == "estimated"


def test_engine_word_timings_are_used_when_available(tmp_path):
    def engine(text, voice):
        return [0.1] * 24000, 24000, [("Hi", 0.0, 0.4), ("there", 0.4, 0.9)]
    tl = narration.synthesize({"chapters": [{"id": "hook", "beats": [{"narration": "Hi there"}]}]}, tmp_path, engine=engine)
    assert tl["beats"][0]["timing"] == "engine" and tl["beats"][0]["words"][1]["end"] == 0.9


def test_wavs_are_valid_and_concatenate(tmp_path):
    tl = narration.synthesize(SCRIPT, tmp_path, engine=fake_engine)
    joined = narration.concat_audio(tl, tmp_path, tmp_path / "all.wav")
    with wave.open(str(joined)) as w:
        assert w.getframerate() == 24000 and w.getnframes() / 24000 == pytest.approx(tl["total_seconds"], abs=0.01)


def test_only_kokoro_voices_and_silence_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        narration.synthesize(SCRIPT, tmp_path, engine=fake_engine, voice="espeak")
    with pytest.raises(RuntimeError, match="no audio"):
        narration.synthesize(SCRIPT, tmp_path, engine=lambda t, v: ([], 24000, None))


def test_scenes_take_the_length_of_their_narration(tmp_path):
    tl = narration.synthesize(SCRIPT, tmp_path, engine=fake_engine)
    scenes = [{"seconds": 9} for _ in range(3)]
    assert [s["seconds"] for s in narration.apply_timeline(scenes, tl)] == [b["seconds"] for b in tl["beats"]]
    with pytest.raises(ValueError):
        narration.apply_timeline(scenes[:2], tl)


def test_script_scenes_can_be_narrated_end_to_end_into_video(tmp_path):
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    tl = narration.synthesize(SCRIPT, tmp_path, engine=fake_engine)
    scenes = narration.apply_timeline(cartoon.scenes_from_script(
        {"chapters": [{"id": c["id"], "beats": [{**b, "visual": {"type": "title"}} for b in c["beats"]]} for c in SCRIPT["chapters"]]}), tl)
    audio = narration.concat_audio(tl, tmp_path, tmp_path / "n.wav")
    out = cartoon.render_video(scenes, tmp_path / "v.mp4", size=(108, 192), fps=8, audio=audio)
    assert out.stat().st_size > 1000
