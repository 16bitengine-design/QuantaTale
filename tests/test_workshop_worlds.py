"""The world menu: registry, validation, camera limits, and that worlds really look different."""
import copy
import json
import os
import re
from pathlib import Path

import pytest

from factflow import workshop_worlds as ww
from factflow.webgl_render import WebGLBackdrop, WebGLUnavailable
from factflow.workshop import check_workshop_spec, scene_state

FIXTURES = Path(__file__).parent / "fixtures"
SCENE_HTML = Path(__file__).parents[1] / "src" / "factflow" / "web" / "workshop_scene.html"


def valley():
    return json.loads((FIXTURES / "valley_demo.json").read_text())


def test_python_registry_and_three_js_page_list_the_same_worlds():
    page = SCENE_HTML.read_text()
    assert set(re.findall(r"WORLDS\.(\w+)=\(\)=>", page)) == set(ww.world_names())


@pytest.mark.parametrize("name", ["valley_demo", "harbour_demo", "street_demo", "rooftop_demo", "macro_demo"])
def test_world_fixtures_are_valid_specs(name):
    assert check_workshop_spec(json.loads((FIXTURES / f"{name}.json").read_text())) == []


def test_unknown_world_is_refused():
    s = valley()
    s["world"] = "moon base"
    assert any("world must be one of" in p for p in check_workshop_spec(s))


def test_default_world_is_the_workshop_and_matches_an_explicit_choice():
    s = valley()
    s.pop("world")
    explicit = copy.deepcopy(s)
    explicit["world"] = "workshop"
    assert ww.world_of(s) == "workshop"
    for t in (0.5, 5.0, 9.0):
        a, b = scene_state(s, t, 14.0), scene_state(explicit, t, 14.0)
        assert a == b and a["world"] == "workshop"


def test_each_world_opens_with_its_own_shot_and_state_is_deterministic():
    s = valley()
    first = scene_state(s, 0.0, 14.0)
    assert first["world"] == "valley"
    assert scene_state(s, 0.0, 14.0) == first
    assert scene_state(s, 0.0, 14.0) != scene_state({**s, "world": "workshop"}, 0.0, 14.0)


@pytest.mark.parametrize("world", ww.world_names())
def test_camera_stays_inside_each_worlds_limits(world):
    s = valley()
    s["world"] = world
    lim = ww.WORLDS[world]["limits"]
    az_lim = lim["az"]
    for step in range(15):
        cam = scene_state(s, step, 14.0)["camera"]
        rise = cam["pos"][1] - cam["look"][1]
        assert lim["height"][0] - 1e-6 <= rise <= lim["height"][1] + 1e-6
    assert ww.clamp_shot(world, (999, 999, 999)) == (az_lim[1], lim["dist"][1], lim["height"][1])
    assert ww.clamp_shot(world, (-999, -999, -999)) == (az_lim[0], lim["dist"][0], lim["height"][0])


def test_valley_and_workshop_render_differently_in_real_chromium():
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    s = valley()
    other = {**s, "world": "workshop"}
    try:
        backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        a = backdrop.state_frame(scene_state(s, 6.0, 14.0))
    finally:
        backdrop.__exit__(None, None, None)
    backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    try:
        b = backdrop.state_frame(scene_state(other, 6.0, 14.0))
    finally:
        backdrop.__exit__(None, None, None)
    assert a.tobytes() != b.tobytes()
    sky = a.getpixel((90, 8))
    assert sky[2] > sky[0]  # the valley opens on a pale blue sky, not a workshop wall


def test_harbour_shows_a_waterline_that_follows_the_hull_in_real_chromium():
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    spec = json.loads((FIXTURES / "harbour_demo.json").read_text())
    try:
        backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        empty = backdrop.state_frame(scene_state(spec, 6.0, 14.0))
        loaded = backdrop.state_frame(scene_state(spec, 13.5, 14.0))
    finally:
        backdrop.__exit__(None, None, None)
    assert empty.tobytes() != loaded.tobytes()  # the ship sits lower once loaded


def test_street_shows_its_cars_and_cone_in_real_chromium():
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    spec = json.loads((FIXTURES / "street_demo.json").read_text())
    try:
        backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        before = backdrop.state_frame(scene_state(spec, 1.0, 12.0))
        after = backdrop.state_frame(scene_state(spec, 11.0, 12.0))
    finally:
        backdrop.__exit__(None, None, None)
    assert before.tobytes() != after.tobytes()  # the cone appears and the car moves
    r, g, b = before.getpixel((110, 155))  # the road band beside the car
    assert max(r, g, b) < 90 and abs(r - b) < 20  # neutral dark asphalt, not sky, grass or a workshop floor


def test_roof_and_drain_words_pick_the_rooftop():
    assert ww.suggest_world("rain collects on a flat roof until a drain carries it away") == "rooftop"


def test_rooftop_shows_its_puddle_shrinking_and_a_skyline_in_real_chromium():
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    spec = json.loads((FIXTURES / "rooftop_demo.json").read_text())
    try:
        backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        before = backdrop.state_frame(scene_state(spec, 1.0, 12.0))
        after = backdrop.state_frame(scene_state(spec, 11.5, 12.0))
    finally:
        backdrop.__exit__(None, None, None)
    assert before.tobytes() != after.tobytes()  # the puddle shrinks at the payoff
    assert before.getpixel((100, 30)) != (241, 220, 196)  # a skyline tower, not bare sky, fills the top of the frame


def test_body_words_pick_the_macro_world():
    assert ww.suggest_world("a nerve in your skin sends a pain signal to the muscle") == "macro"


def test_macro_is_dark_and_shows_a_glowing_signal_in_real_chromium():
    pytest.importorskip("PIL")
    pytest.importorskip("playwright")
    spec = json.loads((FIXTURES / "macro_demo.json").read_text())
    try:
        backdrop = WebGLBackdrop(180, 320, page="workshop_scene.html").__enter__()
    except WebGLUnavailable as exc:
        if os.environ.get("QUANTATALE_REQUIRE_WEBGL"):
            raise
        pytest.skip(f"Chromium not available: {exc}")
    try:
        before = backdrop.state_frame(scene_state(spec, 1.0, 10.0))
        after = backdrop.state_frame(scene_state(spec, 9.0, 10.0))
    finally:
        backdrop.__exit__(None, None, None)
    assert before.tobytes() != after.tobytes()  # the signal moves and grows
    r, g, b = before.getpixel((90, 10))
    assert max(r, g, b) < 40 and r >= b  # the dark red-black tissue void above the slab, not a bright sky
