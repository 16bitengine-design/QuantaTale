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


def _fridge_spec():
    import json
    from factflow.visual_plan import plan_visuals
    d = "production/previews/refrigerator-heat-mover-how-a-fridge-pumps-heat-out/"
    spec, problems = plan_visuals(json.load(open(d + "script.json")))
    assert problems == []
    return spec


def test_video_opens_on_the_finished_machine_then_builds_it_up_part_by_part():
    from factflow.workshop import scene_state
    spec = _fridge_spec()
    hook = scene_state(spec, 0.5, 160.0)  # action first: everything present, solid and flowing
    assert {o["id"] for o in hook["objects"]} == set(spec["objects"]) and all(o["opacity"] == spec["objects"][o["id"]].get("opacity", 1.0) for o in hook["objects"])
    assert {e["id"] for e in hook["effects"] if e["kind"] == "flow"} == {k for k, v in spec["effects"].items() if v["kind"] == "flow"}
    early = scene_state(spec, 12.0, 160.0)  # then built up: some narrated parts are not there yet, and nothing is faint or ghosted
    ids = {o["id"] for o in early["objects"]}
    assert ids < set(spec["objects"]) and "liquid_pipe" in ids  # never-narrated parts of the machine stay
    assert min(o["opacity"] for o in early["objects"]) >= 0.8  # nothing ghosted (glass shelves are a little see-through on purpose)
    assert {e["id"] for e in early["effects"] if e["kind"] == "flow"} < {k for k, v in spec["effects"].items() if v["kind"] == "flow"}
    late = scene_state(spec, 155.0, 160.0)  # by the end the whole loop is built and running
    assert {o["id"] for o in late["objects"]} == set(spec["objects"])
    assert {e["id"] for e in late["effects"] if e["kind"] == "flow"} == {k for k, v in spec["effects"].items() if v["kind"] == "flow"}


def test_machine_is_framed_below_the_caption_area():
    from factflow.workshop import CAPTION_RESERVE, scene_state
    spec = _fridge_spec()
    cam = scene_state(spec, 0.0, 160.0)["camera"]
    assert cam["look"][1] > 8.5 and CAPTION_RESERVE >= 0.2  # aim raised above the machine's middle: the machine sits low


def test_no_picture_is_held_for_more_than_two_seconds():
    from factflow.workshop import check_motion
    assert check_motion(_fridge_spec(), 160.0) == []


def test_motion_gate_catches_a_frozen_picture():
    from factflow.workshop import check_motion
    spec = _fridge_spec()
    spec["framing"] = {"frame_all": 0.3, "distance_scale": 1.0}  # the old close-up camera holds still between beats
    spec["beats"] = spec["beats"][:1]  # one long beat: nothing changes after the first seconds
    assert check_motion(spec, 160.0)


def test_food_warms_up_then_cools_in_the_time_lapse():
    from factflow.workshop import scene_state
    spec = _fridge_spec()
    food = lambda t: next(o["color"] for o in scene_state(spec, t, 160.0)["objects"] if o["id"] == "food")
    assert food(0.0) != food(125.0) != food(159.0)  # warm, then cooling from the moment the food is explained, to cold


def _spec_for_model(name):
    from factflow.ladder_writer import assemble
    from factflow.visual_plan import plan_visuals
    from ladder_fixture import SOURCES, full_draft
    draft = full_draft()
    draft["visuals"] = {"model": name}
    ids = list(MODELS[name]["parts"])
    for i, rung in enumerate(draft["rungs"]):
        rung["fix"]["show"]["id"] = ids[i % len(ids)]
    spec, problems = plan_visuals(assemble(draft, SOURCES))
    assert problems == [], (name, problems)
    return spec


@pytest.mark.parametrize("name", sorted(MODELS))
def test_every_model_gets_the_whole_view_and_never_holds_a_picture(name):
    from factflow.workshop import check_motion, check_workshop_spec, scene_state
    spec = _spec_for_model(name)
    assert check_workshop_spec(spec) == [] and spec["framing"] == {"whole": True}
    assert check_motion(spec, 150.0) == []
    first = scene_state(spec, 0.2, 150.0)  # action from the first frame: every part present, every pipe flowing
    assert {o["id"] for o in first["objects"]} == set(spec["objects"])
    assert {e["id"] for e in first["effects"] if e["kind"] == "flow"} == {k for k, v in spec.get("effects", {}).items() if v["kind"] == "flow"}


def test_build_pace_gate_flags_a_long_stretch_with_nothing_new():
    from factflow.workshop import check_build_pace
    spec = _fridge_spec()
    assert any("nothing is added" in p for p in check_build_pace(spec, 160.0, max_gap=5.0))
    assert check_build_pace(spec, 160.0, max_gap=100.0) == []


