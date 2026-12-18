import pytest
from PIL import Image

from factflow import cartoon, documentary, pictures

SCRIPT = {"chapters": [{"id": "hook", "beats": [
    {"narration": "A lake at dawn.", "visual": {"type": "scene", "pictures": [{"depicts": "water", "ai_prompt": "a lake at dawn with mist"}]}},
    {"narration": "A king in his court.", "visual": {"type": "scene", "pictures": [
        {"depicts": "historical_scene", "ai_prompt": "a king seated in a reed court"},
        {"depicts": "generic_object", "ai_prompt": "a royal drum on a woven mat"}]}},
    {"narration": "No pictures here.", "visual": {"type": "scene"}}]}]}


def _png(tmp_path):
    p = tmp_path / "s.png"
    Image.new("RGB", (512, 384), (200, 120, 60)).save(p)
    return p.read_bytes()


def test_jobs_are_content_addressed_and_labelled():
    jobs = pictures.jobs(SCRIPT)
    assert [j["key"] for j in jobs] == ["0:0", "0:1", "0:1"]
    assert jobs[1]["label"] == "AI RECONSTRUCTION" and jobs[0]["label"] == "AI ILLUSTRATION"
    assert jobs[1]["suffix"] == pictures.FIGURE_SUFFIX and jobs[0]["suffix"] == pictures.PLACE_SUFFIX
    assert jobs[2]["suffix"] == pictures.OBJECT_SUFFIX and "Uganda" in pictures.PLACE_SUFFIX and "Dubai" in pictures.NEGATIVE
    assert len({j["file"] for j in jobs}) == 3


def test_generate_draws_each_picture_once_and_reuses_on_rerun(tmp_path):
    calls = []

    def gen(prompt, suffix="", seed=0):
        calls.append(prompt)
        return _png(tmp_path)
    first = pictures.generate(SCRIPT, tmp_path / "p", gen)
    again = pictures.generate(SCRIPT, tmp_path / "p", gen)
    assert first["made"] == 3 and again["reused"] == 3 and len(calls) == 3


def test_shards_split_the_work_without_overlap(tmp_path):
    seen = []

    def gen(prompt, suffix="", seed=0):
        seen.append(prompt)
        return _png(tmp_path)
    for i in range(3):
        pictures.generate(SCRIPT, tmp_path / f"s{i}", gen, shard=(i, 3))
    assert sorted(seen) == sorted(j["prompt"] for j in pictures.jobs(SCRIPT))


def test_safety_block_retries_with_new_seed_then_skips(tmp_path):
    seeds = []

    def gen(prompt, suffix="", seed=0):
        seeds.append(seed)
        raise pictures.Blocked("nope")
    out = pictures.generate(SCRIPT, tmp_path, gen)
    assert out["made"] == 0 and len(out["skipped"]) == 3 and not out["failed"] and set(seeds) == {0, 1, 2}


def test_real_errors_are_reported_as_failures(tmp_path):
    def gen(prompt, suffix="", seed=0):
        raise OSError("no network")
    out = pictures.generate(SCRIPT, tmp_path, gen)
    assert len(out["failed"]) == 3 and "no network" in out["failed"][0]


def test_manifest_lists_found_pictures_and_reports_missing(tmp_path):
    pictures.generate(SCRIPT, tmp_path, lambda p, suffix="", seed=0: _png(tmp_path), shard=(0, 1))
    (tmp_path / pictures.jobs(SCRIPT)[0]["file"]).unlink()
    manifest = pictures.build_manifest(SCRIPT, tmp_path)
    assert len(manifest["0:1"]) == 2 and "0:0" not in manifest and len(manifest["_missing"]) == 1


def test_scenes_show_pictures_in_sequence_and_credit_them_as_ai(tmp_path):
    pictures.generate(SCRIPT, tmp_path, lambda p, suffix="", seed=0: _png(tmp_path))
    manifest = pictures.build_manifest(SCRIPT, tmp_path)
    scenes = cartoon.scenes_from_script(SCRIPT, manifest)
    assert len(scenes[1]["pictures"]) == 2 and scenes[1]["label"] == "AI RECONSTRUCTION"
    assert "not a photograph" in scenes[1]["credit"] and "pictures" not in scenes[2]
    first = cartoon.render_scene({**scenes[1], "seconds": 4.0}, 1.0, (270, 480)).tobytes()
    second = cartoon.render_scene({**scenes[1], "seconds": 4.0}, 3.0, (270, 480)).tobytes()
    assert first != second


def test_narrator_is_in_the_corner_with_or_without_pictures(tmp_path):
    scene = {"seconds": 3, "words": ["HELLO"], "pose": "point"}
    img = cartoon.render_scene(scene, 1.0, (540, 960))
    assert img.getpixel((10, 10)) != img.getpixel((int(540 * .8), int(960 * .84)))


def test_engine_selection():
    assert pictures.get_generator("local") is pictures.local_generator
    assert pictures.get_generator("hosted") is pictures.hosted_generator
    with pytest.raises(ValueError):
        pictures.get_generator("magic")


def _script_with(narration, pics):
    return {"chapters": [{"id": "hook", "beats": [{"type": "transition", "narration": narration, "visual": {"type": "scene", "pictures": pics}}]}]}


def test_validator_requires_enough_pictures_for_the_beat_length():
    long_beat = " ".join(["word"] * 20)  # ~8 s -> two pictures
    one = [{"depicts": "water", "ai_prompt": "a calm river at sunrise with mist"}]
    assert documentary._picture_errors(_script_with(long_beat, one)["chapters"][0]["beats"][0]["visual"], long_beat)
    assert not documentary._picture_errors({"pictures": one * 2}, long_beat)
    assert documentary._picture_errors({"type": "scene"}, "Short beat.")


def test_validator_rejects_unknown_subjects_and_tiny_prompts():
    errors = documentary._picture_errors({"pictures": [{"depicts": "photo", "ai_prompt": "x"}]}, "Short beat.")
    assert len(errors) == 2
