import copy
import json

import pytest
from ladder_fixture import ENDING, MIDDLE, OPENING, SOURCES, FakeChain, full_draft, parts

from factflow.ladder_structure import check_length, check_structure, check_video_seconds, estimate_seconds
from factflow.ladder_writer import LADDER_SYSTEM, _system, assemble, check_ladder, check_part, merge_parts, write_ladder
from factflow.llm_providers import AllProvidersFailed


def test_a_full_three_part_script_is_accepted_planned_and_inside_the_window():
    chain = FakeChain()
    result = write_ladder(chain, "Why does a heavy boat float?", SOURCES)
    assert result["accepted"], result["problems"]
    assert result["attempts"] == 3  # one draft per part, no repairs
    spec = result["spec"]
    assert spec["world"] == "stage" and spec["authored_by"] == "automated_ladder_writer"
    assert 116 <= spec["estimated_seconds"] <= 174
    assert all(c["source"].startswith("https://") and c["quote"] for c in result["script"]["claims"].values())
    systems = [s for s, _ in chain.calls if s.startswith("You write one part")]
    assert [("PART 1 OF 3" in s, "PART 2 OF 3" in s, "PART 3 OF 3" in s) for s in systems] == [(True, False, False), (False, True, False), (False, False, True)]


def test_later_parts_see_the_story_so_far_and_the_quotes_already_used():
    chain = FakeChain()
    write_ladder(chain, "q", SOURCES)
    middle_user = next(u for s, u in chain.calls if "PART 2 OF 3" in s)
    assert "If you press a bowl onto the water" in middle_user and "Quotes already used" in middle_user
    assert "Parts still available" in middle_user and "keel" in middle_user
    assert "PART 3 OF 3" in next(s for s, _ in chain.calls if "PART 3 OF 3" in s)


def test_automatic_number_chips_come_from_sourced_figures_only():
    result = write_ladder(FakeChain(), "q", SOURCES)
    chips = [b["overlay"] for b in result["spec"]["beats"] if b.get("overlay", {}).get("kind") == "figure"]
    assert {c["number"] for c in chips} == {"200", "20,000"}
    assert all(c["source"] == "https://university.example.edu/ships" and c["text"].startswith(c["number"]) for c in chips)
    assert "TONS OF FUEL" in {c["unit"] for c in chips} and all(not c["unit"].endswith(" THE") for c in chips)


def test_a_script_that_is_too_short_is_refused_with_how_much_to_add():
    short = copy.deepcopy(full_draft())
    short["rungs"] = short["rungs"][:5]
    script = assemble(short, SOURCES)
    problems = check_length(script)
    assert problems and problems[0].startswith("too short") and "110-180" in problems[0] and "more rungs" in problems[0]
    problems, _ = check_ladder(script, SOURCES)
    assert any(p.startswith("too short") for p in problems) and any("only 5 rungs" in p for p in problems)


def test_a_script_that_is_too_long_is_refused():
    long = copy.deepcopy(full_draft())
    long["rungs"] = long["rungs"] * 2
    assert check_length(assemble(long, SOURCES))[0].startswith("too long")


def test_estimate_uses_the_renderers_pacing():
    from factflow.script_ladder import narration_text
    script = assemble(full_draft(), SOURCES)
    words = len(narration_text(script).split())
    assert 300 <= words <= 420 and 116 <= estimate_seconds(script) <= 174


def test_video_duration_is_checked_after_rendering():
    assert check_video_seconds(110) == [] and check_video_seconds(180) == [] and check_video_seconds(143.2) == []
    assert "every video must run 110-180 s" in check_video_seconds(74.0)[0]
    assert check_video_seconds(181)


@pytest.mark.parametrize("field,value,fragment", [
    ("hook", "A boat floats on water.", "hook must open like the reference"),
    ("callback", "That is the end of the boat.", "callback must be an open question"),
    ("cta", "Send this to a friend who loves boats.", "cta must read"),
])
def test_the_fixed_beats_of_the_reference_procedure_are_enforced(field, value, fragment):
    draft = full_draft()
    draft[field] = value
    assert any(fragment in p for p in check_structure(assemble(draft, SOURCES)))


