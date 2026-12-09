"""Topic models: named parts that make a picture explain the narration.

A model is a set of parts, each one a drawable object (shape, position, size, colour; ``tube`` parts follow a path). A script
picks one model with ``visuals.model`` and every "So ..." fix ``show``s one part, so the part that appears is the part the
sentence is about. Parts keep a one-line ``note`` the writer reads to choose the right one; the note is a label for choosing
a picture, never a claim, so it is not evidence and is never spoken.

Positions are in the model's world (``world``); the camera frames whatever is on screen.
"""
from __future__ import annotations

from typing import Any


def tube(path: list[list[float]], radius: float, color: str, note: str, **extra: Any) -> dict[str, Any]:
    """A curved pipe through ``path`` (absolute points). The object sits at the path's centre so the camera can focus on it."""
    cx, cy, cz = (sum(p[i] for p in path) / len(path) for i in range(3))
    return {"note": note, "obj": {"shape": "tube", "pos": [cx, cy, cz], "size": [1, 1, 1], "color": color, "radius": radius,
                                  "path": [[round(p[0] - cx, 3), round(p[1] - cy, 3), round(p[2] - cz, 3)] for p in path], **extra}}


def part(shape: str, pos: list[float], size: list[float], color: str, note: str, **extra: Any) -> dict[str, Any]:
    return {"note": note, "obj": {"shape": shape, "pos": pos, "size": size, "color": color, **extra}}


