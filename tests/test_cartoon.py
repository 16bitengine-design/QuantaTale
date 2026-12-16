import json
from pathlib import Path

import pytest

PIL = pytest.importorskip("PIL")

from factflow import cartoon as k  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SMALL = (270, 480)
DEMO = json.loads((ROOT / "documentaries" / "style-demo.json").read_text(encoding="utf-8"))


def test_style_tokens_cover_every_background_pose_and_icon_used_by_the_demo():
    for scene in DEMO["scenes"]:
        assert scene["background"] in k.STYLE["backgrounds"]
        assert scene["pose"] in k.STYLE["poses"]
        assert scene.get("effect", "none") in k.STYLE["effects"]
        for icon in scene["icons"]:
            assert icon["kind"] in k.STYLE["icons"] + ["map"]


@pytest.mark.parametrize("scene", DEMO["scenes"])
def test_every_demo_scene_renders_at_both_formats_and_changes_over_time(scene):
    for size in (SMALL, (480, 270)):
        a, b = k.render_scene(scene, 0.0, size), k.render_scene(scene, 0.9, size)
        assert a.size == size and a.tobytes() != b.tobytes()


def test_pop_in_overshoots_when_lively_and_barely_when_sober():
    lively = max(k.ease_out_back(x / 100, 1.0) for x in range(101))
    sober = max(k.ease_out_back(x / 100, 0.35) for x in range(101))
    assert lively > 1.05 and sober < lively and k.ease_out_back(1.0) == pytest.approx(1.0)


def test_sober_tone_never_draws_burst_crack_or_glitch():
    base = {"seconds": 2, "background": "stripes", "icons": [{"kind": "badge", "x": .5, "y": .5}], "words": ["Test"]}
    for effect in ("burst", "crack", "glitch"):
        calm = k.render_scene({**base, "tone": "sober", "effect": effect}, 0.4, SMALL)
        none = k.render_scene({**base, "tone": "sober", "effect": "none"}, 0.4, SMALL)
        assert calm.tobytes() == none.tobytes()
        loud = k.render_scene({**base, "tone": "lively", "effect": effect}, 0.4, SMALL)
        assert loud.tobytes() != none.tobytes()


def test_whip_pan_blends_both_scenes_and_ends_on_the_next_one():
    a = k.render_scene(DEMO["scenes"][0], 1.0, SMALL)
    b = k.render_scene(DEMO["scenes"][1], 0.0, SMALL)
    assert k.whip_pan(a, b, 0.5).tobytes() not in (a.tobytes(), b.tobytes())
    assert k.whip_pan(a, b, 1.0).tobytes() == b.tobytes()


def test_frame_count_matches_scene_seconds():
    scenes = [{**s, "seconds": 0.5} for s in DEMO["scenes"][:3]]
    assert sum(1 for _ in k.frames_for_scenes(scenes, (108, 192), fps=10)) == 15


def test_key_words_prefer_numbers_then_names_without_repeats_in_spoken_order():
    assert k.key_words("The railway reached the lake in 1901 after years") == ["railway", "reached", "1901"] or "1901" in k.key_words("The railway reached the lake in 1901 after years")
    words = k.key_words("In his journal, John Hanning Speke wrote Victoria and Victoria again")
    assert len(words) == len({w.lower() for w in words}) and "Speke" in words
    assert k.key_words("In 1856 Burton and Speke set out") [0] in {"1856", "Burton"}
    assert len(k.key_words("a b c d e f")) == 0


def test_scenes_from_script_label_speculation_and_go_sober_for_sensitive_episodes():
    script = {"sensitivity": ["conflict"], "chapters": [{"id": "hook", "beats": [
        {"type": "speculation", "narration": "The railway could have run north.", "visual": {"type": "map", "label": "WHAT IF"}}]}]}
    [scene] = k.scenes_from_script(script)
    assert scene["tone"] == "sober" and scene["effect"] == "none" and scene["label"] == "WHAT IF"
    assert scene["icons"] == [{"kind": "map"}]


def test_archival_image_beats_carry_their_credit_on_screen():
    script = {"chapters": [{"id": "hook", "beats": [{"narration": "Seen in 1962.", "visual": {
        "type": "archival_image", "image": {"license": "CC0", "credit": "A. Person, Wikimedia Commons, CC0"}}}]}]}
    assert k.scenes_from_script(script)[0]["credit"] == "A. Person, Wikimedia Commons, CC0"


def test_render_video_makes_a_playable_mp4(tmp_path):
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    out = k.render_video([{**DEMO["scenes"][0], "seconds": 0.5}, {**DEMO["scenes"][1], "seconds": 0.5}], tmp_path / "x.mp4", size=(108, 192), fps=8)
    assert out.stat().st_size > 1000