def test_the_reference_beats_need_names_comparisons_and_enough_rungs():
    draft = full_draft()
    for rung in draft["rungs"]:
        rung.pop("name", None)
        rung["more"] = [m for m in rung.get("more", []) if not m.startswith("Like")]
    problems = check_structure(assemble(draft, SOURCES))
    assert any("That's the NAME" in p for p in problems) and any("everyday comparisons" in p for p in problems)


def test_a_failed_part_is_repaired_with_its_problems_fed_back():
    bad = copy.deepcopy(MIDDLE)
    bad["claims"][0]["quote"] = "a gust of wind will always flip every boat"
    chain = FakeChain([[OPENING], [bad, MIDDLE], [ENDING]])
    result = write_ladder(chain, "q", SOURCES)
    assert result["accepted"] and result["attempts"] == 4
    text = next(u for _, u in chain.calls if "edit it, do not start over" in u)
    assert "quote not found verbatim" in text and "Keep this part's structure" in text


def test_a_part_that_keeps_failing_rejects_the_script_naming_the_part():
    bad = copy.deepcopy(MIDDLE)
    bad["claims"][0]["quote"] = "words that appear nowhere in any fetched page at all"
    result = write_ladder(FakeChain([[OPENING], [bad], [ENDING]]), "q", SOURCES)
    assert not result["accepted"] and result["attempts"] == 4 and result["spec"] == {}
    assert result["problems"][0].startswith("middle part:") and "quote not found verbatim" in " ".join(result["problems"])


def test_part_gates_check_rung_count_openers_and_shown_part():
    visuals = OPENING["visuals"]
    two = {**MIDDLE, "rungs": MIDDLE["rungs"][:2]}
    assert any("needs 3 to 4 rungs" in p for p in check_part("middle", two, visuals, SOURCES))
    bad = copy.deepcopy(MIDDLE)
    bad["rungs"][0]["problem"] = "Why can the wind push a boat sideways?"
    bad["rungs"][1]["fix"]["say"] = "Now a rudder turns it."
    bad["rungs"][2]["fix"]["show"]["id"] = "warp_drive"
    problems = check_part("middle", bad, visuals, SOURCES)
    assert any("rung 1: the problem must be a statement starting with But" in p for p in problems)
    assert any("rung 2: the fix must be a statement starting with So" in p for p in problems)
    assert any("rung 3: fix.show.id must be one of" in p and "keel" in p for p in problems)


def test_unsupported_by_the_entailment_pass_is_rejected():
    result = write_ladder(FakeChain(entail=False), "q", SOURCES)
    assert not result["accepted"] and any("not supported" in p for p in result["problems"])


def test_a_factual_sentence_without_a_quote_is_rejected_but_framing_needs_none():
    bad = full_draft()
    bad["claims"] = [c for c in bad["claims"] if c["sentence"] != "So a propeller pushes the water backwards."]
    problems, _ = check_ladder(assemble(bad, SOURCES), SOURCES)
    assert any("no cited quote" in p and "propeller" in p for p in problems)
    assert not any("If you press" in p or "Follow us" in p for p in problems)


def test_a_name_sentence_needs_no_quote_when_its_label_is_in_a_passage_but_an_invented_one_does():
    draft = full_draft()
    draft["rungs"][2]["name"] = "That's the quantum ballast."
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any("no cited quote" in p and "quantum ballast" in p for p in problems)
    assert check_ladder(assemble(full_draft(), SOURCES), SOURCES)[0] == []


def test_no_available_model_is_reported_not_raised():
    result = write_ladder(FakeChain([[], [], []]), "q", SOURCES)
    assert not result["accepted"] and "no model available" in result["problems"][0]


class QuotaOutAtEntailment(FakeChain):
    def complete_json(self, system, user, **kwargs):
        if not system.startswith("You write one part"):
            raise AllProvidersFailed({"groq": "HTTP 429", "ovhcloud": "HTTP 429", "cloudflare": "HTTP 429"})
        return super().complete_json(system, user, **kwargs)


