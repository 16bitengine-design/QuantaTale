"""Effects for the workshop scene: particles, flow lines and glow (docs/video-direction.md, roll-out step 3).

They make the invisible visible: fuel-air mix as drifting dots, a coloured path that things travel along, a glow
around a bright moment. Like objects, effects are defined once and then switched on or off by beats, and their
intensity is a pure function of time. The three.js page animates the motion itself from the same time value
using deterministic hashes, so renders are reproducible.

Symbols (docs/style-guide.md): ``particles``/``flow`` carry matter along paths, ``glow`` marks an active state, ``rings`` are
expanding concentric rings (sound, vibration, impact), ``burst`` is a spark burst (friction, clash) and ``arrow`` is a dashed
arrow that travels along a path (direction of travel). Add ``"always": true`` for motion that runs for the whole video.

Spec additions::

    "effects": {
      "mix":   {"kind": "particles", "region": {"center": [0, .6, 0], "size": [.8, .9, .8]}, "count": 60,
                "color": "#e0b43a", "speed": 1.0},
      "wire":  {"kind": "flow", "path": [[0, 1.3, 0], [1, 1.8, 0], [1.9, 1.4, 0]], "count": 14,
                "color": "#c9473a", "speed": 1.0},
      "spark": {"kind": "glow", "pos": [0, 1, 0], "radius": 0.45, "color": "#ffb347", "pulse": 2.0}
    }
    beat["effect"] = {"id": "mix", "action": "start"}      # or "stop"; optional
"""
from __future__ import annotations

import re
from typing import Any

KINDS = ("particles", "flow", "glow", "rings", "burst", "arrow")
ACTIONS = ("start", "stop")
FADE_SECONDS = 0.5
MAX_COUNT = 400  # keeps software-WebGL render time bounded
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _vec(value: Any) -> bool:
    return isinstance(value, (list, tuple)) and len(value) == 3 and all(isinstance(v, (int, float)) for v in value)


def _positive(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def check_effects(spec: dict[str, Any]) -> list[str]:
    """Problems with effect definitions and with the beats that switch them on or off."""
    problems: list[str] = []
    effects = spec.get("effects", {})
    if not isinstance(effects, dict):
        return ["'effects' must be an object of effect definitions."]
    for eid, d in effects.items():
        if not isinstance(d, dict) or d.get("kind") not in KINDS:
            problems.append(f"effect '{eid}': kind must be one of {', '.join(KINDS)}.")
            continue
        if not _HEX.match(str(d.get("color", ""))):
            problems.append(f"effect '{eid}': color must look like #rrggbb.")
        kind = d["kind"]
        if kind in ("particles", "flow") or (kind in ("rings", "burst", "arrow") and "count" in d):
            count = d.get("count")
            if not (isinstance(count, int) and not isinstance(count, bool) and 1 <= count <= MAX_COUNT):
                problems.append(f"effect '{eid}': count must be a whole number from 1 to {MAX_COUNT}.")
            if "speed" in d and not _positive(d["speed"]):
                problems.append(f"effect '{eid}': speed must be a positive number.")
            if "color_end" in d and not _HEX.match(str(d["color_end"])):
                problems.append(f"effect '{eid}': color_end must look like #rrggbb (dots change colour along the path).")
            if "size" in d and not _positive(d["size"]):
                problems.append(f"effect '{eid}': size must be a positive number.")
        if kind == "particles":
            region = d.get("region")
            if not isinstance(region, dict) or not _vec(region.get("center")) or not _vec(region.get("size")) \
                    or not all(v > 0 for v in region["size"]):
                problems.append(f"effect '{eid}': region needs center [x, y, z] and positive size [w, h, d].")
        elif kind in ("flow", "arrow"):
            path = d.get("path")
            if not isinstance(path, list) or len(path) < 2 or not all(_vec(p) for p in path):
                problems.append(f"effect '{eid}': path needs at least two [x, y, z] points.")
        else:
            if not _vec(d.get("pos")) or not _positive(d.get("radius")):
                problems.append(f"effect '{eid}': {kind} needs pos [x, y, z] and a positive radius.")
            if "pulse" in d and not (isinstance(d["pulse"], (int, float)) and d["pulse"] >= 0):
                problems.append(f"effect '{eid}': pulse must be zero or a positive number (cycles per second).")
    for i, beat in enumerate(spec.get("beats") or [], start=1):
        for ev in _beat_events(beat):
            if not isinstance(ev, dict) or ev.get("action") not in ACTIONS:
                problems.append(f"beat {i}: effect needs {{id, action}} with action in {', '.join(ACTIONS)}.")
            elif ev.get("id") not in effects:
                problems.append(f"beat {i}: effect '{ev.get('id')}' has no definition in 'effects'.")
    return problems


def _beat_events(beat: Any) -> list[Any]:
    """A beat's effect events: one ``{id, action}`` or a list of them (several pipes can start flowing at the same sentence)."""
    ev = beat.get("effect") if isinstance(beat, dict) else None
    return [] if ev is None else (list(ev) if isinstance(ev, list) else [ev])


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _intensity(events: list[tuple[float, str]], t: float) -> float:
    """0-1 level at time t. Each start/stop fades from wherever the level was, over FADE_SECONDS."""
    level, target, since = 0.0, 0.0, 0.0
    for start, action in events:
        if start > t:
            break
        level += (target - level) * _ease((start - since) / FADE_SECONDS)
        target, since = (1.0 if action == "start" else 0.0), start
    return level + (target - level) * _ease((t - since) / FADE_SECONDS)


def effect_states(spec: dict[str, Any], times: list[tuple[float, float]], t: float) -> list[dict[str, Any]]:
    """Effects visible at time ``t`` (intensity > 0), each as its definition plus ``id`` and ``intensity``."""
    events: dict[str, list[tuple[float, str]]] = {}
    for (start, _), beat in zip(times, spec["beats"]):
        for ev in _beat_events(beat):
            if isinstance(ev, dict):
                events.setdefault(ev["id"], []).append((start, ev["action"]))
    out = []
    for eid, defn in (spec.get("effects") or {}).items():
        level = _intensity(events.get(eid, []), t)
        if level > 0.001:
            out.append({"id": eid, **defn, "intensity": level})
    return out