def test_narration_cues_start_the_matching_action_at_the_right_sentence():
    from factflow.workshop import beat_timeline, check_workshop_spec, scene_state
    from factflow.workshop_effects import _beat_events
    spec = _fridge_spec()
    assert check_workshop_spec(spec) == [] and spec["world"] == "kitchen"
    timeline = beat_timeline(spec["beats"], 160.0)
    starts = {}
    for (start, _), beat in zip(timeline, spec["beats"]):
        for ev in _beat_events(beat):
            if ev["action"] == "start":
                starts.setdefault(ev["id"], (start, beat["sentence"]))
    for cue in ("cue_squeeze", "cue_valve", "cue_boil", "cue_absorb", "cue_push_out"):
        assert cue in starts, cue
    t, _ = starts["cue_squeeze"]  # "a compressor squeezes the gas": the squeeze is on screen then, and gone a few sentences later
    assert "cue_squeeze" in {e["id"] for e in scene_state(spec, t + 1.0, 160.0)["effects"]}
    assert "cue_squeeze" not in {e["id"] for e in scene_state(spec, t + 30.0, 160.0)["effects"]}


def test_the_part_being_talked_about_is_marked_with_a_glow():
    from factflow.workshop import scene_state
    glow = [e for e in scene_state(_fridge_spec(), 30.0, 160.0)["effects"] if e["id"] == "focus"]
    assert glow and glow[0]["kind"] == "glow" and glow[0]["radius"] <= 3.0


# ---- coverage: the camera cuts between set-ups, and food and people are recognisable props, not boxes ---------------------------

def test_camera_cuts_between_wide_and_close_shots_every_few_seconds():
    import math
    from factflow.workshop import SHOT_SECONDS, beat_timeline, scene_state
    spec = _fridge_spec()
    duration = 160.0
    times = beat_timeline(spec["beats"], duration)
    dists, poses = [], set()
    for t in [x * 0.5 for x in range(int(duration * 2))]:
        cam = scene_state(spec, t, duration)["camera"]
        dists.append(math.dist(cam["pos"], cam["look"]))
        poses.add((round(cam["pos"][0], 1), round(cam["pos"][2], 1)))
    assert max(dists) > 1.6 * min(dists)  # wide shots and close-ups both occur
    assert len(poses) > 40  # many different set-ups, not one drifting view
    # No shot lasts much longer than SHOT_SECONDS: inside every beat the shot number changes at least that often.
    from factflow.workshop import _segment
    for s, e in times:
        shots = {_segment(times, s + (e - s) * i / 20)[0] for i in range(20)}
        assert len(shots) >= max(1, int((e - s) / (SHOT_SECONDS * 1.6)))


def test_fridge_is_in_a_kitchen_with_recognisable_food():
    spec = _fridge_spec()
    assert spec["world"] == "kitchen"
    props = {o["kind"] for o in spec["objects"].values() if o["shape"] == "prop"}
    assert {"apple", "milk", "jar", "cheese", "eggs", "bottle"} <= props


def test_a_prop_needs_a_known_kind():
    from factflow.workshop import PROP_KINDS, check_workshop_spec
    spec = _fridge_spec()
    spec["objects"]["food"]["kind"] = "spaceship"
    assert any("prop needs 'kind'" in p for p in check_workshop_spec(spec))
    assert {"person", "tree", "toycar", "mug"} <= set(PROP_KINDS)


def test_kitchen_world_and_props_render_in_real_chromium():
    import os
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    from factflow.webgl_render import WebGLBackdrop, WebGLUnavailable
    from factflow.workshop import PROP_KINDS, scene_state
    spec = _fridge_spec()
    spec["objects"]["demo_person"] = {"shape": "prop", "kind": "person", "pos": [9, 8, 0], "size": [1, 17, 1], "color": "#f08a24"}
    for i, kind in enumerate(k for k in PROP_KINDS if k != "person"):
        spec["objects"][f"demo_{kind}"] = {"shape": "prop", "kind": kind, "pos": [-12 + i, 2, 0], "size": [1.5, 1.5, 1.5], "color": "#3d7bd9"}
    try:
        backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        frame = backdrop.state_frame(scene_state(spec, 155.0, 160.0))
    finally:
        backdrop.__exit__(None, None, None)
    colours = {frame.getpixel((x, y)) for x in range(0, 180, 6) for y in range(0, 320, 6)}
    assert len(colours) > 120  # a lit, textured kitchen with objects, not a flat colour or a blank page