MODELS: dict[str, dict[str, Any]] = {
    "kidney": {
        "label": "A kidney at the top with its blood vessels, ureter and bladder; one nephron (its filter unit) magnified below it",
        "world": "organ",
        "best_for": "kidneys, filtering blood, urine, fluid balance, the nephron",
        "framing": {"frame_all": 0.25, "distance_scale": 0.62},
        "parts": {
            "kidney": part("bean", [0, 15, 0], [3.8, 5.6, 2.8], "#a8353f", "the bean-shaped organ itself"),
            "renal_artery": tube([[-7, 17.6, 0], [-4.6, 16.8, 0], [-2.2, 15.9, 0]], 0.26, "#d0393f", "the artery that brings blood to the kidney"),
            "renal_vein": tube([[-7, 12.6, 0], [-4.6, 13.2, 0], [-2.2, 14.1, 0]], 0.3, "#3f6fb5", "the vein that carries cleaned blood away"),
            "ureter": tube([[0.2, 12.1, 0], [0.9, 10.8, 0], [0, 9.6, 0]], 0.22, "#e3c35a", "the tube that carries urine down to the bladder"),
            "bladder": part("sphere", [0, 8.5, 0], [2.0, 1.8, 2.0], "#efd98a", "the bladder that stores urine"),
            "afferent_arteriole": tube([[-7.5, 3.2, 0], [-5.5, 2.8, 0], [-4.2, 2.0, 0]], 0.22, "#d0393f", "the small vessel that feeds blood into the filter"),
            "glomerulus": part("sphere", [-3, 1.2, 0], [1.7, 1.7, 1.7], "#d94f5c", "the tight knot of tiny blood vessels that filters blood"),
            "bowmans_capsule": part("sphere", [-3, 1.2, 0], [2.8, 2.8, 2.8], "#f4cfa8", "the cup around the glomerulus that catches the filtered fluid",
                                    opacity=0.35),
            "efferent_arteriole": tube([[-1.8, 0.6, 1.2], [0, 0.2, 1.8], [2.5, -1, 1.4], [4.8, -1, 1.0]], 0.2, "#d0393f",
                                       "the small vessel that carries the cleaned blood out of the filter"),
            "proximal_tubule": part("coil", [-1, -2.4, 0], [2.4, 3.2, 2.4], "#e8b84f", "the coiled tube where useful things are taken back", turns=5),
            "loop_of_henle": tube([[2, -3.5, 0], [2, -8, 0], [4, -8, 0], [4, -3.5, 0]], 0.24, "#e8b84f", "the hairpin tube that pulls back water and salt"),
            "collecting_duct": tube([[4, -3.5, 0], [6.4, -3.5, 0], [6.4, -9.5, 0]], 0.32, "#c99a3f", "the tube that gathers the finished urine"),
        },
    },
    "heart": {
        "label": "A heart seen from the front with its four chambers, the big vessels going in and out",
        "world": "organ", "best_for": "the heart, pumping, blood circulation, heartbeat",
        "framing": {"frame_all": 0.3, "distance_scale": 0.55},
        "parts": {
            "heart": part("sphere", [0, 6, 0], [5.2, 6.2, 4.4], "#b8323c", "the muscular heart itself", opacity=0.45),
            "right_atrium": part("sphere", [-1.6, 7.6, 0], [2.3, 2.3, 2.3], "#3f6fb5", "the upper right chamber that receives blood from the body"),
            "left_atrium": part("sphere", [1.6, 7.6, 0], [2.3, 2.3, 2.3], "#d0393f", "the upper left chamber that receives blood from the lungs"),
            "right_ventricle": part("sphere", [-1.3, 4.5, 0.4], [2.5, 2.8, 2.5], "#3f6fb5", "the lower right chamber that pumps blood to the lungs"),
            "left_ventricle": part("sphere", [1.4, 4.4, 0.4], [2.8, 3.2, 2.8], "#d0393f", "the strong lower left chamber that pumps blood to the body"),
            "vena_cava": tube([[-4, 13, 0], [-2.4, 10.8, 0], [-1.7, 8.8, 0]], 0.38, "#3f6fb5", "the big vein that brings blood back from the body"),
            "pulmonary_artery": tube([[-0.5, 8.8, 0.6], [-2.5, 11, 1.8], [-5.2, 11.6, 1.8]], 0.34, "#6a7fc9", "the artery that carries blood to the lungs"),
            "aorta": tube([[1.2, 9, 0], [1.8, 12, 0], [0.2, 13.6, 0], [-2.2, 12.6, 0]], 0.42, "#d0393f", "the main artery that sends blood out to the body"),
        },
    },
    "eye": {
        "label": "A human eye seen from the front and slightly above, with its see-through parts",
        "world": "organ", "best_for": "the eye, seeing, light, focusing, retina",
        "framing": {"frame_all": 0.3, "distance_scale": 0.5},
        "parts": {
            "eyeball": part("sphere", [0, 6, 0], [6, 6, 6], "#f2eee8", "the white ball of the eye", opacity=0.5),
            "retina": part("sphere", [0, 6, -0.4], [5.2, 5.2, 5.2], "#c85a64", "the light-sensing layer at the back", opacity=0.4),
            "cornea": part("sphere", [0, 6, 2.7], [3, 3, 1.5], "#bfe6ff", "the clear window at the front", opacity=0.4),
            "lens": part("sphere", [0, 6, 1.5], [2.4, 2.4, 1.2], "#e8f0c8", "the lens that focuses light", opacity=0.7),
            "iris": part("torus", [0, 6, 3.0], [2.6, 2.6, 0.7], "#3f7fb5", "the coloured ring that sets how much light gets in"),
            "pupil": part("sphere", [0, 6, 3.2], [1.0, 1.0, 0.3], "#0a0a0a", "the opening in the middle of the iris"),
            "optic_nerve": tube([[0, 6, -3], [0, 6, -6], [1.6, 6, -9]], 0.5, "#e8c070", "the cable that carries signals to the brain"),
        },
    },
    "microwave oven": {
        "label": "A microwave oven cut open: the magnetron on top, a waveguide, the waves, the plate and the food",
        "world": "stage", "best_for": "microwave oven, heating food, microwaves, water molecules",
        "framing": {"frame_all": 0.3, "distance_scale": 0.6},
        "parts": {
            "oven": part("box", [0, 2.5, 0], [8, 5, 6], "#cfd3d8", "the metal box", opacity=0.22),
            "magnetron": part("cylinder", [3, 6.3, 0], [1.6, 2.4, 1.6], "#5a6a8a", "the part that makes the microwaves"),
            "waveguide": part("box", [1.2, 5.4, 0], [3.6, 0.6, 1.2], "#9aa5b5", "the channel that guides the waves into the box"),
            "microwaves": part("ring", [0, 3.2, 0], [4, 4, 4], "#ffd24a", "the waves that fill the box", opacity=0.7),
            "plate": part("cylinder", [0, 0.9, 0], [3.4, 0.15, 3.4], "#e8e8f0", "the turning plate"),
            "food": part("sphere", [0, 1.9, 0], [1.8, 1.4, 1.8], "#d98b4a", "the food being heated"),
            "door_mesh": part("box", [4.1, 2.5, 0], [0.2, 3.6, 5], "#2a3038", "the door with its metal mesh that keeps the waves in", opacity=0.5),
        },
    },
    "hydroelectric dam": {
        "label": "A dam holding back a reservoir, with a pipe to a turbine and generator, then power lines",
        "world": "stage", "best_for": "hydroelectric dam, water power, turbines, electricity",
        "framing": {"frame_all": 0.3, "distance_scale": 0.6},
        "parts": {
            "reservoir": part("box", [-6, 1.5, 0], [10, 3, 8], "#3d7fc4", "the water held behind the dam", opacity=0.8),
            "dam_wall": part("box", [-0.8, 3, 0], [1.6, 6, 8], "#b9b4aa", "the wall that holds the water back"),
            "penstock": tube([[-1.4, 1.4, 0], [1.5, 1.2, 0], [3.6, 0.9, 0]], 0.5, "#7a838f", "the big pipe that carries water to the turbine"),
            "turbine": part("cylinder", [4.4, 0.9, 0], [2, 0.6, 2], "#e0a020", "the wheel the water pushes round"),
            "generator": part("cylinder", [4.4, 2.5, 0], [1.6, 2, 1.6], "#4f6fa0", "the machine that turns spinning into electricity"),
            "transmission_tower": part("cone", [8.5, 2.5, 0], [0.9, 5, 0.9], "#8a93a0", "the tower that carries power lines away"),
            "power_line": tube([[5.2, 3.2, 0], [7, 4.4, 0], [8.5, 5, 0], [11, 4.4, 0]], 0.1, "#ffd24a", "the line that carries electricity to towns"),
        },
    },
    "solar panel": {
        "label": "The sun, sunlight reaching a solar panel (glass over silicon cells), the flow of current and an inverter",
        "world": "stage", "best_for": "solar power, solar panels, sunlight to electricity",
        "framing": {"frame_all": 0.3, "distance_scale": 0.6},
        "parts": {
            "sun": part("sphere", [-6, 9, 0], [2.6, 2.6, 2.6], "#ffd24a", "the sun"),
            "sunlight": tube([[-5, 8, 0], [-1.5, 5.2, 0], [0.8, 3.3, 0]], 0.16, "#ffe58a", "the light travelling to the panel"),
            "glass": part("box", [2, 2.9, 0], [5.2, 0.1, 3.6], "#cfe8ff", "the glass cover", opacity=0.3),
            "solar_cells": part("box", [2, 2.5, 0], [5, 0.2, 3.4], "#1d3a7a", "the silicon cells that turn light into electric current"),
            "current": tube([[4.6, 2.4, 0], [6.6, 2.4, 0], [6.6, 1.2, 0]], 0.12, "#ffd24a", "the electric current leaving the panel"),
            "inverter": part("box", [7.2, 0.8, 0], [1.6, 2, 1.2], "#8a93a0", "the box that changes the current for home use"),
            "to_home": tube([[8.1, 1.4, 0], [10, 2.6, 0], [11.5, 2.6, 0]], 0.1, "#ffd24a", "the wire that carries power into the home"),
        },
    },
    "canal locks": {
        "label": "A canal lock in side view: upper canal on the left, lower canal on the right, a chamber with a gate at each end and a ship that rises",
        "world": "stage", "best_for": "canal locks, ships climbing or descending, water levels, the Panama Canal",
        "framing": {"frame_all": 0.9, "distance_scale": 1.9},
        "parts": {
            "ground": part("box", [0, -0.5, 0], [20, 1, 6], "#8a7a5c", "the land the canal is cut into"),
            "upper_canal": part("box", [-6.5, 2.75, 0], [7, 5.5, 4.6], "#3d7fc4", "the high water of the canal", opacity=0.85),
            "lower_canal": part("box", [6.5, 1.0, 0], [7, 2, 4.6], "#3d7fc4", "the low water of the canal", opacity=0.85),
            "ship": {**part("box", [6.5, 2.5, 0], [4.6, 1.3, 1.6], "#c5382c", "the ship that has to change level"),
                     "poses": {"in_chamber": {"pos": [0, 2.5, 0]}, "raised": {"pos": [0, 6.0, 0]}, "upper_canal": {"pos": [-6.5, 6.0, 0]}}},
            "lock_chamber": part("box", [0, 1.0, 0], [5.7, 2, 4.6], "#3d7fc4", "the lock chamber, a long box of water between two gates", opacity=0.85),
            "lower_gate": part("box", [3, 3.1, 0], [0.3, 6.2, 4.6], "#6b5b45", "the gate at the low end of the chamber"),
            "upper_gate": part("box", [-3, 2.75, 0], [0.3, 5.5, 4.6], "#6b5b45", "the gate at the high end of the chamber"),
            "culvert": tube([[-4.5, 0.8, 2.5], [-2, 0.8, 2.5], [0, 1.0, 2.4]], 0.3, "#7a838f", "the underground pipe that lets water flow into or out of the chamber"),
            "chamber_water_full": part("box", [0, 2.75, 0], [5.7, 5.5, 4.6], "#4a90d9", "the chamber once it has filled up to the high level", opacity=0.85),
        },
    },
    "wind turbine": {
        "label": "A wind turbine seen from the front: tower, nacelle, three blades, wind and the power cable",
        "world": "stage", "best_for": "wind turbines, wind power, generators",
        "framing": {"frame_all": 0.3, "distance_scale": 0.7},
        "parts": {
            "tower": part("cylinder", [0, 5, 0], [0.8, 10, 0.8], "#e8ebef", "the tall tower that lifts everything into faster wind"),
            "nacelle": part("box", [0, 10.5, 0], [2.6, 1.1, 1.1], "#d0d4da", "the housing on top that holds the machinery", opacity=0.45),
            "generator": part("cylinder", [-0.5, 10.5, 0], [1.0, 1.4, 1.0], "#4f6fa0", "the generator that turns spinning into electricity", rot=[0, 0, 90]),
            "hub": part("sphere", [1.4, 10.5, 0.6], [0.9, 0.9, 0.9], "#f2f4f6", "the hub the blades are fixed to"),
            "blade_a": part("box", [1.4, 13.1, 0.6], [0.4, 5, 0.1], "#f2f4f6", "one of the three long blades", rot=[0, 0, 0]),
            "blade_b": part("box", [-0.85, 9.2, 0.6], [0.4, 5, 0.1], "#f2f4f6", "the second blade", rot=[0, 0, 120]),
            "blade_c": part("box", [3.65, 9.2, 0.6], [0.4, 5, 0.1], "#f2f4f6", "the third blade", rot=[0, 0, 240]),
            "wind": tube([[-9, 9, 1.2], [-6, 9.6, 1.2], [-3.2, 10.2, 1.2]], 0.12, "#bfe6ff", "the moving air that pushes the blades"),
            "power_cable": tube([[0, 10.2, -0.6], [0, 0.4, -0.6], [3.5, 0.2, 0]], 0.14, "#ffd24a", "the cable that carries the electricity down and away"),
        },
    },
    "battery": {
        "label": "A battery cell cut open: two electrodes with a chemical paste between them, a wire and a bulb",
        "world": "stage", "best_for": "batteries, chemical energy, electric current, electrons",
        "framing": {"frame_all": 0.3, "distance_scale": 0.6},
        "parts": {
            "case": part("cylinder", [0, 3.5, 0], [3.4, 7, 3.4], "#9aa5b5", "the metal can around the cell", opacity=0.22),
            "negative_electrode": part("box", [-1.2, 3.5, 0], [1.3, 5, 2.4], "#5a6072", "the side that gives up electrons"),
            "positive_electrode": part("box", [1.2, 3.5, 0], [1.3, 5, 2.4], "#c97b3a", "the side that takes electrons in"),
            "electrolyte": part("box", [0, 3.5, 0], [1.0, 5, 2.4], "#e9e3a8", "the paste between them that lets only charged atoms through", opacity=0.6),
            "wire": tube([[-1.2, 6.2, 0], [-1.2, 8.6, 0], [1.2, 8.6, 0], [1.2, 6.2, 0]], 0.13, "#d0d4da", "the wire that joins the two sides outside the cell"),
            "electron_flow": tube([[-1.0, 8.8, 0.35], [0, 8.8, 0.35], [1.0, 8.8, 0.35]], 0.09, "#ffd24a", "the electrons travelling along the wire"),
            "bulb": part("sphere", [0, 9.7, 0], [1.4, 1.4, 1.4], "#ffe58a", "the bulb that the current lights"),
        },
    },
    "refrigerator": {
        "label": "A real refrigerator in side cross-section at true proportions: tall insulated cabinet with a door and handle, freezer shelf on top with the cooling coil, shelves with food, the compressor at the bottom back and the hot condenser coil on the back wall, joined by thin pipes into one loop",
        "world": "kitchen", "best_for": "refrigerators, fridges, cooling, refrigerant, heat pumps, freezers",
        "framing": {"whole": True},
        "cues": [  # what the narration says happens, shown at the moment it is said
            {"id": "cue_leak_in", "match": r"flows from hot to cold|naturally|backwards",
             "effect": {"kind": "arrow", "path": [[-5.9, 10.6, 0.7], [-0.4, 10.6, 0.7]], "count": 6, "color": "#ff6b4a", "speed": 1.2}},
            {"id": "cue_push_out", "match": r"pushes heat|out into the warmer|moves heat out",
             "effect": {"kind": "arrow", "path": [[1.6, 9.2, 0.7], [-5.9, 9.2, 0.7]], "count": 7, "color": "#ff9a5c", "speed": 1.2}},
            {"id": "cue_squeeze", "match": r"squeez|compress|pump",
             "effect": {"kind": "rings", "pos": [-2.0, 1.4, 0.95], "radius": 2.2, "color": "#ffd166", "speed": 2.2}},
            {"id": "cue_valve", "match": r"throttl|obstruction|thumb|narrow|garden hose",
             "effect": {"kind": "burst", "pos": [-4.2, 11.2, 0.3], "radius": 1.0, "count": 26, "color": "#ffe0a3", "speed": 1.6}},
            {"id": "cue_boil", "match": r"pressure drop|boiling point|fizz|turns into vapor|evaporat",
             "effect": {"kind": "particles", "region": {"center": [-3.1, 14.6, 0], "size": [0.9, 3.4, 0.9]}, "count": 40,
                        "color": "#d6f1ff", "speed": 2.6, "dir": 1, "size": 0.14}},
            {"id": "cue_absorb", "match": r"absorbs heat|from the food|takes in heat",
             "effect": {"kind": "arrow", "path": [[-1.0, 8.4, 0.8], [-1.0, 14.0, 0.8]], "count": 6, "color": "#ffb08a", "speed": 1.2}},
            {"id": "cue_loop", "match": r"cycle repeats|lap around|again and again",
             "effect": {"kind": "arrow", "path": [[-2.4, 2.6, 0.9], [-4.7, 3.8, 0.9], [-4.7, 10.8, 0.9], [-4.2, 11.7, 0.9], [-2.6, 16.5, 0.9],
                                                  [-2.6, 14.1, 0.9], [-3.0, 6.0, 0.9], [-2.0, 2.5, 0.9]], "count": 12, "color": "#ffffff", "speed": 1.4}},
        ],
        "ambient": {  # what the heat actually does: warm air rises off the hot coil; cold air sinks in the cabinet
            "heat_rising": {"kind": "particles", "region": {"center": [-5.6, 7.5, 0], "size": [1.6, 6.5, 1.6]}, "count": 36,
                            "color": "#ff9a5c", "speed": 1.4, "dir": 1, "size": 0.16, "always": True},
            "compressor_hum": {"kind": "rings", "pos": [-2.0, 1.4, 0.95], "radius": 1.5, "color": "#d6dde6", "speed": 1.0, "always": True},
            "heat_out": {"kind": "arrow", "path": [[-4.9, 6.6, 0.5], [-5.9, 6.6, 0.5]], "count": 3, "color": "#ff9a5c", "speed": 1.2, "always": True},
            "cold_air_sinking": {"kind": "particles", "region": {"center": [0, 9.5, 0], "size": [5.0, 8.0, 4.2]}, "count": 44,
                                 "color": "#9fe0ff", "speed": 0.7, "dir": -1, "size": 0.14, "always": True},
        },
        "physics": "refrigeration_cycle",  # flow colours and speeds come from factflow.physics, not from the hex values below
        # Real proportions (1 unit = 10 cm): about 65 cm deep (x), 170 cm tall (y), 60 cm wide (z); pipes are thin like real copper tube.
        "parts": {
            "cabinet": part("shell", [0, 8.5, 0], [6.5, 17, 6], "#f6f7f9", "the insulated box that keeps the cold in, cut open down the side so the inside shows"),
            "liner": part("shell", [-0.15, 8.55, 0], [6.0, 16.4, 5.5], "#eefafb", "the smooth inner lining of the cold section"),
            "cut_top": part("box", [0, 16.92, 3.0], [6.5, 0.2, 0.1], "#e8573f", "the cut edge of the top wall"),
            "cut_bottom": part("box", [0, 0.1, 3.0], [6.5, 0.2, 0.1], "#e8573f", "the cut edge of the bottom"),
            "cut_back": part("box", [-3.15, 8.5, 3.0], [0.2, 17, 0.1], "#e8573f", "the cut edge of the back wall"),
            "door": part("box", [3.4, 9.2, 0], [0.35, 15.6, 5.8], "#ffffff", "the door with its rubber seal"),
            "handle": part("box", [3.75, 11.6, 0], [0.18, 4.0, 0.35], "#8d99a6", "the door handle"),
            "freezer_shelf": part("box", [-0.1, 13.6, 0], [6.0, 0.15, 5.6], "#b6dbe6", "the shelf that divides the freezer from the fresh-food section"),
            "shelf_upper": part("box", [-0.1, 10.3, 0], [6.0, 0.12, 5.6], "#bfe3ea", "a glass shelf", opacity=0.8),
            "shelf_lower": part("box", [-0.1, 6.6, 0], [6.0, 0.12, 5.6], "#bfe3ea", "a glass shelf", opacity=0.8),
            "floor": part("box", [-0.1, 3.0, 0], [6.0, 0.15, 5.6], "#b6dbe6", "the floor of the cold section, above the machine compartment"),
            "food": part("prop", [-1.0, 7.5, 0.4], [1.6, 1.6, 1.6], "#d8352a", "the food that has to stay cold", kind="apple"),
            "milk": part("prop", [1.1, 11.2, 0.3], [1.5, 1.8, 1.5], "#fafafa", "a carton of milk", kind="milk"),
            "jar": part("prop", [-1.6, 11.05, 0.5], [1.3, 1.5, 1.3], "#7a2a5e", "a jar of jam", kind="jar"),
            "bottle": part("prop", [0.9, 8.05, -0.6], [1.0, 2.9, 1.0], "#f08a24", "a bottle of juice", kind="bottle"),
            "cheese": part("prop", [-1.4, 3.8, 0.2], [1.8, 1.4, 1.5], "#f4c542", "a wedge of cheese", kind="cheese"),
            "eggs": part("prop", [1.2, 3.75, 0.3], [1.8, 1.3, 1.5], "#f1e4cc", "a few eggs", kind="eggs"),
            "evaporator": tube([[-2.6, 16.5, 0], [2.4, 16.5, 0], [2.4, 16.0, 0], [-2.6, 16.0, 0], [-2.6, 15.5, 0], [2.4, 15.5, 0],
                                [2.4, 15.0, 0], [-2.6, 15.0, 0], [-2.6, 14.5, 0], [2.4, 14.5, 0], [2.4, 14.1, 0], [-2.6, 14.1, 0]],
                               0.07, "#5fb7d4", "the cold coil inside the freezer where the liquid takes in heat", flow={"from": "#2f80ed", "to": "#9fe0ff"}),
            "compressor": part("cylinder", [-2.0, 1.4, 0], [1.7, 2.2, 1.7], "#3b4656", "the pump that squeezes the refrigerant gas", anim={"hz": 1.6, "amp": 0.07}),
            "condenser": tube([[-4.7, 3.8, 0], [-3.8, 3.8, 0], [-3.8, 4.4, 0], [-4.7, 4.4, 0], [-4.7, 5.0, 0], [-3.8, 5.0, 0],
                               [-3.8, 5.6, 0], [-4.7, 5.6, 0], [-4.7, 6.2, 0], [-3.8, 6.2, 0], [-3.8, 6.8, 0], [-4.7, 6.8, 0],
                               [-4.7, 7.4, 0], [-3.8, 7.4, 0], [-3.8, 8.0, 0], [-4.7, 8.0, 0], [-4.7, 8.6, 0], [-3.8, 8.6, 0],
                               [-3.8, 9.2, 0], [-4.7, 9.2, 0], [-4.7, 9.8, 0], [-3.8, 9.8, 0]],
                              0.06, "#e07a3f", "the hot coil on the back where the gas lets its heat out", flow={"from": "#ff3b30", "to": "#ff9f40"}),
            "expansion_valve": part("cylinder", [-4.2, 11.2, 0], [0.35, 0.9, 0.35], "#e0a020", "the narrow tube where the pressure suddenly drops"),
            "hot_pipe": tube([[-2.4, 2.5, 0], [-3.2, 3.0, 0], [-4.7, 3.8, 0]], 0.07, "#d0393f", "the pipe that carries hot high-pressure gas to the coil", flow={"from": "#ff3b30", "to": "#ff5a3a"}),
            "liquid_pipe": tube([[-3.8, 9.8, 0], [-4.4, 10.4, 0], [-4.2, 10.8, 0]], 0.07, "#e0894a", "the pipe that carries the cooled liquid to the narrow tube", flow={"from": "#ff9f40", "to": "#ff9f40"}),
            "cold_pipe": tube([[-4.2, 11.7, 0], [-3.6, 13.0, 0], [-3.0, 15.0, 0], [-2.6, 16.5, 0]], 0.07, "#5fb7d4", "the pipe that carries the cold liquid into the freezer", flow={"from": "#4aa8ff", "to": "#2f80ed"}),
            "return_pipe": tube([[-2.6, 14.1, 0], [-3.0, 12.6, 0], [-3.0, 6.0, 0], [-2.4, 3.0, 0], [-2.0, 2.5, 0]], 0.07, "#9ac7e0", "the pipe that brings the warmed gas back to the pump", flow={"from": "#9fe0ff", "to": "#b0c4ff"}),
        },
    },
    "lungs": {
        "label": "Lungs from the front: windpipe, two branching tubes, two lungs, a magnified air sac wrapped in a blood vessel, and the diaphragm",
        "world": "organ", "best_for": "lungs, breathing, oxygen, the diaphragm",
        "framing": {"frame_all": 0.3, "distance_scale": 0.62},
        "parts": {
            "trachea": tube([[0, 16.5, 0], [0, 14.2, 0], [0, 12.6, 0]], 0.5, "#e8b8a0", "the windpipe that carries air down"),
            "left_bronchus": tube([[0, 12.6, 0], [-1.8, 11.2, 0], [-3, 9.4, 0]], 0.38, "#e8b8a0", "the tube that carries air into the left lung"),
            "right_bronchus": tube([[0, 12.6, 0], [1.8, 11.2, 0], [3, 9.4, 0]], 0.38, "#e8b8a0", "the tube that carries air into the right lung"),
            "left_lung": part("sphere", [-3.2, 8.4, 0], [4.6, 7.4, 3.2], "#e58a8f", "the left lung", opacity=0.55),
            "right_lung": part("sphere", [3.2, 8.4, 0], [4.6, 7.4, 3.2], "#e58a8f", "the right lung", opacity=0.55),
            "bronchioles": tube([[-3, 9.4, 0], [-3.4, 7.4, 0.3], [-4.2, 5.8, 0.4]], 0.16, "#e8b8a0", "the thin branching tubes inside the lung"),
            "diaphragm": part("cylinder", [0, 3.9, 0], [8.6, 0.6, 3.4], "#b86a5a", "the muscle under the lungs that pulls them open"),
            "air_sac": part("sphere", [0, 1.4, 0], [2.4, 2.4, 2.4], "#f4a6b0", "one tiny air sac at the end of a tube, magnified", opacity=0.5),
            "blood_vessel": part("coil", [0, 1.4, 0], [2.7, 2.7, 2.7], "#d0393f", "the tiny blood vessel wrapped around the air sac", turns=4),
        },
    },
    "water treatment": {
        "label": "A water treatment plant from left to right: intake pipe, screen, settling basin, sand filter, chlorine tank, clean water pipe",
        "world": "stage", "best_for": "water treatment, clean drinking water, filtering, disinfecting",
        "framing": {"frame_all": 0.3, "distance_scale": 0.9},
        "parts": {
            "intake_pipe": tube([[-9.5, 2, 0], [-7.5, 2, 0], [-6.2, 2, 0]], 0.4, "#7a838f", "the pipe that brings in river water"),
            "screen": part("box", [-5.9, 2, 0], [0.2, 3, 3], "#555b66", "the mesh that catches sticks and leaves", opacity=0.7),
            "settling_basin": part("box", [-1.7, 1.2, 0], [5.4, 2.4, 3.4], "#3d7fc4", "the big basin where dirt sinks to the bottom", opacity=0.6),
            "sludge": part("box", [-1.7, 0.25, 0], [5.0, 0.5, 3.0], "#7a5c3a", "the dirt that has sunk to the bottom"),
            "filter_tank": part("box", [4, 1.6, 0], [3.2, 3.2, 3.4], "#9aa5b5", "the tank the water seeps down through", opacity=0.3),
            "sand_layer": part("box", [4, 0.95, 0], [3.0, 1.0, 3.2], "#e3c98a", "the sand that traps tiny particles"),
            "gravel_layer": part("box", [4, 0.3, 0], [3.0, 0.6, 3.2], "#8a8f98", "the gravel that holds the sand up"),
            "chlorine_tank": part("cylinder", [8.4, 1.4, 0], [2.4, 2.8, 2.4], "#4a90d9", "the tank where a little chlorine kills germs"),
            "clean_water_pipe": tube([[9.8, 1, 0], [11.5, 1, 0], [13, 1.6, 0]], 0.4, "#7a838f", "the pipe that sends clean water to homes"),
        },
    },
}


