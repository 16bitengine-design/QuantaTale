import copy
import json
from pathlib import Path

import pytest

from factflow.beats import check_beats
from factflow.script_ladder import (check_script, compile_script, narration_text, skeleton_spec, split_phrases,
                                    validate_script)

LADDER = json.loads((Path(__file__).parent / "fixtures" / "ladder_demo.json").read_text())


def script():
    return copy.deepcopy(LADDER)


def errors(s):
    return check_script(s)["errors"]


def test_fixture_is_valid_and_compiles_in_story_order():
    assert errors(script()) == []
    validate_script(script())
    roles = [s["role"] for s in compile_script(script())]
    assert roles == ["hook", "problem", "fix", "name", "problem", "fix", "name", "more", "payoff", "callback", "cta"]
    assert narration_text(script()).startswith("If you fold a sheet of paper")
    tags = [s["tag"] for s in compile_script(script()) if s["role"] == "name"]
    assert tags == ["WATERPROOF LAYER", "BALLAST"]  # label text comes from "That's the ..."


def test_there_is_no_length_rule_one_rung_or_forty_both_pass():
    one = script()
    one["rungs"] = one["rungs"][:1]
    one["claims"] = {}
    assert errors(one) == []
    many = script()
    many["claims"] = {}
    many["rungs"] = [{"problem": f"But idea number {chr(97 + i % 26)} breaks down.", "fix": "So you add one more part."}
                     for i in range(40)]
    assert errors(many) == []


def test_every_problem_needs_its_fix_and_the_right_openers():
    s = script()
    del s["rungs"][0]["fix"]
    assert any("rung 1" in e and "fix" in e for e in errors(s))
    s = script()
    s["rungs"][0]["problem"] = "Put it in water, and it soaks through."
    assert any("rung 1" in e and "But" in e for e in errors(s))
    s = script()
    s["rungs"][1]["fix"] = "You add a pebble."
    assert any("rung 2" in e and "'So'" in e for e in errors(s))
    s = script()
    s["rungs"] = []
    assert any("at least one rung" in e for e in errors(s))


def test_name_sentences_must_name_the_thing():
    s = script()
    s["rungs"][0]["name"] = "Waxed paper does not soak through."
    assert any("name sentence" in e for e in errors(s))


def test_figures_must_cite_a_claim_with_an_https_source():
    s = script()
    s["rungs"][1]["more"] = ["It carries 12 coins before it sinks."]
    assert any("figure without citing" in e for e in errors(s))
    s = script()
    s["claims"]["c1"]["source"] = "http://example.org"
    assert any("https" in e for e in errors(s))
    s = script()
    s["rungs"][1]["more"][0]["claims"] = ["nope"]
    assert any("unknown claim" in e for e in errors(s))
    s = script()
    s["hook"] = "In 1848 you could fold a boat."
    assert any("hook" in e and "figure" in e for e in errors(s))


def test_sensitive_topics_need_a_responsibility_line():
    s = script()
    s["sensitive"] = True
    assert any("responsibility" in e for e in errors(s))
    s["responsibility"] = "That is simply how it is."
    assert any("professional or emergency" in e for e in errors(s))
    s["responsibility"] = "If it spreads or does not stop, see a doctor."
    assert errors(s) == []
    assert [x["role"] for x in compile_script(s)][-2:] == ["responsibility", "cta"]


def test_sentence_shape_cta_and_warnings():
    s = script()
    s["hook"] = "If you fold paper you get a boat. Then you float it."
    assert any("one sentence per item" in e for e in errors(s))
    s = script()
    del s["cta"]
    assert any("call to action" in e for e in errors(s))
    s = script()
    del s["callback"]
    s["rungs"][0]["fix"] = "So you rub the paper with wax " + "and more " * 12 + "until it shines."
    result = check_script(s)
    assert result["errors"] == []
    assert any("callback" in w for w in result["warnings"]) and any("hard to follow" in w for w in result["warnings"])


@pytest.mark.parametrize("sentence", [
    "Many people believe summer comes when Earth is closest to the Sun.",
    "Because the two poles are at opposite ends of Earth, the seasons are opposite too.",
    "So you add a pebble at the bottom, which keeps it upright.",
    "Short one.",
])
def test_split_phrases_keeps_every_word_in_order_within_five_words(sentence):
    phrases = split_phrases(sentence)
    assert " ".join(phrases) == sentence and all(1 <= len(p.split()) <= 5 for p in phrases)


def test_split_phrases_prefers_natural_pauses():
    phrases = split_phrases("So you add a pebble at the bottom, which keeps it upright.")
    assert any(p.endswith("bottom,") for p in phrases)
    assert not any(p.split()[-1].lower().strip(",") in {"the", "a", "of", "to"} for p in phrases[:-1])


def test_skeleton_beats_fit_the_beats_schema_once_visuals_are_assigned():
    skeleton = skeleton_spec(script())
    assert skeleton["narration"] == narration_text(script())
    assert skeleton["sources"] == [{"url": "https://example.org/layout-fixture"}]
    assert skeleton["beats"][0]["role"] == "hook" and skeleton["beats"][-1]["role"] == "cta"
    assert {b["tag"] for b in skeleton["beats"] if "tag" in b} == {"WATERPROOF LAYER", "BALLAST"}
    assert any("claims" in b for b in skeleton["beats"])
    assert check_beats(skeleton)  # not valid yet: no objects or camera, on purpose
    spec = copy.deepcopy(skeleton)
    for i, beat in enumerate(spec["beats"]):
        beat["object"] = {"id": "boat", "action": "add" if i == 0 else "change"}  # 'hold' only exists once #119 lands
        beat["camera"] = "hold"
    assert check_beats(spec) == []  # phrases are contiguous, roles line up, every problem is answered


def test_invalid_script_cannot_become_a_skeleton():
    s = script()
    s["rungs"] = []
    with pytest.raises(ValueError, match="at least one rung"):
        skeleton_spec(s)
