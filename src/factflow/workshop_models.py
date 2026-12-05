"""Topic models: named parts that make a picture explain the narration.

A model is a set of parts, each one a drawable object (shape, position, size, colour; ``tube`` parts follow a path). A script
picks one model with ``visuals.model`` and every "So ..." fix ``show``s one part, so the part that appears is the part the
sentence is about. Parts keep a one-line ``note`` the writer reads to choose the right one; the note is a label for choosing
a picture, never a claim, so it is not evidence and is never spoken.

Positions are in the model's world (``world``); the camera frames whatever is on screen.
"""
from __future__ import annotations

from typing import Any


def tube(path: list[list[float]], radius: float, color: str, note: str) -> dict[str, Any]:
    """A curved pipe through ``path`` (absolute points). The object sits at the path's centre so the camera can focus on it."""
    cx, cy, cz = (sum(p[i] for p in path) / len(path) for i in range(3))
    return {"note": note, "obj": {"shape": "tube", "pos": [cx, cy, cz], "size": [1, 1, 1], "color": color, "radius": radius,
                                  "path": [[round(p[0] - cx, 3), round(p[1] - cy, 3), round(p[2] - cz, 3)] for p in path]}}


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
}


def model_names() -> list[str]:
    return sorted(MODELS)


def model_catalog_text() -> str:
    """The catalog as the writer reads it: each model, its world, and its parts with one-line notes."""
    lines = []
    for name in model_names():
        m = MODELS[name]
        lines.append(f"{name} ({m['label']}); parts: " + "; ".join(f"{pid} = {p['note']}" for pid, p in m["parts"].items()))
    return "\n".join(lines)


def model_visuals(name: str) -> dict[str, Any]:
    """The ``visuals`` block a model stands for: its world, its objects (every part) and its framing."""
    m = MODELS[name]
    return {"world": m["world"], "objects": {pid: dict(p["obj"]) for pid, p in m["parts"].items()}, "framing": dict(m["framing"])}