def test_running_out_of_quota_during_entailment_is_reported_not_raised():
    result = write_ladder(QuotaOutAtEntailment(), "q", SOURCES)
    assert not result["accepted"] and result["problems"][0].startswith("no model available")


def test_prompt_states_the_reference_method_the_window_and_every_world_and_model():
    text = _system("opening")
    assert "AUTO MODEL" in text and "kidney" in text and "WORLDS" not in text and "MODELNAMES" not in text and "MODELCATALOG" not in text
    assert "300 to 380 spoken words" in LADDER_SYSTEM and "But" in LADDER_SYSTEM and "So" in LADDER_SYSTEM
    assert "If you [do the simplest possible thing]" in text and "Follow us and send this to that friend who" in _system("ending")


def test_merge_parts_joins_rungs_claims_and_visuals():
    merged = merge_parts(parts())
    assert len(merged["rungs"]) == 9 and len(merged["claims"]) == 20 and merged["callback"].endswith("?")
    assert merged["visuals"]["world"] == "harbour" and "engine" in merged["visuals"]["objects"]


def test_model_parts_survive_when_a_later_part_adds_its_own_objects():
    from factflow.visual_plan import plan_visuals
    draft = full_draft()
    draft["visuals"] = {"model": "kidney", "objects": {"extra_cup": {"shape": "sphere", "pos": [0, 1, 0], "size": [1, 1, 1], "color": "#ffffff"}}}
    for rung, pid in zip(draft["rungs"], ["kidney", "renal_artery", "glomerulus", "bowmans_capsule", "proximal_tubule", "loop_of_henle",
                                          "ureter", "bladder", "extra_cup"]):
        rung["fix"]["show"]["id"] = pid
    spec, problems = plan_visuals(assemble(draft, SOURCES))
    assert problems == [] and spec["world"] == "organ" and "glomerulus" in spec["objects"] and "extra_cup" in spec["objects"]


def test_planned_spec_carries_a_description_with_the_title_keywords_as_first_hashtags():
    from factflow.post_metadata import check_metadata, title_keywords
    problems, spec = check_ladder(assemble(full_draft(), SOURCES), SOURCES)
    assert problems == []
    title = OPENING["title"]
    assert check_metadata(title, spec["post_description"]) == []
    tags = [t for t in spec["post_description"].split() if t.startswith("#")][:3]
    assert [t.lower() for t in tags] == ["#" + k.replace("-", "") for k in title_keywords(title)]


def test_a_health_topic_without_a_responsibility_line_is_refused():
    draft = full_draft()
    draft["title"] = "How your kidney cleans your blood"
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any("responsibility" in p for p in problems)


def test_instruction_style_sentences_about_dangerous_things_are_refused():
    draft = full_draft()
    draft["hook"] = "If you want a bomb, here is how to make a bomb at home, you've got one."
    draft["responsibility"] = "If you are ever in danger, call emergency services."
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any(p.startswith("unsafe:") for p in problems)


def test_an_everyday_comparison_needs_no_quote_but_a_claim_dressed_as_one_does():
    draft = full_draft()
    draft["rungs"][0]["more"] = ["Like a straw sinking in a milkshake."]
    assert check_ladder(assemble(draft, SOURCES), SOURCES)[0] == []
    draft["rungs"][0]["more"] = ["Like a straw, it holds 27 thousand wires."]
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any("states a figure without citing a claim" in p for p in problems)


def test_callback_must_not_repeat_the_hook():
    draft = full_draft()
    draft["callback"] = draft["hook"].replace("press a bowl onto the water, you've got a boat.", "press a bowl onto the water, you've got a boat?")
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any("callback repeats the hook" in p for p in problems)


