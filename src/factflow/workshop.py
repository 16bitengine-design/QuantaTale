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

SHAPES = ("box", "cylinder", "sphere", "cone", "ring", "globe", "capsule", "torus", "bean", "tube", "coil", "shell", "prop")  # prop: a small recognisable thing (see PROP_KINDS); shell: a box without its front face, so the inside shows  # globe: low-poly planet with a visible axis rod
PROP_KINDS = ("apple", "milk", "bottle", "jar", "cheese", "eggs", "mug", "person", "tree", "toycar")  # built from low-poly pieces in the page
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
        elif d["shape"] == "prop" and d.get("kind") not in PROP_KINDS:
            problems.append(f"object '{oid}': a prop needs 'kind', one of {', '.join(PROP_KINDS)}.")
            continue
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


CAPTION_RESERVE = 0.26  # top fraction of the frame kept clear for captions
HOOK_SECONDS = 4.0     # the finished machine runs for at least this long at the start, before the build-up
COLLAPSE_SECONDS = 0.8 # then it falls back to its first part over this long
REVEAL_SECONDS = 2.4   # the opening pull-back from the action to the whole machine
REVEAL_PUSH = 0.38
SHOT_SECONDS = 3.2     # whole-machine camera: a new set-up at least this often, so no frame is held much past 2 seconds
PUSH_WITHIN_SHOT = 0.07  # each shot also creeps in a little, so the picture is never frozen between cuts
# (name, distance as a fraction of the whole-machine distance, azimuth deg, elevation deg, how far the aim moves to the part being explained)
SHOT_CYCLE = (("wide", 1.0, -18.0, 7.0, 0.10), ("close", 0.55, 17.0, 5.0, 1.0), ("wide", 1.0, 22.0, 13.0, 0.12),
              ("detail", 0.34, -27.0, 2.0, 1.0), ("wide_high", 1.04, -8.0, 24.0, 0.15), ("close", 0.50, -21.0, 8.0, 1.0),
              ("detail", 0.36, 28.0, 4.0, 1.0), ("wide", 1.0, 13.0, 5.0, 0.10))


