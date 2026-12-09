"""Visual-planning stage (pipeline stage 7): ladder script -> a complete workshop spec.

The script stage gives the words, roles and sources. A script also carries a ``visuals`` block with the objects the
story uses, and each sentence may say what it ``show``s (``{"id", "action", "to"}``) and which ``camera`` move it wants.
This stage turns those into beats with objects, camera moves and a world, deterministically, so the same script always
gives the same spec and every topic follows the reference-video method (docs/reference-videos.md).

Rules it applies:

* One persistent world per video: ``visuals.world`` or, if absent, the world whose keywords best match the script.
* The hook adds the first object (unless it says otherwise); each "So ..." fix must add or change something, because
  every problem has to be answered by a visible change.
* A sentence's first beat carries its ``show``; the rest of its beats hold the same object so captions never
  interrupt the scene. Camera defaults follow the role (hold on problems, push in on fixes and names, pull back on
  the payoff) and a sentence's ``camera`` overrides it.
* Tags come from "That's the X." sentences (script stage). Number overlays are never invented: write one in
  ``visuals.overlays`` (sentence index -> overlay) with its source, or leave it out.
"""
from __future__ import annotations

import math

import re
from typing import Any

from factflow.physics import apply_physics
from factflow.post_metadata import post_fields
from factflow.video_render import WORKSHOP_PROFILE
from factflow.script_ladder import check_script, compile_script, narration_text, skeleton_spec
from factflow.workshop import check_workshop_spec
from factflow.workshop_models import MODELS, model_names, model_visuals
from factflow.workshop_worlds import suggest_world, world_names

DEFAULT_CAMERA = {"hook": "hold", "problem": "hold", "fix": "push_in", "name": "push_in", "more": "hold",
                  "payoff": "pull_back", "callback": "pull_back", "responsibility": "hold", "cta": "hold"}
DEFAULT_THEME = {"accent": "#e07a3f"}


def _show_problems(script: dict[str, Any], sentences: list[dict[str, Any]], objects: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for index, sentence in enumerate(sentences):
        show = sentence.get("show")
        where = f"sentence {index + 1} ('{sentence['say'][:30]}')"
        if show is None:
            if sentence["role"] == "fix":
                problems.append(f"{where}: a fix must 'show' an object being added or changed.")
            continue
        if not isinstance(show, dict) or show.get("id") not in objects:
            problems.append(f"{where}: 'show' needs an 'id' that is defined in visuals.objects.")
        elif sentence["role"] == "fix" and show.get("action", "change") not in ("add", "change"):
            problems.append(f"{where}: a fix must add or change an object, not '{show.get('action')}'.")
    return problems


def _post_fields(script: dict[str, Any]) -> dict[str, Any]:
    hook = script.get("hook")
    summary = hook.get("say", "") if isinstance(hook, dict) else str(hook or "")
    sources: list[tuple[str, str]] = []
    for claim in (script.get("claims") or {}).values():
        pair = (str(claim.get("publisher", "")), str(claim.get("source", "")))
        if pair[1] and pair not in sources:
            sources.append(pair)
    return post_fields(str(script.get("title", "")), summary, sources)


_FIGURE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+\.\d+|\d{2,})(%?)(?![\w.]*\d)")
from factflow.workshop_labels import MAX_LABEL_CHARS

STAGE_BACKDROP = {"top": "#4fb3e0", "bottom": "#fde3b0", "left": "#ffc58a", "right": "#9fe0ff"}  # warm and cool light for models with no backdrop of their own
MAX_FIGURES = 4
MAX_FLOWS = 8  # keeps software-WebGL render time bounded
_TRAILING = {"the", "a", "an", "of", "to", "in", "on", "at", "for", "and", "or", "across", "per", "with", "by", "from", "is", "are", "that", "it"}


