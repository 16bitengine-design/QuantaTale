"""Persistent workshop scene driven by storyboard beats (visual profile ``warm_workshop_low_poly_v1``).

All timing, object persistence and camera motion are computed here as pure functions of time, so they are
testable without a browser and renders are reproducible. A small three.js page
(``web/workshop_scene.html``) only draws the state this module produces. See docs/video-direction.md.

Spec additions on top of ``beats``::

    "objects": {"can": {"shape": "cylinder", "pos": [0, .6, 0], "size": [1.2, 1.2, 1.2], "color": "#b9bcc4",
                        "cutaway": true, "rot": [0, 0, 0], "spin": 0}}
    beat["object"]["to"] = {"pos": [...], "size": [...], "color": "#rrggbb", "spin": deg_per_second, "opacity": 0-1}

Objects are added, changed or removed, never swapped out, so the video stays one continuous take.
"""
from __future__ import annotations

import math
import re
from typing import Any

from .beats import check_beats
from .workshop_worlds import WORLDS, check_world, clamp_shot, world_of
from .workshop_captions import caption_state, check_caption_coverage, check_captions
from .workshop_effects import check_effects, effect_states
from .workshop_overlays import check_overlays, overlay_states

SHAPES = ("box", "cylinder", "sphere", "cone", "ring", "globe", "capsule", "torus", "bean", "tube", "coil", "shell")  # shell: a box without its front face, so the inside shows  # globe: low-poly planet with a visible axis rod
CHANGEABLE = ("pos", "size", "color", "spin", "opacity", "rot", "orbit")  # orbit: move on a circle about a centre
POP_SECONDS = 0.45  # an added object scales in with a small overshoot
CHANGE_FRACTION = 0.6  # a change finishes in the first 60% of its beat
FRAME_ALL = 0.4  # how far the camera target moves from the focused object toward the centre of all objects
SPREAD_BACKOFF = 0.9  # extra distance per unit of spread so every live object stays in shot
CAMERA_FRACTION = 0.7  # the camera settles on the new shot in the first 70% of the beat
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# Shot offsets from the focused object: azimuth (deg), distance and height above it, in scene units.
DEFAULT_SHOT = WORLDS["workshop"]["default_shot"]  # kept for compatibility; each world has its own opening shot


def _vec(value: Any, n: int = 3) -> bool:
    return isinstance(value, (list, tuple)) and len(value) == n and all(isinstance(v, (int, float)) for v in value)


def _is_path(path: Any) -> bool:
    return (isinstance(path, list) and len(path) >= 2
            and all(isinstance(p, list) and len(p) == 3 and all(isinstance(v, (int, float)) for v in p) for p in path))


