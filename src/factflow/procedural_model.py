"""Build a topic model by code from a list of part names, so a script is never discarded for lack of a hand-built model.

The writer only names the parts (``{"id", "label"}``: words, no geometry). This module chooses each part's shape from its name
(a "coil" is a coil, a "pipe" a tube, a "pump" a cylinder ...), colours it, and lays the parts out in the order the story shows
them in a portrait-friendly zigzag, joining neighbours with tubes. The result is deterministic, so the same names always draw the
same picture. Hand-built models in ``workshop_models`` are richer; this is the fallback that always works.
"""
from __future__ import annotations

import re
from typing import Any

from factflow.workshop_models import MODELS, part, tube

MIN_PARTS, MAX_PARTS = 4, 14
SHAPE_WORDS = (
    ("tube", ("pipe", "tube", "duct", "vessel", "artery", "vein", "wire", "cable", "line", "channel", "canal", "hose", "conduit", "tract", "nerve", "airway")),
    ("coil", ("coil", "winding", "spring", "spiral", "filament", "radiator", "condenser", "evaporator")),
    ("cone", ("valve", "nozzle", "tip", "funnel", "spout", "needle", "horn", "cone")),
    ("torus", ("wheel", "gear", "rotor", "turbine", "ring", "gasket", "seal", "iris", "fan", "propeller", "blade")),
    ("sphere", ("ball", "sphere", "bulb", "cell", "drop", "bubble", "lens", "sac", "bladder", "globe", "core", "nucleus")),
    ("capsule", ("capsule", "bag", "pill", "bean", "gland", "organ", "stomach", "intestine", "bean")),
    ("cylinder", ("pump", "compressor", "motor", "engine", "piston", "cylinder", "tank", "chamber", "barrel", "shaft", "rod", "column", "tower", "chimney", "reactor", "boiler", "battery", "magnetron")),
    ("box", ("plate", "panel", "wall", "door", "cabinet", "box", "case", "frame", "shield", "floor", "roof", "deck", "hull", "body", "housing", "screen", "grid", "dam", "tray", "shelf")),
)
SIZES = {"box": [3.4, 2.0, 2.2], "cylinder": [2.2, 2.6, 2.2], "sphere": [2.5, 2.5, 2.5], "coil": [2.4, 3.0, 2.4], "cone": [1.6, 2.0, 1.6],
         "torus": [2.8, 2.8, 0.8], "capsule": [1.8, 2.8, 1.8]}
COLOUR_WORDS = (("#d0393f", ("hot", "heat", "blood", "red", "fire", "flame", "burn", "spark")), ("#5fb7d4", ("cold", "cool", "ice", "freez", "water")),
                ("#e0a020", ("fuel", "oil", "gas", "light", "sun", "gold")), ("#9aa5b5", ("metal", "steel", "iron", "frame", "case", "wall", "body")),
                ("#7bb661", ("plant", "leaf", "food", "green", "cell")))
PALETTE = ("#4f6fa0", "#e07a3f", "#7bb661", "#c5382c", "#e0a020", "#8a6fc0", "#3fa7a0", "#c0709a")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower().replace("_", " "))


def shape_for(part_id: str, label: str) -> str:
    """Shape from the part's name first, then from its label; names the kit does not know become a box (a plain, honest block)."""
    for source in (_words(part_id), _words(label)):
        for shape, keys in SHAPE_WORDS:
            if any(w.startswith(k) or k in w for w in source for k in keys):
                return shape
    return "box"


def colour_for(part_id: str, label: str, index: int, taken: str | None) -> str:
    words = _words(part_id) + _words(label)
    for colour, keys in COLOUR_WORDS:
        if any(w.startswith(k) for w in words for k in keys) and colour != taken:
            return colour
    colour = PALETTE[index % len(PALETTE)]
    return PALETTE[(index + 1) % len(PALETTE)] if colour == taken else colour


def build_model(name: str, parts: list[dict[str, str]], world: str = "stage") -> dict[str, Any]:
    """A model dict (same shape as ``MODELS`` entries) from ordered ``{"id", "label"}`` parts. Raises ValueError on unusable input."""
    seen: set[str] = set()
    clean = []
    for p in parts:
        pid = re.sub(r"[^a-z0-9_]+", "_", str(p.get("id", "")).lower()).strip("_")
        if pid and pid not in seen:
            seen.add(pid)
            clean.append((pid, " ".join(str(p.get("label") or pid.replace("_", " ")).split())[:120]))
    if not MIN_PARTS <= len(clean) <= MAX_PARTS:
        raise ValueError(f"{len(clean)} parts; a model needs {MIN_PARTS}-{MAX_PARTS}.")
    solids = [(pid, label) for pid, label in clean if shape_for(pid, label) != "tube"]
    step = min(2.3, 12.0 / max(1, len(solids)))
    spots: dict[str, list[float]] = {}
    for i, (pid, _) in enumerate(solids):
        spots[pid] = [(-2.4 if i % 2 == 0 else 2.4), round(1.6 + i * step, 2), 0.0]
    built: dict[str, Any] = {}
    taken = None
    for i, (pid, label) in enumerate(clean):
        shape = shape_for(pid, label)
        colour = colour_for(pid, label, i, taken)
        taken = colour
        if shape == "tube":
            before = next((spots[q] for q, _ in reversed(clean[:i]) if q in spots), None)
            after = next((spots[q] for q, _ in clean[i + 1:] if q in spots), None)
            if before is None and after is None:
                before, after = [0.0, 1.0, 0.0], [0.0, 3.0, 0.0]
            a = before or [after[0], after[1] - 2.0, 0.0]
            b = after or [a[0], a[1] + 2.0, 0.0]
            mid = [round((a[0] + b[0]) / 2 + (1.1 if a[0] == b[0] else 0.0), 2), round((a[1] + b[1]) / 2, 2), 1.0]
            built[pid] = tube([[a[0], a[1], 0.8], mid, [b[0], b[1], 0.8]], 0.22, colour, label)
        else:
            extra = {"turns": 5} if shape == "coil" else {}
            if shape == "torus":
                extra["spin"] = 90  # wheels, fans, gears and rotors turn: the model is a running simulation, not a still life
            built[pid] = part(shape, spots[pid], list(SIZES[shape]), colour, label, **extra)
    return {"label": name, "world": world, "best_for": "", "source": "procedural", "framing": {"frame_all": 0.3, "distance_scale": 0.62}, "parts": built}


def register(name: str, parts: list[dict[str, str]]) -> dict[str, Any]:
    model = build_model(name, parts)
    MODELS[name] = model
    return model


def auto_name(question: str) -> str:
    stop = {"how", "does", "do", "did", "a", "an", "the", "work", "works", "why", "what", "is", "are", "of", "to"}
    words = [w for w in _words(question) if w not in stop]
    return "auto-" + "-".join(words[:3] or ["topic"])


def parts_from_visuals(visuals: dict[str, Any]) -> list[dict[str, str]]:
    """Part names a draft declared: ``visuals.parts`` first; if the writer ignored the instructions and drew ``objects``, only their
    ids are kept (their geometry is discarded, because pictures are made by code)."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in list(visuals.get("parts") or []):
        if isinstance(item, dict) and item.get("id") and item["id"] not in seen:
            seen.add(item["id"])
            out.append({"id": str(item["id"]), "label": str(item.get("label") or "")})
    for oid in (visuals.get("objects") or {}):
        if oid not in seen:
            seen.add(oid)
            out.append({"id": str(oid), "label": ""})
    return out