def figure_overlays(script: dict[str, Any], sentences: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Number chips from sourced figures: a sentence with a claim and a number (grounding already proved the number is in the
    quote) gets a ``figure`` overlay on its first beat, like the references' "27,572 WIRES PER CABLE". Years are not figures."""
    claims = script.get("claims") or {}
    out: dict[str, dict[str, Any]] = {}
    for si, sentence in enumerate(sentences):
        if len(out) >= MAX_FIGURES or sentence["role"] in ("name", "hook", "callback", "cta", "responsibility"):
            continue
        cid = next((c for c in sentence["claims"] if c in claims), None)
        match = _FIGURE.search(sentence["say"]) if cid else None
        source = str((claims.get(cid) or {}).get("source", "")) if cid else ""
        if not match or not source.startswith("https://"):
            continue
        number = match.group(1) + match.group(2)
        if re.fullmatch(r"(?:1[5-9]|20)\d\d", match.group(1)):
            continue
        words = re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*", sentence["say"][match.end():])[:3]  # keep hyphenated words whole
        while words and words[-1].lower() in _TRAILING:
            words.pop()
        while len(words) > 1 and len(" ".join(words)) > MAX_LABEL_CHARS:
            words.pop(0)  # too long for the chip: drop leading modifiers, keep the noun the number counts
        unit = " ".join(words)
        out[str(si)] = {"kind": "figure", "number": number, "unit": unit.upper(), "text": f"{number} {unit.upper()}".strip(), "source": source}
    return out


def _expand_poses(sentences: list[dict[str, Any]], model: str | None) -> list[str]:
    """A fix may move a part to a named pose of its model (``{"id": "ship", "action": "change", "to": "raised"}``); the pose
    becomes the plain ``to`` the renderer understands. A pose the model does not define is a problem, never a guess."""
    problems: list[str] = []
    parts = MODELS[model]["parts"] if model in MODELS else {}
    for index, sentence in enumerate(sentences):
        show = sentence.get("show")
        if isinstance(show, dict) and isinstance(show.get("to"), str):
            pose = (parts.get(show.get("id"), {}).get("poses") or {}).get(show["to"])
            if pose is None:
                known = ", ".join(sorted((parts.get(show.get("id"), {}).get("poses") or {}))) or "none"
                problems.append(f"sentence {index + 1}: part '{show.get('id')}' has no pose '{show['to']}' (poses: {known}).")
            else:
                sentence["show"] = {**show, "to": dict(pose)}
    return problems


def _lighter(colour: str) -> str:
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02x}{:02x}{:02x}".format(*(min(255, int(v + (255 - v) * 0.45)) for v in (r, g, b)))


def flow_effect(obj: dict[str, Any]) -> dict[str, Any]:
    """The simulation of a pipe, vessel or wire: dots travelling along its path, so what the story says moves is seen moving."""
    cx, cy, cz = obj["pos"]
    lift = float(obj.get("radius", 0.25)) + 0.12  # dots ride on the pipe's front surface; inside it they would be hidden
    if obj.get("shape") == "coil":  # follow the winding: the same helix the renderer draws
        sx, sy, sz = obj["size"]
        turns = int(obj.get("turns") or 5)
        n = turns * 12
        raw = [[0.5 * sx * math.cos(i / 12 * 2 * math.pi), sy * (i / n - 0.5), 0.5 * sz * math.sin(i / 12 * 2 * math.pi)]
               for i in range(n + 1)]
        lift, count = 0.35, 22
    else:
        raw, count = obj["path"], 14
    path = [[round(cx + p[0], 3), round(cy + p[1], 3), round(cz + p[2] + lift, 3)] for p in raw]
    fx = {"kind": "flow", "path": path, "count": count, "color": _lighter(obj["color"]), "speed": float(obj.get("flow_speed", 0.8))}
    colours = obj.get("flow")  # {"from": "#rrggbb", "to": "#rrggbb"}: the dots change colour along the path, e.g. hot red to cold blue
    if isinstance(colours, dict) and colours.get("from") and colours.get("to"):
        fx["color"], fx["color_end"] = colours["from"], colours["to"]
    return fx


def _add_event(beat: dict[str, Any], event: dict[str, Any]) -> None:
    cur = beat.get("effect")
    beat["effect"] = [*(cur if isinstance(cur, list) else [cur] if cur else []), event]


def _add_cues(spec: dict[str, Any], sentences: list[dict[str, Any]], cues: list[dict[str, Any]], effects: dict[str, Any]) -> None:
    """Narration-matched actions: a model lists cues ``{id, match, effect}``; while a sentence matching ``match`` is spoken the
    effect runs (heat leaking in, gas squeezed, valve burst, bubbles forming...), so what is said is what is shown."""
    first_beat: dict[int, int] = {}
    for i, b in enumerate(spec["beats"]):
        first_beat.setdefault(b["sentence"], i)
    for cue in cues:
        rx = re.compile(cue["match"], re.I)
        hits = {si for si, sent in enumerate(sentences) if rx.search(sent.get("say", "")) and si in first_beat}
        if not hits:
            continue
        effects[cue["id"]] = dict(cue["effect"])
        for si in sorted(hits):
            _add_event(spec["beats"][first_beat[si]], {"id": cue["id"], "action": "start"})
            if si + 1 in first_beat and si + 1 not in hits:
                _add_event(spec["beats"][first_beat[si + 1]], {"id": cue["id"], "action": "stop"})


def _flows(obj: dict[str, Any]) -> bool:
    """Pipes always carry a flow; coils do when the model gives them flow colours."""
    return obj.get("shape") == "tube" or (obj.get("shape") == "coil" and bool(obj.get("flow")))