def test_cli_writes_files_only_when_accepted(monkeypatch, tmp_path, capsys):
    import sys

    from factflow import ladder_writer
    from factflow.cli import main
    sources = tmp_path / "s.json"
    sources.write_text(json.dumps(SOURCES))
    args = ["quantatale", "script-write", "--question", "q", "--sources-file", str(sources),
            "--script-out", str(tmp_path / "script.json"), "--spec-out", str(tmp_path / "spec.json")]
    monkeypatch.setattr(ladder_writer, "write_ladder", lambda chain, q, s: {"accepted": False, "script": {}, "spec": {}, "problems": ["quote not found"], "attempts": 2})
    monkeypatch.setattr(sys, "argv", args)
    assert main() == 1 and not (tmp_path / "script.json").exists() and "REJECTED: quote not found" in capsys.readouterr().err
    monkeypatch.setattr(ladder_writer, "write_ladder", lambda chain, q, s: {"accepted": True, "script": {"title": "t"}, "spec": {"world": "harbour"}, "problems": [], "attempts": 1})
    assert main() == 0 and json.loads((tmp_path / "spec.json").read_text())["world"] == "harbour"
    one = tmp_path / "one.json"
    one.write_text(json.dumps(SOURCES[:1]))
    monkeypatch.setattr(sys, "argv", args[:5] + [str(one)] + args[6:])
    assert main() == 1 and "at least two pages" in capsys.readouterr().err


def test_a_short_ending_is_allowed_but_the_whole_script_still_needs_eight_rungs():
    short_end = {**ENDING, "rungs": ENDING["rungs"][:1], "claims": ENDING["claims"][:2] + ENDING["claims"][-1:]}
    assert check_part("ending", short_end, OPENING["visuals"], SOURCES) == []
    assert any("needs 1 to 3 rungs" in p for p in check_part("ending", {**ENDING, "rungs": []}, OPENING["visuals"], SOURCES))
    result = write_ladder(FakeChain([[OPENING], [MIDDLE], [short_end]]), "q", SOURCES)
    assert not result["accepted"] and any("only 7 rungs" in p for p in result["problems"])


def test_repair_tells_the_writer_to_delete_a_rung_no_passage_supports():
    from factflow.ladder_writer import repair_prompt
    text = repair_prompt("P", ENDING, ["sentence has no cited quote: 'But x.'"])
    assert "DELETE THE WHOLE RUNG" in text


def test_a_script_without_a_hand_built_model_gets_a_model_built_by_code_and_is_kept():
    from factflow.workshop_models import MODELS
    result = write_ladder(FakeChain(), "Why does a heavy boat float?", SOURCES)
    try:
        assert result["accepted"], result["problems"]
        built = result["built_model"]
        assert built["name"] == "auto-heavy-boat-float" and built["model"]["source"] == "procedural"
        assert set(built["model"]["parts"]) >= {"hull", "keel", "propeller", "anchor"}
        assert all(p["obj"]["shape"] in ("box", "cylinder", "sphere", "coil", "cone", "torus", "capsule", "tube") for p in built["model"]["parts"].values())
        assert result["script"]["visuals"] == {"model": "auto-heavy-boat-float"}  # the writer's own geometry never survives
        assert "hull" in result["spec"]["objects"]
    finally:
        MODELS.pop("auto-heavy-boat-float", None)


def test_declared_parts_are_words_only_and_can_grow_in_later_parts():
    from factflow.procedural_model import parts_from_visuals
    v = {"parts": [{"id": "pump", "label": "the pump"}], "objects": {"pump": {"shape": "box"}, "wire": {"shape": "sphere", "pos": [9, 9, 9]}}}
    assert parts_from_visuals(v) == [{"id": "pump", "label": "the pump"}, {"id": "wire", "label": ""}]


def test_passages_share_a_fixed_budget_so_requests_stay_small():
    big = [{"publisher": f"P{i}", "title": "t", "url": f"https://x{i}.example.org/a", "paragraphs": ["word " * 400] * 10} for i in range(5)]
    chain = FakeChain()
    write_ladder(chain, "q", big)
    users = [u for s, u in chain.calls if s.startswith("You write one part")]
    assert users and all(len(u) < 8000 + 6000 for u in users)


def test_a_full_part_survives_inside_the_repair_request():
    import json
    from factflow.ladder_writer import repair_prompt
    from ladder_fixture import parts as parts_fixture
    draft = parts_fixture()[0]
    text = repair_prompt("PROMPT", draft, ["rung 1: x"])
    assert json.dumps(draft, ensure_ascii=False, separators=(",", ":")) in text