def check_workshop_spec(spec: dict[str, Any]) -> list[str]:
    """Beat problems plus checks that every beat object is defined with a drawable shape."""
    problems = check_beats(spec) + check_effects(spec) + check_overlays(spec) + check_captions(spec) \
        + check_caption_coverage(spec) + check_world(spec)
    objects = spec.get("objects")
    if not isinstance(objects, dict) or not objects:
        return problems + ["Spec has no 'objects' definitions."]
    for oid, d in objects.items():
        if not isinstance(d, dict) or d.get("shape") not in SHAPES:
            problems.append(f"object '{oid}': shape must be one of {', '.join(SHAPES)}.")
        elif d["shape"] == "tube" and not _is_path(d.get("path")):
            problems.append(f"object '{oid}': a tube needs 'path', a list of at least two [x, y, z] points.")
            continue
        if not _vec(d.get("pos")) or not _vec(d.get("size")):
            problems.append(f"object '{oid}': pos and size must be [x, y, z] numbers.")
        if not _HEX.match(str(d.get("color", ""))):
            problems.append(f"object '{oid}': color must look like #rrggbb.")
        if "rot" in d and not _vec(d["rot"]):
            problems.append(f"object '{oid}': rot must be [x, y, z] degrees.")
    for i, beat in enumerate(spec.get("beats") or [], start=1):
        obj = beat.get("object") if isinstance(beat, dict) else None
        if not isinstance(obj, dict):
            continue
        if obj.get("id") not in objects:
            problems.append(f"beat {i}: object '{obj.get('id')}' has no definition in 'objects'.")
        to = obj.get("to")
        if to is not None:
            if not isinstance(to, dict) or not set(to) <= set(CHANGEABLE):
                problems.append(f"beat {i}: 'to' may only set {', '.join(CHANGEABLE)}.")
            elif "color" in to and not _HEX.match(str(to["color"])):
                problems.append(f"beat {i}: 'to' color must look like #rrggbb.")
            elif "rot" in to and not _vec(to["rot"]):
                problems.append(f"beat {i}: 'to' rot must be [x, y, z] degrees.")
            elif "orbit" in to and not (isinstance(to["orbit"], dict) and _vec(to["orbit"].get("center"))
                                        and isinstance(to["orbit"].get("degrees"), (int, float)) and "pos" not in to):
                problems.append(f"beat {i}: 'to' orbit needs center [x, y, z] and degrees, and cannot be combined with pos.")
    framing = spec.get("framing")
    if isinstance(framing, dict) and framing.get("whole") is True:
        pass  # whole-machine view: a fixed front camera that holds every part in frame; no other tuning needed
    elif framing is not None:
        fa, ds = (framing.get("frame_all", 0.5), framing.get("distance_scale", 1.0)) if isinstance(framing, dict) else (None, None)
        if not (isinstance(fa, (int, float)) and 0 <= fa <= 1 and isinstance(ds, (int, float)) and 0.5 <= ds <= 3):
            problems.append("framing must be {frame_all: 0-1, distance_scale: 0.5-3}.")
    return problems


def beat_timeline(beats: list[dict[str, Any]], duration: float,
                  spans: list[tuple[float, float]] | None = None) -> list[tuple[float, float]]:
    """(start, end) second for every beat. Uses real audio ``spans`` when given, else splits by word count.

    Each beat runs until the next one starts, so there is never a gap with no active beat.
    """
    if spans and len(spans) == len(beats):
        starts = [float(s) for s, _ in spans]
    else:
        weights = [max(1, len(str(b.get("phrase", "")).split())) for b in beats]
        total = float(sum(weights))
        starts, acc = [], 0.0
        for w in weights:
            starts.append(duration * acc / total)
            acc += w
    ends = starts[1:] + [float(duration)]
    return list(zip(starts, ends))


RHYTHM_SECONDS = 3.6   # whole-machine camera: one push-in and release per cycle, so no frame is held much past 2 seconds
PUSH_IN = 0.30         # how much closer the push-in gets (fraction of the wide distance)
DRIFT_SECONDS = 14.0   # slow side-to-side drift around the machine
DRIFT_DEGREES = 9.0
OPENING_MIN_SECONDS = 5.0   # whole-machine videos open with everything running for at least this long
OPENING_FADE_SECONDS = 0.8  # then the machine rewinds to outlines over this long


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _pop(p: float) -> float:
    """0 -> 1 with a gentle overshoot, like lowpoly.ease_out_back."""
    p = max(0.0, min(1.0, p))
    c1 = 0.9
    return 1 + (c1 + 1) * (p - 1) ** 3 + c1 * (p - 1) ** 2


def _lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def _mix_hex(a: str, b: str, k: float) -> str:
    ca, cb = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(_lerp(x, y, k)):02x}" for x, y in zip(ca, cb))


def _orbit(pos: list[float], center: list[float], degrees: float) -> list[float]:
    """Rotate ``pos`` about the vertical axis through ``center``. Positive degrees swing the object toward +z."""
    a = math.radians(degrees)
    dx, dz = pos[0] - center[0], pos[2] - center[2]
    return [center[0] + dx * math.cos(a) + dz * math.sin(a), pos[1], center[2] - dx * math.sin(a) + dz * math.cos(a)]


