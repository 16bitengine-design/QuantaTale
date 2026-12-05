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