def _segment(times: list[tuple[float, float]], t: float) -> tuple[int, float, int]:
    """The shot we are in at ``t``: (running shot number, progress 0-1 through the shot, beat it belongs to)."""
    count = 0
    for b, (s, e) in enumerate(times):
        n = max(1, round((e - s) / SHOT_SECONDS))
        if t < e or b == len(times) - 1:
            k = min(n - 1, int(max(0.0, t - s) / max(1e-6, (e - s) / n)))
            a, z = s + (e - s) * k / n, s + (e - s) * (k + 1) / n
            return count + k, max(0.0, min(1.0, (t - a) / max(1e-6, z - a))), b
        count += n
    return 0, 0.0, 0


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
    # Whole-machine view, opening: for the hook (the first seconds) the finished machine is already running, then it falls back to
    # its first part and is built up part by part as each is explained ("start with action, work backwards"). Parts the story
    # never names are simply part of the machine and stay. ``run`` is 1 during the hook and eases to 0 as the build-up begins.
    hook_end = max(HOOK_SECONDS, times[1][0]) if len(times) > 1 else HOOK_SECONDS
    run = (1.0 - _ease((t - hook_end) / COLLAPSE_SECONDS)) if whole else 0.0
    for oid, defn in spec["objects"].items():
        st = _object_at(defn, events.get(oid, []), t)
        if whole:
            full = _object_at(defn, [(-1e6, -1e6 + 1, {"action": "add"})], 1e6)
            if st is None and oid not in events:
                st = full  # never narrated: part of the machine from the start
            if run > 0.001:
                st = {**full, "scale": 0.0, "opacity": 0.0} if st is None else st
                st = {**st, "scale": _lerp(st["scale"], full["scale"], run), "opacity": _lerp(st["opacity"], full["opacity"], run)}
        if st is not None:
            objects.append({"id": oid, "shape": defn["shape"], "rot": list(defn.get("rot", [0, 0, 0])),
                            "cutaway": bool(defn.get("cutaway", False)),
                            **{k: defn[k] for k in ("path", "radius", "turns", "anim", "kind") if k in defn}, **st})
    if whole:
        from .physics import apply_thermal
        apply_thermal(spec.get("physics"), objects, t, duration, {oid: evs[0][0] for oid, evs in events.items()})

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
        usable = 1.0 - CAPTION_RESERVE - 0.07  # captions take the top of the frame; the machine lives below them
        dist = max((hi[1] - lo[1]) / 2 / half_tan / usable, (hi[0] - lo[0]) / 2 / (half_tan * 9 / 16)) * 1.08 + (hi[2] - lo[2]) / 2
        # Ambient motion (heat rising, air sinking) runs all the time; flows, glows and bursts follow their beats, except that
        # during the hook everything runs. A part's flow therefore starts when the part is built.
        timed = {e["id"]: e for e in effect_states(spec, times, t)}
        effects = []
        for eid, defn in (spec.get("effects") or {}).items():
            level = 1.0 if defn.get("always") else max(timed[eid]["intensity"] if eid in timed else 0.0, run)
            if level > 0.001:
                effects.append({"id": eid, **defn, "intensity": level})
        # Coverage: the camera CUTS between shots instead of drifting. Every beat is split into pieces of about SHOT_SECONDS and each
        # piece is a new set-up from SHOT_CYCLE (wide, close on the part being explained, low detail, high angle ...), with a small
        # push-in inside the piece so the picture never holds still. The first seconds start tight on the action and pull back.
        timed = {e["id"]: e for e in effect_states(spec, times, t)}
        effects = []
        for eid, defn in (spec.get("effects") or {}).items():
            level = 1.0 if defn.get("always") else max(timed[eid]["intensity"] if eid in timed else 0.0, run)
            if level > 0.001:
                effects.append({"id": eid, **defn, "intensity": level})
        idx, piece, seg_beat = _segment(times, t)
        _kind, factor, az_deg, el_deg, mix = SHOT_CYCLE[idx % len(SHOT_CYCLE)]
        focus_id = beats[seg_beat]["object"]["id"]
        fdef = spec["objects"][focus_id]
        if t < hook_end or fdef["shape"] == "shell":
            factor, mix = max(factor, 1.0), min(mix, 0.12)  # the opening and big housings are always shown whole
        lo_p, hi_p = _extent({focus_id: fdef})
        part_size = max(hi_p[i] - lo_p[i] for i in range(3))
        target = focus_by_beat[seg_beat]
        look = [_lerp(focus[i], target[i], mix) for i in range(3)]
        reveal = 1.0 - _ease(t / REVEAL_SECONDS)
        hero = next((o["pos"] for o in objects if o["shape"] == "tube"), focus_by_beat[0])
        look = [_lerp(look[i], hero[i], 0.6 * reveal) for i in range(3)]
        d = min(dist, max(dist * factor, 1.15 * part_size / (2 * half_tan * usable)))  # close shots still fit the part
        d *= (1.0 - REVEAL_PUSH * reveal) * (1.0 - PUSH_WITHIN_SHOT * _ease(piece))
        az = math.radians(az_deg + (4.0 if idx % 2 else -4.0) * (piece - 0.5))
        el = math.radians(el_deg)
        lift = CAPTION_RESERVE * d * half_tan  # raise the aim so the picture sits below the caption area
        focus_id = beats[active]["object"]["id"]  # a soft glow marks the part being talked about
        fo = next((o for o in objects if o["id"] == focus_id), None)
        if fo is not None and fo["shape"] != "shell":
            if fo["shape"] == "tube":
                pts = [[fo["pos"][i] + q[i] for i in range(3)] for q in fo["path"]]
                c = [sum(q[i] for q in pts) / len(pts) for i in range(3)]
                r = max(max(q[i] for q in pts) - min(q[i] for q in pts) for i in range(3)) / 2 + 0.4
            else:
                c, r = list(fo["pos"]), max(fo["size"]) * 0.75
            effects.append({"id": "focus", "kind": "glow", "pos": c, "radius": min(r, 3.0), "color": "#ffd166", "pulse": 1.1, "intensity": 0.9, "soft": True})
        return {"t": t, "world": world, "beat": active, "beat_progress": local, "phrase": beats[active].get("phrase", ""),
                "backdrop": spec.get("backdrop"), "objects": objects, "effects": effects, "overlays": overlay_states(spec, times, t),
                "caption": caption_state(spec, times, t),
                "camera": {"pos": [look[0] + d * math.sin(az) * math.cos(el), look[1] + lift + d * math.sin(el), look[2] + d * math.cos(az) * math.cos(el)],
                           "look": [look[0], look[1] + lift, look[2]], "fov": 38}}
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


def check_motion(spec: dict[str, Any], duration: float, max_still: float = 2.0, step: float = 0.5) -> list[str]:
    """Quality gate: no stretch longer than ``max_still`` seconds where the picture does not visibly change.

    Compares the camera pose, every object's pose and colour, and which effects run, every ``step`` seconds.
    """
    def signature(t: float) -> list[float]:
        st = scene_state(spec, t, duration)
        sig = [*st["camera"]["pos"], *st["camera"]["look"]]
        for o in st["objects"]:
            sig += [*o["pos"], *o["size"], o["opacity"], o["scale"], int(o["color"].lstrip("#"), 16) / 1e6]
        return sig + [e["intensity"] for e in st["effects"]]

    problems, last, still_since, t = [], None, 0.0, 0.0
    while t <= duration:
        sig = signature(t)
        if last is not None and max(abs(a - b) for a, b in zip(sig, last)) > 0.02:
            still_since = t
        elif t - still_since > max_still + 1e-9:
            problems.append(f"the picture is unchanged for more than {max_still:g} s starting at {still_since:.1f} s.")
            still_since = t
        last, t = sig, t + step
    return problems


def check_build_pace(spec: dict[str, Any], duration: float, max_gap: float = 20.0) -> list[str]:
    """Quality gate: the build-up must add or change a part regularly; a long stretch with nothing new is dull."""
    times = beat_timeline(spec["beats"], duration)
    moments = [s for (s, _), b in zip(times, spec["beats"]) if b["object"]["action"] in ("add", "change")]
    problems = []
    for a, b in zip(moments, moments[1:]):  # the closing stretch (payoff, callback, call to action) is not a build-up
        if b - a > max_gap:
            problems.append(f"nothing is added or changed for {b - a:.0f} s starting at {a:.0f} s; show a new part at least every {max_gap:g} s.")
    return problems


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
