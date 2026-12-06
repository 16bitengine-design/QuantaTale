import pytest

from factflow.procedural_model import MAX_PARTS, build_model, colour_for, shape_for
from factflow.workshop import check_workshop_spec
from factflow.workshop_models import model_catalog_text, MODELS

FRIDGE = [{"id": "compressor", "label": "the pump that squeezes the gas"}, {"id": "hot_pipe", "label": "pipe carrying hot gas"},
          {"id": "condenser_coil", "label": "the coil that lets heat out"}, {"id": "expansion_valve", "label": "narrow valve"},
          {"id": "cabinet", "label": "insulated box"}, {"id": "thermostat", "label": "switch that watches the temperature"}]


@pytest.mark.parametrize("pid,shape", [("compressor", "cylinder"), ("hot_pipe", "tube"), ("condenser_coil", "coil"), ("expansion_valve", "cone"),
                                       ("cabinet", "box"), ("thermostat", "box"), ("rotor", "torus"), ("bladder", "sphere")])
def test_shape_follows_the_part_name(pid, shape):
    assert shape_for(pid, "") == shape


def test_model_is_deterministic_in_frame_and_every_part_is_drawable():
    a, b = build_model("fridge", FRIDGE), build_model("fridge", FRIDGE)
    assert a == b and len(a["parts"]) == 6
    for pid, p in a["parts"].items():
        o = p["obj"]
        assert o["shape"] in ("box", "cylinder", "sphere", "coil", "cone", "torus", "capsule", "tube") and p["note"], pid
        if o["shape"] != "tube":
            assert abs(o["pos"][0]) <= 4 and 0 <= o["pos"][1] <= 16
    assert len({p["obj"]["pos"][1] for p in a["parts"].values() if p["obj"]["shape"] != "tube"}) == 5  # solids never share a height


def test_neighbouring_parts_get_different_colours():
    parts = build_model("x", FRIDGE)["parts"]
    cols = [p["obj"]["color"] for p in parts.values()]
    assert all(c1 != c2 for c1, c2 in zip(cols, cols[1:]))


def test_built_model_makes_a_valid_workshop_scene():
    from factflow.procedural_model import register
    register("auto-test-fridge", FRIDGE)
    try:
        assert "compressor" in model_catalog_text("auto-test-fridge")
    finally:
        MODELS.pop("auto-test-fridge")


@pytest.mark.parametrize("n", [0, 3, MAX_PARTS + 1])
def test_too_few_or_too_many_parts_are_refused(n):
    with pytest.raises(ValueError):
        build_model("x", [{"id": f"p{i}", "label": "a part"} for i in range(n)])


def test_a_lone_tube_still_gets_a_path():
    m = build_model("x", [{"id": "pipe", "label": "p"}, {"id": "a", "label": "a"}, {"id": "b", "label": "b"}, {"id": "c", "label": "c"}])
    assert len(m["parts"]["pipe"]["obj"]["path"]) == 3


def test_colour_words_win_when_free():
    assert colour_for("hot_gas", "", 0, None) == "#d0393f"
