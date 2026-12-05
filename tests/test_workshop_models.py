import json
from pathlib import Path

import pytest

from factflow.ladder_writer import _callback_problems, _system
from factflow.visual_plan import plan_visuals
from factflow.workshop import check_workshop_spec
from factflow.workshop_models import MODELS, model_catalog_text, model_names, model_visuals
from factflow.workshop_worlds import world_names

FIXTURE = Path(__file__).parent / "fixtures" / "kidney_model_demo.json"


@pytest.mark.parametrize("name", model_names())
def test_every_model_is_a_valid_scene(name):
    v = model_visuals(name)
    assert v["world"] in world_names() and len(v["objects"]) >= 4
    for pid, obj in v["objects"].items():
        if obj["shape"] == "tube":
            assert len(obj["path"]) >= 2 and obj["radius"] > 0, pid
        assert len(obj["size"]) == 3 and len(obj["pos"]) == 3, pid
    assert all(p["note"] for p in MODELS[name]["parts"].values())


def test_fixture_spec_checks_clean():
    assert check_workshop_spec(json.loads(FIXTURE.read_text())) == []


def test_catalog_is_in_the_writer_prompt():
    system = _system()
    assert "kidney" in system and "glomerulus" in system and "MODELCATALOG" not in system and "MODELNAMES" not in system
    assert "TOPIC MODELS:" in system and model_catalog_text().splitlines()[0] in system


def _script(model="kidney", show="glomerulus"):
    return {"title": "How a kidney filters your blood", "hook": "Your blood passes a tiny filter.", "callback": "That tiny filter never rests.",
            "cta": "Follow us and send this to a friend.", "visuals": {"model": model},
            "rungs": [{"problem": "But blood carries waste.", "fix": {"say": "So a filter catches it.", "show": {"id": show, "action": "add"}}}],
            "payoff": ["The blood leaves cleaner."]}


def test_model_script_plans_with_its_parts():
    spec, problems = plan_visuals(_script())
    assert problems == [] and spec["world"] == "organ" and "glomerulus" in spec["objects"]
    assert any(b["object"]["id"] == "glomerulus" for b in spec["beats"])


def test_unknown_model_and_unknown_part_are_refused():
    assert "visuals.model must be one of" in plan_visuals(_script(model="submarine"))[1][0]
    assert plan_visuals(_script(show="warp_drive"))[1]


def test_callback_must_not_repeat_hook():
    assert _callback_problems({"hook": "Your blood passes a tiny filter.", "callback": "Your blood passes a tiny filter."})
    assert _callback_problems({"hook": "Your blood passes a tiny filter.", "callback": "So now your blood passes a tiny filter!"})
    assert _callback_problems({"hook": "Your blood passes a tiny filter.", "callback": "That filter never rests."}) == []


def test_new_models_cover_the_seed_subjects_they_name():
    from factflow.workshop_models import MODEL_SUBJECTS, model_for_subject
    assert model_for_subject("canal locks") == "canal locks" and model_for_subject("human eye") == "eye"
    assert model_for_subject("opioids and opium") is None and model_for_subject(None) is None
    assert set(MODEL_SUBJECTS) <= set(model_names())


def test_the_ship_in_the_lock_rises_by_named_pose():
    from ladder_fixture import SOURCES
    from factflow.ladder_writer import assemble
    from factflow.visual_plan import plan_visuals
    draft = {"title": "How canal locks lift a ship", "hook": "If you pour water into a box, you've got a lift.",
             "visuals": {"model": "canal locks"},
             "rungs": [{"problem": "But a ship cannot climb a hill.", "fix": {"say": "So the ship sails into a lock chamber.", "show": {"id": "ship", "action": "add"}}},
                       {"problem": "But the ship is still low.", "fix": {"say": "So the chamber fills with water.", "show": {"id": "ship", "action": "change", "to": "raised"}}}],
             "payoff": ["The water lifts the ship."], "callback": "So what else could water lift?", "cta": "Follow us and send this to that friend who loves ships.",
             "claims": []}
    script = assemble(draft, SOURCES)
    spec, problems = plan_visuals(script)
    raised = [b for b in spec["beats"] if b["object"].get("to")]
    assert problems == [] and raised and raised[0]["object"]["to"] == {"pos": [0.0, 6.0, 0.0]}
    draft["rungs"][1]["fix"]["show"]["to"] = "flying"
    assert any("has no pose 'flying'" in p for p in plan_visuals(assemble(draft, SOURCES))[1])


def test_the_writer_names_the_topic_model_real_projects_and_poses():
    from factflow.ladder_writer import _system
    text = _system("middle", "canal locks")
    assert 'THIS TOPIC\'S MODEL IS "canal locks"' in text and "REAL PROJECTS" in text and "Panama Canal" in text
    assert "poses: in_chamber, raised, upper_canal" in text and "kidney" not in text


def test_a_topic_without_a_model_is_not_proposed_or_written():
    from factflow.topic_authoring import modelled_seeds, subject_of
    seeds = [{"url": "u1", "group": "a", "topic": "heart"}, {"url": "u2", "group": "b", "topic": "opioids and opium"}]
    assert [s["topic"] for s in modelled_seeds(seeds)] == ["heart"] and subject_of(["u1"], seeds) == "heart"


def test_forced_model_must_appear_in_the_script():
    from ladder_fixture import SOURCES, FakeChain, full_draft
    from factflow.ladder_writer import assemble, check_ladder
    problems, _ = check_ladder(assemble(full_draft(), SOURCES), SOURCES, None, "kidney")
    assert any("visuals.model must be 'kidney'" in p for p in problems)