def _shot_after(move: str, prev: tuple[float, float, float], world: str = "workshop") -> tuple[float, float, float]:
    """Resting camera shot (azimuth, distance, height) at the END of a beat's camera move."""
    az, dist, h = prev
    shot = {"hold": prev, "follow": prev,
            "dolly": (az + 10.0, dist * 0.9, h),
            "orbit": (az + 35.0, dist, h),
            "push_in": (az, dist * 0.68, h * 0.8),
            "pull_back": (az, dist * 1.45, h * 1.25)}.get(move, prev)
    # Keep the camera inside the world (the workshop has walls behind and to the left) and not absurdly close or far.
    return clamp_shot(world, shot)


def _object_at(defn: dict[str, Any], events: list[tuple[float, float, dict[str, Any]]], t: float) -> dict[str, Any] | None:
    """State of one object at time t from its add/change/remove events (start, end, event). None if absent."""
    state = {"pos": list(defn["pos"]), "size": list(defn["size"]), "color": defn["color"],
             "spin": float(defn.get("spin", 0.0)), "opacity": float(defn.get("opacity", 1.0)), "rot": [float(v) for v in defn.get("rot", [0, 0, 0])]}
    present, added_at, removed_at = False, 0.0, None
    for start, end, ev in events:
        if start > t:
            break
        action = ev["action"]
        if action == "add":
            present, added_at, removed_at = True, start, None
        elif action == "remove":
            removed_at = start
        k = _ease((t - start) / max(1e-6, (end - start) * CHANGE_FRACTION))
        for key, target in (ev.get("to") or {}).items():
            if key == "orbit":  # exact circle about the centre, so the distance to it never changes
                state["pos"] = _orbit(state["pos"], target["center"], float(target["degrees"]) * k)
                continue
            cur = state[key]
            if key in ("pos", "size", "rot"):
                state[key] = [_lerp(a, b, k) for a, b in zip(cur, target)]
            elif key == "color":
                state[key] = _mix_hex(cur, target, k)
            else:
                state[key] = _lerp(float(cur), float(target), k)
            # Later events start from where this one ended, so changes accumulate.
            if k >= 1.0:
                state[key] = target if key in ("color",) else ([float(v) for v in target] if key in ("pos", "size", "rot") else float(target))
    if not present:
        return None
    scale = _pop((t - added_at) / POP_SECONDS)
    if removed_at is not None:
        scale *= 1.0 - _ease((t - removed_at) / POP_SECONDS)
        if scale <= 0.001:
            return None
    state["scale"] = max(0.0, scale)
    return state