def model_names() -> list[str]:
    return sorted(MODELS)


def model_catalog_text(only: str | None = None) -> str:
    """The catalog as the writer reads it: each model, its world, and its parts with one-line notes (and named poses)."""
    lines = []
    for name in ([only] if only else model_names()):
        m = MODELS[name]
        parts = []
        for pid, p in m["parts"].items():
            poses = f" [poses: {', '.join(p['poses'])}]" if p.get("poses") else ""
            parts.append(f"{pid} = {p['note']}{poses}")
        lines.append(f"{name} ({m['label']}); parts: " + "; ".join(parts))
    return "\n".join(lines)


def model_visuals(name: str) -> dict[str, Any]:
    """The ``visuals`` block a model stands for: its world, its objects (every part) and its framing."""
    m = MODELS[name]
    return {"world": m["world"], "objects": {pid: dict(p["obj"]) for pid, p in m["parts"].items()}, "framing": dict(m["framing"])}


MODEL_SUBJECTS = {
    "kidney": ("kidney",), "heart": ("heart",), "eye": ("human eye",), "microwave oven": ("microwave oven",),
    "hydroelectric dam": ("hydroelectric dam",), "solar panel": ("solar panel",), "canal locks": ("canal locks",),
    "wind turbine": ("wind turbine",), "refrigerator": ("refrigerator",), "battery": ("battery",), "lungs": ("lungs",), "water treatment": ("water treatment",),
}


def model_for_subject(subject: str | None) -> str | None:
    """The model that draws a seed subject, or None: a topic without a model is not made, because it would be grey boxes."""
    return next((m for m, names in MODEL_SUBJECTS.items() if subject in names), None)


def _squeeze(name: str, k: float) -> None:
    """Narrow a wide model along x so it fits a portrait frame: positions, box widths, tube paths and poses scale; round parts keep their shape."""
    for p in MODELS[name]["parts"].values():
        o = p["obj"]
        o["pos"][0] = round(o["pos"][0] * k, 3)
        if o["shape"] == "box":
            o["size"][0] = round(o["size"][0] * k, 3)
        for pt in o.get("path", []):
            pt[0] = round(pt[0] * k, 3)
        for pose in p.get("poses", {}).values():
            if "pos" in pose:
                pose["pos"][0] = round(pose["pos"][0] * k, 3)


_squeeze("canal locks", 0.42)
_squeeze("water treatment", 0.55)
