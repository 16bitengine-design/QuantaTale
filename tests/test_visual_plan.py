import copy
import json
import os
import sys
from pathlib import Path

import pytest

from factflow.cli import main
from factflow.visual_plan import plan_visuals
from factflow.webgl_render import WebGLBackdrop, WebGLUnavailable
from factflow.workshop import check_workshop_spec, scene_state
from factflow.workshop_worlds import suggest_world

FIXTURE = Path(__file__).parent / "fixtures" / "ladder_planned.json"


def script():
    return json.loads(FIXTURE.read_text())


def test_planned_fixture_gives_a_valid_complete_spec():
    spec, problems = plan_visuals(script())
    assert problems == [] and check_workshop_spec(spec) == []
    assert spec["world"] == "harbour"  # picked from the story's words (boat, float, water)
    assert spec["beats"][0]["role"] == "hook" and spec["beats"][0]["object"]["action"] == "add"
    assert all(len(b["phrase"].split()) <= 5 for b in spec["beats"])


def test_planning_is_deterministic():
    assert plan_visuals(script()) == plan_visuals(script())


def test_every_fix_changes_the_scene_and_tags_come_from_names():
    spec, _ = plan_visuals(script())
    solutions = [b for b in spec["beats"] if b["role"] == "solution"]
    assert solutions and all(b["object"]["action"] in ("add", "change") for b in solutions)
    assert {b["tag"] for b in spec["beats"] if b.get("tag")} == {"WATERPROOF LAYER", "BALLAST"}


def test_camera_follows_role_and_sentence_override():
    spec, _ = plan_visuals(script())
    first_fix = next(b for b in spec["beats"] if b["role"] == "solution")
    assert first_fix["camera"] == "push_in"
    assert any(b["camera"] == "orbit" for b in spec["beats"])  # the ballast fix asked for an orbit
    assert spec["beats"][-1]["camera"] == "hold"  # the call to action never moves the camera


def test_explicit_world_wins_over_keywords():
    s = script()
    s["visuals"]["world"] = "workshop"
    spec, problems = plan_visuals(s)
    assert problems == [] and spec["world"] == "workshop"
    s["visuals"]["world"] = "moon"
    assert any("visuals.world" in p for p in plan_visuals(s)[1])


def test_suggest_world_uses_keywords_and_falls_back_to_the_workshop():
    assert suggest_world("A bridge crosses the river") == "valley"
    assert suggest_world("The ship floats in the harbour") == "harbour"
    assert suggest_world("A road with traffic lights in a city") == "street"
    assert suggest_world("How a clock works") == "workshop"


def test_missing_objects_and_unshown_fix_are_refused():
    s = script()
    del s["visuals"]
    assert any("visuals.objects" in p for p in plan_visuals(s)[1])
    s = script()
    s["rungs"][0]["fix"] = s["rungs"][0]["fix"]["say"]  # a fix with no 'show'
    assert any("must 'show'" in p for p in plan_visuals(s)[1])
    s = script()
    s["rungs"][0]["fix"]["show"]["id"] = "ghost"
    assert any("ghost" in p or "defined in visuals.objects" in p for p in plan_visuals(s)[1])


def test_script_errors_are_passed_on_and_numbers_still_need_sources():
    s = script()
    s["claims"]["c1"]["source"] = "not-a-url"
    assert plan_visuals(s)[0] == {} and any(p.startswith("script:") for p in plan_visuals(s)[1])


def test_cli_writes_the_planned_spec(monkeypatch, tmp_path, capsys):
    out = tmp_path / "spec.json"
    monkeypatch.setattr(sys, "argv", ["quantatale", "visual-plan", str(FIXTURE), "--spec-out", str(out)])
    assert main() == 0
    spec = json.loads(out.read_text())
    assert check_workshop_spec(spec) == [] and "Preview only" in capsys.readouterr().out
    bad = copy.deepcopy(script())
    del bad["visuals"]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad))
    monkeypatch.setattr(sys, "argv", ["quantatale", "visual-plan", str(path), "--spec-out", str(tmp_path / "x.json")])
    assert main() == 1 and not (tmp_path / "x.json").exists()


def test_planned_spec_draws_in_real_chromium():
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    spec, _ = plan_visuals(script())
    try:
        backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        early = backdrop.state_frame(scene_state(spec, 1.0, 30.0))
        late = backdrop.state_frame(scene_state(spec, 25.0, 30.0))
    finally:
        backdrop.__exit__(None, None, None)
    assert early.tobytes() != late.tobytes()


def test_a_change_before_the_object_exists_becomes_its_addition():
    s = script()
    s["rungs"][0]["fix"]["show"] = {"id": "wax", "action": "change"}
    spec, problems = plan_visuals(s)
    assert problems == []
    first = next(b for b in spec["beats"] if b["role"] == "solution")
    assert first["object"] == {"id": "wax", "action": "add"}