def scene_state(spec: dict[str, Any], t: float, duration: float,
                spans: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    """Everything the renderer needs at second ``t``: live objects, camera pose, active beat and its progress."""
    beats = spec["beats"]
    times = beat_timeline(beats, duration, spans)
    t = max(0.0, min(float(duration), t))
    active = max((i for i, (s, _) in enumerate(times) if s <= t), default=0)
    start, end = times[active]
    local = max(0.0, min(1.0, (t - start) / max(1e-6, end - start)))

    events: dict[str, list[tuple[float, float, dict[str, Any]]]] = {}
    for (s, e), beat in zip(times, beats):
        ev = beat["object"]
        events.setdefault(ev["id"], []).append((s, e, ev))

    objects = []
    whole = isinstance(spec.get("framing"), dict) and spec["framing"].get("whole") is True
    for oid, defn in spec["objects"].items():
        st = _object_at(defn, events.get(oid, []), t)
        if st is None and whole:
            # Whole-machine view: a part the story never adds is simply part of the machine (solid from the start); a part
            # still waiting for its sentence shows as a faint outline, so the whole process is on screen from the first second.
            st = _object_at({**defn, "opacity": 1.0 if oid not in events else 0.14}, [(0.0, 0.0, {"action": "add"})], 1e6)
        if st is not None:
            objects.append({"id": oid, "shape": defn["shape"], "rot": list(defn.get("rot", [0, 0, 0])),
                            "cutaway": bool(defn.get("cutaway", False)),
                            **{k: defn[k] for k in ("path", "radius", "turns") if k in defn}, **st})

    # Camera: one continuous path. It eases from the previous shot to this beat's shot while keeping its target
    # on the focused object, so cuts are never needed.
    focus_by_beat: list[list[float]] = []
    shots: list[tuple[float, float, float]] = []
    world = world_of(spec)
    opening = WORLDS[world]["default_shot"]
    prev_shot = opening
    for i, (s, e) in enumerate(times):
        oid = beats[i]["object"]["id"]
        defn = spec["objects"][oid]
        state_end = _object_at(defn, events.get(oid, []), min(e, duration)) or {"pos": defn["pos"]}
        focus_by_beat.append(list(state_end["pos"]))
        prev_shot = _shot_after(beats[i].get("camera", "hold"), prev_shot, world)
        shots.append(prev_shot)
    cur_shot = shots[active]
    before_shot = shots[active - 1] if active > 0 else opening
    before_focus = focus_by_beat[active - 1] if active > 0 else focus_by_beat[0]
    k = _ease(local / CAMERA_FRACTION)
    focus = [_lerp(a, b, k) for a, b in zip(before_focus, focus_by_beat[active])]
    az, dist, height = (_lerp(a, b, k) for a, b in zip(before_shot, cur_shot))
    # Frame the whole assembly, not just the focused object: aim between the focus and the weighted centre of
    # everything on stage, and back off by how far the objects spread. Weights follow each object's pop-in
    # scale, so the framing stays continuous when something is added.
    framing = spec.get("framing") or {}  # optional per-topic tuning: {"frame_all": 0..1, "distance_scale": > 0}
    if whole:
        lo, hi = _extent(spec["objects"])
        focus = [(a + b) / 2 for a, b in zip(lo, hi)]
        half_tan = math.tan(math.radians(38) / 2)
        dist = max((hi[1] - lo[1]) / 2 / half_tan, (hi[0] - lo[0]) / 2 / (half_tan * 9 / 16)) * 1.12 + (hi[2] - lo[2]) / 2
        effects = effect_states(spec, times, t)
        # Open with the action: for the hook the finished machine is already running; then it rewinds to outlines and is
        # explained part by part ("start with action, work backwards"), so the first frame is never an empty box.
        hook_end = max(OPENING_MIN_SECONDS, times[1][0]) if len(times) > 1 else OPENING_MIN_SECONDS
        run = 1.0 - _ease((t - hook_end) / OPENING_FADE_SECONDS)
        if run > 0.001:
            by_id = {o["id"]: o for o in objects}
            for oid, defn in spec["objects"].items():
                full = _object_at({**defn, "opacity": float(defn.get("opacity", 1.0))}, [(0.0, 0.0, {"action": "add"})], 1e6)
                cur = by_id.get(oid)
                if cur is None:
                    objects.append({"id": oid, "shape": defn["shape"], "rot": list(defn.get("rot", [0, 0, 0])),
                                    "cutaway": bool(defn.get("cutaway", False)),
                                    **{k: defn[k] for k in ("path", "radius", "turns") if k in defn}, **full})
                    cur = objects[-1]
                cur["opacity"] = _lerp(cur["opacity"], full["opacity"], run)
                cur["scale"] = _lerp(cur["scale"], 1.0, run)
            live = {e["id"]: e for e in effects}
            for eid, defn in (spec.get("effects") or {}).items():
                if eid in live:
                    live[eid]["intensity"] = max(live[eid]["intensity"], run)
                else:
                    effects.append({"id": eid, **defn, "intensity": run})
        # The picture never holds still: a slow drift around the machine, and every RHYTHM_SECONDS a push-in on the part being
        # explained that eases back out, so the frame visibly changes at least every couple of seconds. During the opening
        # action the push is gentler, so the whole running machine stays readable.
        swing = 0.5 - 0.5 * math.cos(2 * math.pi * t / RHYTHM_SECONDS)
        swing *= 0.55 if run > 0.5 else 1.0
        target = focus_by_beat[active]
        look = [_lerp(focus[i], target[i], 0.75 * swing) for i in range(3)]
        d = dist * (1.0 - PUSH_IN * swing)
        az = math.radians(DRIFT_DEGREES * math.sin(2 * math.pi * t / DRIFT_SECONDS))
        return {"t": t, "world": world, "beat": active, "beat_progress": local, "phrase": beats[active].get("phrase", ""),
                "objects": objects, "effects": effects, "overlays": overlay_states(spec, times, t),
                "caption": caption_state(spec, times, t),
                "camera": {"pos": [look[0] + d * math.sin(az), look[1], look[2] + d * math.cos(az)], "look": look, "fov": 38}}
    weights = [min(1.0, o["scale"]) for o in objects]
    total_w = sum(weights)
    if total_w > 0:
        centre = [sum(w * o["pos"][i] for w, o in zip(weights, objects)) / total_w for i in range(3)]
        focus = [_lerp(focus[i], centre[i], framing.get("frame_all", FRAME_ALL)) for i in range(3)]
        spread = max(w * math.dist(o["pos"], focus) for w, o in zip(weights, objects))
        dist += SPREAD_BACKOFF * spread
    dist *= framing.get("distance_scale", 1.0)
    rad = math.radians(az)
    cam_pos = [focus[0] + dist * math.sin(rad), focus[1] + height, focus[2] + dist * math.cos(rad)]
    return {"t": t, "world": world, "beat": active, "beat_progress": local, "phrase": beats[active].get("phrase", ""),
            "objects": objects, "effects": effect_states(spec, times, t), "overlays": overlay_states(spec, times, t),
            "caption": caption_state(spec, times, t),
            "camera": {"pos": cam_pos, "look": focus, "fov": 38}}


def _extent(objects: dict[str, Any]) -> tuple[list[float], list[float]]:
    """Corners of the box that holds every part (including ones not yet on stage): what the whole-machine camera frames."""
    pts: list[list[float]] = []
    for o in objects.values():
        if o["shape"] == "tube":
            r = float(o.get("radius", 0.25))
            pts += [[o["pos"][i] + p[i] + d * r for i in range(3)] for p in o["path"] for d in (-1, 1)]
        else:
            h = [v / 2 for v in o["size"]]
            pts += [[o["pos"][i] + d * h[i] for i in range(3)] for d in (-1, 1)]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def beat_spans(spec: dict[str, Any], sentence_spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Beat (start, end) seconds from the real per-sentence narration timing.

    Each beat's phrase is located in the narration, and its start is placed proportionally by word position
    inside the sentence being spoken. A beat lasts until the next one starts, so a caption stays up through the
    pause after its sentence.
    """
    sentences = [p for p in re.split(r"(?<=[.!?])\s+", str(spec["narration"]).strip()) if p.strip()]
    if len(sentences) != len(sentence_spans):
        raise ValueError(f"Narration has {len(sentences)} sentences but {len(sentence_spans)} timing spans were given.")
    counts = [len(_tokens(x)) for x in sentences]
    bounds = [sum(counts[:i]) for i in range(len(counts) + 1)]
    words = [w for x in sentences for w in _tokens(x)]
    starts, cursor = [], 0
    for i, beat in enumerate(spec["beats"], start=1):
        phrase = _tokens(str(beat.get("phrase", "")))
        at = next((j for j in range(cursor, len(words) - len(phrase) + 1) if words[j:j + len(phrase)] == phrase), None)
        if at is None:
            raise ValueError(f"beat {i}: phrase '{beat.get('phrase')}' was not found in the narration after the previous beat.")
        sent = max(k for k in range(len(counts)) if bounds[k] <= at)
        s0, e0 = sentence_spans[sent]
        starts.append(s0 + (at - bounds[sent]) / max(1, counts[sent]) * (e0 - s0))
        cursor = at + len(phrase)
    ends = starts[1:] + [sentence_spans[-1][1]]
    return list(zip(starts, ends))


def _tokens(text: str) -> list[str]:
    return [w for w in (re.sub(r"[^\w'’°%]", "", x.casefold()) for x in text.split()) if w]
