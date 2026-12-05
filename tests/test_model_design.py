import copy

import pytest

from factflow.model_design import check_design, design_model, slug_name
from factflow.llm_providers import ProviderChain
from factflow.visual_plan import plan_visuals
from factflow.workshop_models import MODELS, model_catalog_text

GOOD = {"label": "A refrigerator loop", "world": "stage", "parts": {
    "compressor": {"shape": "cylinder", "pos": [-4, 2, 0], "size": [2, 2.5, 2], "color": "#4f6fa0", "note": "the pump that squeezes the refrigerant gas"},
    "condenser": {"shape": "coil", "pos": [-4, 7, 0], "size": [3, 3, 2], "color": "#e07a3f", "note": "the coil that releases heat outside"},
    "valve": {"shape": "cone", "pos": [0, 10, 0], "size": [1, 1.4, 1], "color": "#e0a020", "note": "the narrow valve that drops the pressure"},
    "evaporator": {"shape": "coil", "pos": [4, 7, 0], "size": [3, 3, 2], "color": "#5fb7d4", "note": "the coil that takes heat from the food"},
    "cabinet": {"shape": "box", "pos": [5, 4, -2], "size": [4, 6, 0.4], "color": "#d8dde3", "note": "the insulated box that keeps the cold in"},
    "pipe": {"shape": "tube", "path": [[-4, 3, 0], [-4, 6, 0]], "radius": 0.25, "color": "#9aa3ad", "pos": [0, 0, 0], "size": [1, 1, 1],
             "note": "the pipe that carries the refrigerant"}}}


def test_good_design_passes():
    assert check_design(GOOD) == []


@pytest.mark.parametrize("edit,fragment", [
    (lambda d: d["parts"].pop("pipe"), "parts"),
    (lambda d: d["parts"]["valve"].update(shape="pyramid"), "shape"),
    (lambda d: d["parts"]["valve"].update(pos=[40, 1, 0]), "outside the frame"),
    (lambda d: d["parts"]["valve"].update(note="valve"), "note"),
    (lambda d: d["parts"]["pipe"].update(path=[[0, 0, 0]]), "tube needs"),
    (lambda d: d.update(world="space"), "world"),
    (lambda d: d["parts"]["cabinet"].update(pos=[-4, 2, 0], shape="cylinder"), "already is"),
])
def test_bad_designs_are_refused(edit, fragment):
    d = copy.deepcopy(GOOD)
    edit(d)
    assert any(fragment in p for p in check_design(d))


def test_same_colour_everywhere_is_refused():
    d = copy.deepcopy(GOOD)
    for p in d["parts"].values():
        p["color"] = "#aaaaaa"
    assert any("colours" in p for p in check_design(d))


class Chain(ProviderChain):
    def __init__(self, drafts):
        super().__init__([])
        self.drafts, self.users = drafts, []

    def complete_json(self, system, user, **kw):
        self.users.append(user)
        return self.drafts.pop(0)


def test_design_registers_a_usable_model_and_repairs_once():
    bad = copy.deepcopy(GOOD)
    bad["parts"]["valve"]["shape"] = "pyramid"
    chain = Chain([bad, copy.deepcopy(GOOD)])
    r = design_model(chain, "How does a refrigerator work?", [{"paragraphs": ["x y z"]}])
    assert r["problems"] == [] and r["name"] == slug_name("How does a refrigerator work?") == "designed-refrigerator"
    assert "shape" in chain.users[1]
    assert "compressor" in model_catalog_text(r["name"])
    MODELS.pop(r["name"])


def test_design_gives_up_after_attempts():
    bad = {"parts": {}}
    r = design_model(Chain([bad, bad, bad]), "How does a fridge work?", [{"paragraphs": ["x"]}])
    assert r["name"] is None and r["problems"]


def test_thin_panels_are_allowed():
    d = copy.deepcopy(GOOD)
    d["parts"]["cabinet"]["size"] = [4, 6, 0.15]
    assert check_design(d) == []
    d["parts"]["cabinet"]["size"] = [4, 6, 0.05]
    assert any("size" in p for p in check_design(d))


def test_oversized_parts_are_clamped_not_rejected():
    from factflow.model_design import normalize_design
    d = copy.deepcopy(GOOD)
    d["parts"]["cabinet"]["size"] = [4, 14, 0.4]
    assert check_design(normalize_design(d)) == [] and d["parts"]["cabinet"]["size"][1] == 9.0