def plan_visuals(script: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """``(spec, problems)``. The spec is only usable when ``problems`` is empty."""
    checked = check_script(script)
    if checked["errors"]:
        return {}, [f"script: {e}" for e in checked["errors"]]
    visuals = script.get("visuals") if isinstance(script.get("visuals"), dict) else {}
    if visuals.get("model"):
        if visuals["model"] not in MODELS:
            return {}, [f"visuals.model must be one of {', '.join(model_names())}, got '{visuals['model']}'."]
        base = model_visuals(visuals["model"])
        apply_physics(MODELS[visuals["model"]].get("physics", ""), base["objects"])  # real behaviour decides the flow colours and speeds
        visuals = {**base, **{k: v for k, v in visuals.items() if v}, "objects": {**base["objects"], **(visuals.get("objects") or {})}}  # explicit keys win; the model's parts stay
    objects = visuals.get("objects")
    if not isinstance(objects, dict) or not objects:
        return {}, ["script has no 'visuals.objects': name the things the story shows (shape, pos, size, color)."]
    sentences = compile_script(script)
    problems = _show_problems(script, sentences, objects)
    problems += _expand_poses(sentences, visuals.get("model"))
    world = visuals.get("world") or suggest_world(narration_text(script) + " " + str(script.get("title", "")))
    if world not in world_names():
        problems.append(f"visuals.world must be one of {', '.join(world_names())}, got '{world}'.")
    if problems:
        return {}, problems

    spec = skeleton_spec(script)
    live: set[str] = set()
    focus: str | None = None
    overlays = {**figure_overlays(script, sentences), **(visuals.get("overlays") or {})}  # a chip written by hand wins over an automatic one
    effects: dict[str, Any] = {}
    seen_sentence = -1
    for beat in spec["beats"]:
        si = beat["sentence"]
        sentence = sentences[si]
        first = si != seen_sentence
        seen_sentence = si
        if first:
            show = sentence.get("show")
            if show is None and not live:  # the story starts by putting its first object in the world
                show = {"id": next(iter(objects)), "action": "add"}
            if show is not None:
                action = show.get("action") or ("hold" if show["id"] in live else "add")
                if action == "add" and show["id"] in live:
                    action = "change"
                elif action in ("change", "hold") and show["id"] not in live:
                    action = "add"  # an object cannot change before it exists: its first appearance is its addition
                focus = show["id"]
                obj: dict[str, Any] = {"id": focus, "action": action}
                if show.get("to"):
                    obj["to"] = show["to"]
                live.add(focus)
            else:
                obj = {"id": focus, "action": "hold"}
            beat["camera"] = sentence.get("camera") or DEFAULT_CAMERA.get(sentence["role"], "hold")
            shown = objects.get(focus) or {}
            if _flows(shown) and action == "add" and f"flow_{focus}" not in effects and len(effects) < MAX_FLOWS:
                effects[f"flow_{focus}"] = flow_effect(shown)  # simulation: the pipe starts carrying its flow the moment it appears
                beat["effect"] = {"id": f"flow_{focus}", "action": "start"}
            if str(si) in overlays:
                beat["overlay"] = overlays[str(si)]
        else:
            obj = {"id": focus, "action": "hold"}
            beat["camera"] = "hold"
        beat["object"] = obj
    shown_ids = {b["object"]["id"] for b in spec["beats"]}
    for pid, o in objects.items():  # a pipe the story never adds is still part of the machine: it carries its flow from the start
        if pid not in shown_ids and _flows(o) and f"flow_{pid}" not in effects and len(effects) < MAX_FLOWS and spec["beats"]:
            effects[f"flow_{pid}"] = flow_effect(o)
            first = spec["beats"][0]
            ev = first.get("effect")
            first["effect"] = [*(ev if isinstance(ev, list) else [ev] if ev else []), {"id": f"flow_{pid}", "action": "start"}]
    model_def = MODELS.get(visuals.get("model"), {})
    for aid, adef in (model_def.get("ambient") or {}).items():  # real secondary motion, e.g. heat rising
        effects[aid] = dict(adef)
    _add_cues(spec, sentences, model_def.get("cues") or [], effects)  # what the words say happens is what the picture does
    spec.update(world=world, physics=model_def.get("physics"), objects=objects, theme=visuals.get("theme") or DEFAULT_THEME, visual_profile=WORKSHOP_PROFILE,
                voice=script.get("voice", "af_heart"), publishing_enabled=False, editorial_approved=False,
                editorial_status="preview_sample_for_quality_review")
    if effects:
        spec["effects"] = effects
    backdrop = model_def.get("backdrop") or STAGE_BACKDROP if world == "stage" else model_def.get("backdrop")
    if backdrop:
        spec["backdrop"] = dict(backdrop)
    spec["framing"] = {"whole": True}  # every topic: the whole machine in view, running from the first frame (docs/any-topic.md)
    spec.update(_post_fields(script))
    return spec, check_workshop_spec(spec)
