"""Design a parts model for a topic that the hand-built catalog does not cover.

The language model proposes parts from the fetched passages (names, shapes, places, colours); this module only accepts a
design that passes geometric gates, so a topic never renders as a pile of hidden or identical boxes. A designed model is
registered under ``designed-<slug>`` and then behaves exactly like a catalog model. Part notes are picture labels, not claims.
"""
from __future__ import annotations

import re
from typing import Any

from factflow.llm_providers import ProviderChain
from factflow.workshop import SHAPES
from factflow.workshop_models import MODELS, part, tube
from factflow.workshop_worlds import world_names

MIN_PARTS, MAX_PARTS = 6, 14
DESIGN_WORLDS = ("stage", "organ", "workshop", "harbour", "valley", "street", "rooftop")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_ID = re.compile(r"^[a-z][a-z0-9_]{1,30}$")

DESIGN_SYSTEM = (
    "You design a simple 3D picture of the real parts of a thing, so each part can be shown while a narrator explains it. "
    "Use ONLY parts that the passages name or clearly describe. Reply with JSON only: "
    '{"label":"<one line: what the picture shows>","world":"stage|organ","parts":{"<part_id>":{"shape":"box|cylinder|sphere|cone|ring|capsule|torus|bean|coil|tube",'
    '"pos":[x,y,z],"size":[x,y,z],"color":"#rrggbb","note":"<what this part is and does, 4-12 words>","path":[[x,y,z],[x,y,z]],"radius":0.3}}}. '
    "Rules: 6 to 14 parts; ids are lower_snake_case; x runs left-right within -8..8, y is height 0..16, z depth -3..3; sizes 0.1..9 (thin panels may be 0.1-0.3); "
    "lay the parts out the way the real thing is arranged, spread so none hides another; use 'organ' for body parts and 'stage' for "
    "machines and structures; give every part a clearly different colour from its neighbours; 'path' and 'radius' only for tube "
    "(pipes, vessels, wires, flows), with 2 to 5 points."
)


def _vec(v: Any) -> bool:
    return isinstance(v, list) and len(v) == 3 and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in v)


def check_design(design: Any) -> list[str]:
    """Problems that make a designed model unusable; empty means every part can be drawn and seen."""
    if not isinstance(design, dict) or not isinstance(design.get("parts"), dict):
        return ["design must be an object with 'parts'."]
    problems: list[str] = []
    parts = design["parts"]
    if design.get("world") not in DESIGN_WORLDS or design.get("world") not in world_names():
        problems.append(f"world must be one of {', '.join(DESIGN_WORLDS)}.")
    if not MIN_PARTS <= len(parts) <= MAX_PARTS:
        problems.append(f"{len(parts)} parts; a model needs {MIN_PARTS}-{MAX_PARTS}.")
    seen: dict[tuple, str] = {}
    colours: set[str] = set()
    for pid, p in parts.items():
        if not _ID.match(str(pid)) or not isinstance(p, dict):
            problems.append(f"part id '{pid}' must be lower_snake_case.")
            continue
        if p.get("shape") not in SHAPES or p.get("shape") == "globe":
            problems.append(f"{pid}: shape must be one of box, cylinder, sphere, cone, ring, capsule, torus, bean, coil, tube.")
            continue
        if not _HEX.match(str(p.get("color", ""))):
            problems.append(f"{pid}: color must look like #rrggbb.")
        else:
            colours.add(p["color"].lower())
        if len(str(p.get("note", "")).split()) < 3:
            problems.append(f"{pid}: note must say what the part is and does.")
        if p["shape"] == "tube":
            path = p.get("path")
            if not (isinstance(path, list) and 2 <= len(path) <= 6 and all(_vec(q) for q in path)):
                problems.append(f"{pid}: a tube needs 'path' of 2-6 [x,y,z] points.")
            elif not (isinstance(p.get("radius"), (int, float)) and 0.1 <= p["radius"] <= 0.7):
                problems.append(f"{pid}: tube radius must be 0.1-0.7.")
            elif any(abs(q[0]) > 9 or q[1] < -1 or q[1] > 18 or abs(q[2]) > 4 for q in path):
                problems.append(f"{pid}: tube path leaves the frame (x -9..9, y -1..18, z -4..4).")
            continue
        if not (_vec(p.get("pos")) and _vec(p.get("size"))):
            problems.append(f"{pid}: pos and size must be [x,y,z] numbers.")
            continue
        if abs(p["pos"][0]) > 9 or p["pos"][1] < -1 or p["pos"][1] > 18 or abs(p["pos"][2]) > 4:
            problems.append(f"{pid}: position is outside the frame (x -9..9, y -1..18, z -4..4).")
        if not all(0.1 <= s <= 9 for s in p["size"]):
            problems.append(f"{pid}: every size must be 0.1-9.")
        key = (tuple(round(n) for n in p["pos"]), p["shape"])
        if key in seen:
            problems.append(f"{pid} sits where {seen[key]} already is; spread the parts out.")
        seen[key] = pid
    if len(colours) < min(4, len(parts)):
        problems.append("use at least 4 different colours so the parts can be told apart.")
    return problems


def normalize_design(design: Any) -> Any:
    """Clamp sizes into the drawable range before checking: a model that draws a 12-unit-tall body is right in spirit, only too big."""
    if isinstance(design, dict) and isinstance(design.get("parts"), dict):
        for p in design["parts"].values():
            if isinstance(p, dict) and _vec(p.get("size")):
                p["size"] = [min(9.0, max(0.1, float(n))) for n in p["size"]]
    return design


def slug_name(question: str) -> str:
    words = [w for w in re.findall(r"[a-z]+", question.lower()) if w not in {"how", "does", "do", "a", "an", "the", "work", "works", "why", "what", "is", "are"}]
    return "designed-" + "-".join(words[:3] or ["topic"])


def register_design(name: str, design: dict[str, Any]) -> None:
    """Put a checked design into the model registry so the writer and the planner treat it like a catalog model."""
    parts = {}
    for pid, p in design["parts"].items():
        if p["shape"] == "tube":
            parts[pid] = tube([list(map(float, q)) for q in p["path"]], float(p["radius"]), p["color"], p["note"])
        else:
            extra = {"turns": int(p.get("turns", 5))} if p["shape"] == "coil" else {}
            parts[pid] = part(p["shape"], [float(n) for n in p["pos"]], [float(n) for n in p["size"]], p["color"], p["note"], **extra)
    MODELS[name] = {"label": str(design.get("label", name)), "world": design["world"], "best_for": "", "source": "designed",
                    "framing": {"frame_all": 0.3, "distance_scale": 0.75}, "parts": parts}


def design_model(chain: ProviderChain, question: str, sources: list[dict[str, Any]], *, attempts: int = 3) -> dict[str, Any]:
    """``{"name", "problems"}``; the model is registered only when ``problems`` is empty."""
    passages = "\n".join(f"- {p}" for s in sources for p in s["paragraphs"][:12])
    user = f"QUESTION: {question}\nPASSAGES:\n{passages[:7000]}"
    problems: list[str] = ["no design attempted"]
    for _ in range(attempts):
        draft = chain.complete_json(DESIGN_SYSTEM, user, max_tokens=2200, temperature=0.3)
        draft = normalize_design(draft)
        problems = check_design(draft)
        if not problems:
            name = slug_name(question)
            register_design(name, draft)
            return {"name": name, "design": draft, "problems": []}
        user += "\nYOUR LAST DESIGN HAD THESE PROBLEMS, FIX THEM ALL:\n" + "\n".join(f"- {p}" for p in problems[:8])
    return {"name": None, "design": None, "problems": problems}