def test_hyphenated_words_never_push_a_caption_past_five_words():
    from factflow.beats import _words
    from factflow.script_ladder import split_phrases
    sentence = "A well-known, state-of-the-art, long-term plan of the ocean-going ship worked."
    phrases = split_phrases(sentence)
    assert " ".join(phrases) == sentence and all(len(_words(p)) <= 5 for p in phrases)


def test_phrases_satisfy_both_word_counters_even_with_dashes_and_compounds():
    from factflow.beats import _words
    from factflow.script_ladder import split_phrases
    from factflow.workshop_captions import _word_key
    for sentence in ["The Moon spins once per orbit \u2014 so one side always faces us \u2014 in a locked dance.",
                     "A tidally-locked, long-term, well-known orbit - not a coincidence - keeps it steady.",
                     "One two three four five six seven eight nine ten eleven."]:
        phrases = split_phrases(sentence)
        assert " ".join(phrases) == sentence
        for p in phrases:
            assert len(_words(p)) <= 5 and len(p.split()) <= 5 and all(_word_key(w) is not None for w in p.split())


def test_a_pipe_starts_carrying_a_flow_when_it_appears():
    from factflow.visual_plan import flow_effect
    from factflow.workshop_models import tube
    t = tube([[0, 0, 0], [2, 0, 0]], 0.2, "#d0393f", "pipe")["obj"]
    e = flow_effect(t)
    assert e["kind"] == "flow" and e["path"][0][:2] == [0.0, 0.0] and e["path"][-1][:2] == [2.0, 0.0] and e["path"][0][2] > 0.2 and e["color"] != t["color"]


def test_planned_spec_switches_on_a_flow_for_each_pipe_shown():
    from factflow.ladder_writer import assemble
    from factflow.workshop import check_workshop_spec
    from factflow.visual_plan import plan_visuals
    from ladder_fixture import SOURCES, full_draft
    draft = full_draft()
    draft["visuals"] = {"model": "kidney"}
    ids = ["kidney", "renal_artery", "glomerulus", "ureter", "bladder", "renal_vein", "loop_of_henle", "collecting_duct", "proximal_tubule"]
    for rung, pid in zip(draft["rungs"], ids):
        rung["fix"]["show"]["id"] = pid
    spec, problems = plan_visuals(assemble(draft, SOURCES))
    assert problems == [] and check_workshop_spec(spec) == []
    from factflow.workshop_effects import _beat_events
    started = {ev["id"] for b in spec["beats"] for ev in _beat_events(b)}
    assert {"flow_renal_artery", "flow_ureter", "flow_renal_vein", "flow_loop_of_henle", "flow_collecting_duct"} <= started
    assert started == set(spec["effects"])  # every pipe of the machine flows, shown by a beat or not


def test_flow_effect_carries_colour_change_and_follows_a_coil():
    from factflow.visual_plan import flow_effect
    pipe = {"shape": "tube", "pos": [0, 0, 0], "radius": 0.2, "color": "#d0393f", "path": [[0, 0, 0], [1, 0, 0]],
            "flow": {"from": "#ff3b30", "to": "#4aa8ff"}}
    fx = flow_effect(pipe)
    assert (fx["color"], fx["color_end"]) == ("#ff3b30", "#4aa8ff")
    coil = {"shape": "coil", "pos": [0, 5, 0], "size": [2, 4, 2], "turns": 3, "color": "#e07a3f"}
    path = flow_effect(coil)["path"]
    assert len(path) == 37 and path[0][1] < path[-1][1]  # winds upward, one point per twelfth of a turn


def test_refrigerator_cabinet_is_open_and_flows_change_colour():
    from factflow.workshop_models import MODELS
    parts = MODELS["refrigerator"]["parts"]
    assert parts["cabinet"]["obj"]["shape"] == "shell" and "opacity" not in parts["cabinet"]["obj"]
    assert parts["food"]["obj"]["pos"][1] < parts["cabinet"]["obj"]["pos"][1]
    assert parts["hot_pipe"]["obj"]["flow"]["from"] != parts["cold_pipe"]["obj"]["flow"]["from"]


def test_figure_chip_keeps_hyphenated_unit_words_whole():
    from factflow.visual_plan import figure_overlays
    script = {"claims": {"c1": {"source": "https://example.org/x"}}}
    sentences = [{"role": "fix", "say": "Old gas refrigerators caused 22 carbon monoxide-related deaths.", "claims": ["c1"]}]
    chip = next(iter(figure_overlays(script, sentences).values()))
    assert chip["text"] == "22 MONOXIDE-RELATED DEATHS"  # the noun is kept; a leading modifier is dropped to fit the chip
