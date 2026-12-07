import pytest

from factflow.physics import (apply_physics, cabinet_temperature, refrigeration_cycle, saturation_pressure_kpa,
                              temperature_colour)
from factflow.workshop_models import MODELS, model_visuals


@pytest.mark.parametrize("celsius,kpa", [(-26.4, 101.3), (0.0, 292.8), (20.0, 571.7), (40.0, 1016.6)])
def test_saturation_pressure_matches_published_r134a_table(celsius, kpa):
    assert saturation_pressure_kpa(celsius) == pytest.approx(kpa, rel=0.02)


def test_cycle_obeys_energy_balance_and_cop():
    r = refrigeration_cycle()
    assert r["heat_given_out"] == pytest.approx(r["heat_taken_in"] + r["work"])  # first law: what leaves = what came in + work
    assert r["cop"] == pytest.approx(r["heat_taken_in"] / r["work"])
    assert r["cop"] < (273.15 - 10) / 50  # never better than the Carnot limit between the same two temperatures


def test_cycle_temperatures_run_hot_to_cold_in_the_right_places():
    r = refrigeration_cycle()
    assert r["points"]["2_compressor_exit"]["c"] > 40 > r["points"]["4_valve_exit"]["c"]
    assert 0.2 < r["points"]["4_valve_exit"]["vapour_fraction"] < 0.5  # a third or so flashes to vapour at the valve
    assert r["pressure_kpa"]["high"] > 4 * r["pressure_kpa"]["low"]


def test_cycle_rejects_a_cold_condenser():
    with pytest.raises(ValueError):
        refrigeration_cycle(evaporator_c=10, condenser_c=5)


def test_colour_scale_is_blue_when_cold_red_when_hot():
    cold, hot = temperature_colour(-20), temperature_colour(60)
    assert int(cold[5:], 16) > int(cold[1:3], 16) and int(hot[1:3], 16) > int(hot[5:], 16)


def test_cabinet_cools_towards_target_and_never_below():
    assert cabinet_temperature(0) == 25 and cabinet_temperature(600) == pytest.approx(4, abs=0.1)
    assert cabinet_temperature(30) > cabinet_temperature(60) > 4


def test_physics_sets_part_flow_from_temperatures():
    objs = model_visuals("refrigerator")["objects"]
    apply_physics(MODELS["refrigerator"]["physics"], objs)
    assert objs["hot_pipe"]["flow"]["from"] != objs["cold_pipe"]["flow"]["from"]
    assert objs["hot_pipe"]["flow_speed"] > objs["cold_pipe"]["flow_speed"]  # gas moves faster than the cold mix
    apply_physics("no such physics", objs)  # unknown name: nothing changes


def test_whole_view_frames_every_part_and_ghosts_unshown_ones():
    import json
    from factflow.workshop import scene_state
    from factflow.visual_plan import plan_visuals
    d = "production/previews/refrigerator-heat-mover-how-a-fridge-pumps-heat-out/"
    spec, problems = plan_visuals(json.load(open(d + "script.json")))
    assert problems == [] and spec["framing"] == {"whole": True}
    first = scene_state(spec, 0.5, 160.0)  # the hook: the finished machine is already running, nothing empty or faint
    assert {o["id"] for o in first["objects"]} == set(spec["objects"]) and min(o["opacity"] for o in first["objects"]) == 1.0
    assert {e["id"] for e in first["effects"]} == set(spec["effects"]) and min(e["intensity"] for e in first["effects"]) > 0.99
    early = scene_state(spec, 12.0, 160.0)  # then it rewinds and is explained part by part
    opacity = {o["id"]: o["opacity"] for o in early["objects"]}
    assert set(opacity) == set(spec["objects"])  # still the whole machine on screen
    assert opacity["liquid_pipe"] == 1.0  # never narrated: part of the machine, solid
    assert min(opacity.values()) < 0.2  # parts still waiting for their sentence are faint outlines
    cams = [scene_state(spec, t / 10, 160.0)["camera"]["pos"] for t in range(200, 300, 5)]  # 10 s, every half second
    assert all(a != b for a, b in zip(cams, cams[1:]))  # the camera is never still
    assert all(max(abs(x - y) for x, y in zip(cams[i], cams[i + 4])) > 0.05 for i in range(len(cams) - 4))  # and moves visibly every 2 s
    late = scene_state(spec, 150.0, 160.0)
    assert min(o["opacity"] for o in late["objects"]) == 1.0
    assert len(late["effects"]) >= 5  # every pipe and coil running
