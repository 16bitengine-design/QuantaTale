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
