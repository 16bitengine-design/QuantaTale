"""Automatic script writer: a language model turns fetched source passages into a ladder script with a ``visuals`` block.

Output follows the reference-video formula (docs/reference-videos.md, docs/script-stage.md): a hook, "But ..." problems
each answered by a "So ..." fix that visibly changes the scene, "That's the X." names, a payoff, a callback and one
call to action. Everything the model writes then passes the same gates as every other topic before it is accepted:

1. the ladder script checks (``check_script``) and the visual plan (``plan_visuals``) must succeed;
2. every factual sentence is tied to a verbatim quote from a fetched page, and numbers must appear in that quote
   (``check_grounding``); the hook, callback, call to action and responsibility line are framing and need no quote;
3. a second model pass confirms each quoted sentence is supported and nothing conflicts (``check_entailment``).

The model gets up to two chances to repair what the gates found; each repair sees its previous draft and the failures grouped by kind. These gates are automated checks, not complete fact
verification; the result is a preview candidate and records that.
"""
from __future__ import annotations

import re

from typing import Any

from factflow.llm_providers import AllProvidersFailed, ProviderChain
from factflow.post_metadata import check_metadata
from factflow.ladder_structure import ANALOGY, check_length, check_structure, estimate_seconds
from factflow.script_ladder import check_script, compile_script, is_sensitive, narration_text
from factflow.topic_authoring import _norm, check_entailment, check_grounding
from factflow.visual_plan import plan_visuals
from factflow.workshop_models import MODELS, model_catalog_text, model_names
from factflow.workshop_worlds import world_names

UNSAFE_HOWTO = re.compile(
    r"\b(?:how to (?:make|build|buy|obtain|get|cook|extract|synthesi[sz]e|assemble|aim|hide|smuggle)|step[- ]by[- ]step|recipe|"
    r"you(?:'ll| will)? need (?:to buy|a license)|dos(?:e|age) of|\d+\s?(?:mg|milligrams?) )", re.I)
FRAMING_ROLES = {"hook", "callback", "cta", "responsibility"}
MAX_REPAIRS = 2

RUNG_SHAPE = (
    '{"problem":"<a But... sentence stating a real difficulty the passages describe>",'
    '"fix":{"say":"<a So... sentence stating the real answer the passages give>","show":{"id":"<a part id or key of visuals.objects>","action":"add"}},'
    '"name":"<That\'s the X. naming a real part or idea from the passages>","more":["<a short everyday comparison starting with Like>"]}')
CLAIM_SHAPE = '"claims":[{"sentence":"<exact sentence text>","quote":"<verbatim 6+ word excerpt from a passage>","source":0}]'
REPAIR_DRAFT_CHARS = 9000  # compact JSON; a cut-off draft cannot be repaired, so this stays above a full part's size
PASSAGE_BUDGET = 8000  # characters of source text per request
PASSES = ("opening", "middle", "ending")
PASS_RUNGS = {"opening": (3, 4), "middle": (3, 4), "ending": (1, 3)}  # the whole script still needs 8 rungs; a short ending just means the passages ran out

LADDER_SYSTEM = (
    "You write one part of a 2 to 3 minute educational video script in your OWN WORDS using ONLY the supplied source passages. "
    "Never copy phrases and never add facts that are not in the passages. The script is written in three parts (opening, middle, "
    "ending) and the whole script must come to 300 to 380 spoken words, so write every part at full length. Reply with JSON only. "
    "Method of the reference videos: build the thing up one problem at a time. Each problem starts with But and each fix starts with So; both "
    "are plain statements, never questions (\"But the water has nowhere to go.\", not \"But where does the water go?\"). A fix is a TRUE "
    "statement from the passages about how the thing works (\"So the water pushes up on the hull.\"), never an instruction about the "
    "picture. The picture is carried by the fix's show: it must add or change one part, and show.id must be a part id. Add a name "
    "sentence, \"That's the X.\", right after showing a part, ONLY when a passage gives that real name. After a fix or a name add one short "
    "everyday comparison as a \"more\" sentence that starts with \"Like\" (\"Like a straw sinking in a milkshake.\"); a comparison has "
    "no numbers and needs no claim. Where a passage gives a real number, state it in a fix or a \"more\" sentence so it can appear on screen. "
    "Write for the general public like a warm, curious friend: everyday words, one thought per sentence, no lecturing. EVERY sentence "
    "except the hook, callback, call to action, responsibility line and the comparisons, including every problem, fix, name and "
    "payoff, needs its own claim whose quote is copied exactly from the passage with that source index, and the claim's sentence must "
    "equal the script sentence exactly. If the passages do not support a sentence, do not write it. Do not state numbers unless the number "
    "is in the quote. Do not invent sources or quotations. "
    "THINK LIKE A MARKETER: the first sentence must make a stranger stop scrolling, so build the hook from the most surprising, most "
    "familiar everyday action the passages support, in under 12 words; make every sentence short and concrete (things you can see, "
    "not abstractions); give each fix a small surprise (something the viewer would not guess); let the payoff land as a twist on the "
    "hook; and leave the closing question genuinely open so people want to comment and share. Never exaggerate or promise what the "
    "passages do not support: curiosity comes from true, surprising facts. "
    "REAL PROJECTS: where a passage names a real, existing project that does exactly what you are explaining (for example the Panama Canal "
    "locks, the Three Gorges Dam, a named wind farm), make one rung about it with its own claim and quote, naming it exactly as the passage "
    "does, and show its part. Never name a project that no passage names. EVERYTHING you say must be drawn: every problem is understood from "
    "the picture so far, every fix shows the part it is about, and when a part must move or change (a ship rising, water filling) use its "
    "named pose: show {\"id\":\"ship\",\"action\":\"change\",\"to\":\"raised\"}. Never rely on a number or a label to carry the idea; "
    "the picture must. "
    "TOPIC MODELS: when the topic matches one of these models, set visuals.model to its name and omit world and objects; every fix's "
    "show.id must then be one of that model's part ids, and the part you show must be the part the sentence is about. Add the parts "
    "in the order the story needs them. Models:\nMODELCATALOG\n"
    "AUTO MODEL: when no model matches, never describe shapes, positions, sizes or colours: code draws the picture. List the parts you "
    "will show as visuals.parts, each {\"id\":\"lower_snake_case\",\"label\":\"what it is and does, 4 to 12 words\"}, in the order "
    "the story shows them, 6 to 12 parts, named as the passages name them; later parts may add more in a top-level \"parts\" list. The title must contain at least three meaningful keywords besides question words (\"How a microwave "
    "heats food\" has microwave, heats, food). Topics are how everyday things, machines, infrastructure and the human body work, so "
    "build the story around the mechanism step by step. For weapons, drugs, alcohol and anything dangerous, explain only how it works "
    "and what it does to the body or the world, never how to make, get, aim, use or hide it, and never doses or amounts.")

PASS_SHAPES = {
    "opening": (
        "PART 1 OF 3, the opening, about 110 to 130 words. Reply with "
        '{"title":"<a curious title>","hook":"<If you [do the simplest possible thing], you\'ve got [the basic thing].>",'
        '"visuals":{"model":"<a topic model from MODELNAMES, or omit>","parts":[<only when there is no model: {"id","label"} each>]},'
        '"rungs":[<3 or 4 rungs>],' + CLAIM_SHAPE + "}. Rung: " + RUNG_SHAPE + ". The hook is the simplest everyday version of the "
        "thing, and the first rungs add its first parts."),
    "middle": (
        "PART 2 OF 3, the middle, about 110 to 130 words. Continue the story without repeating anything. Reply with "
        '{"rungs":[<3 or 4 more rungs>],"parts":[<only new {"id","label"} parts when there is no model>],' + CLAIM_SHAPE + "}. Rung: "
        + RUNG_SHAPE + ". Each rung adds a part the story now needs; use facts from passages not yet used. Somewhere here you may "
        "include a real number in a fix."),
    "ending": (
        "PART 3 OF 3, the ending, about 90 to 110 words. Reply with "
        '{"rungs":[<1 to 3 final rungs, only as many as the unused passages support>],"payoff":["<one closing principle sentence the passages support>"],'
        '"callback":"<an unanswered question that echoes the hook in different words>","cta":"<Follow us and send this to that friend who ...>",'
        '"responsibility":"<health or safety topics only: say when to see a doctor or call a professional>",' + CLAIM_SHAPE
        + "}. Rung: " + RUNG_SHAPE + ". Finish building the idea, then the payoff says what the finished thing really is. The callback "
        "is a question, never the hook repeated. The call to action reads \"Follow us and send this to that friend who ...\"."),
}


def _system(pass_name: str = "opening", model: str | None = None) -> str:
    shape = PASS_SHAPES[pass_name].replace("MODELNAMES", ", ".join(model_names()))
    text = LADDER_SYSTEM.replace("WORLDS", ", ".join(world_names())).replace("MODELCATALOG", model_catalog_text(model))
    if model:
        text += (f"\n\nTHIS TOPIC'S MODEL IS \"{model}\". Set visuals.model to \"{model}\" and omit world and objects. Every show.id must be "
                 "one of its part ids; write nothing the parts cannot draw.")
    return text + "\n\n" + shape


def _text(item: Any) -> str:
    return str(item.get("say", "") if isinstance(item, dict) else item or "").strip()


def _with_claims(item: Any, ids: list[str]) -> Any:
    if not ids:
        return item
    if isinstance(item, dict):
        return {**item, "claims": ids}
    return {"say": str(item).strip(), "claims": ids}


def assemble(draft: dict[str, Any], sources: list[dict[str, Any]]) -> dict[str, Any]:
    """The model's draft as a ladder script: its quote claims become sourced ``claims`` and are attached to sentences."""
    by_sentence: dict[str, tuple[str, dict[str, Any]]] = {}
    claims: dict[str, Any] = {}
    for raw in draft.get("claims") or []:
        if not isinstance(raw, dict) or not isinstance(raw.get("source"), int) or not 0 <= raw["source"] < len(sources):
            continue
        cid = f"c{len(claims) + 1}"
        claims[cid] = {"text": str(raw.get("sentence", "")).strip(), "source": sources[raw["source"]]["url"],
                       "quote": str(raw.get("quote", "")).strip(), "publisher": sources[raw["source"]].get("publisher", "")}
        by_sentence[" ".join(str(raw.get("sentence", "")).split()).lower()] = (cid, raw)

    def ids_for(item: Any) -> list[str]:
        hit = by_sentence.get(" ".join(_text(item).split()).lower())
        return [hit[0]] if hit else []

    script = {k: v for k, v in draft.items() if k not in ("claims", "rungs")}
    script["claims"] = claims
    script["rungs"] = []
    for rung in draft.get("rungs") or []:
        if not isinstance(rung, dict):
            continue
        out = dict(rung)
        for key in ("problem", "fix", "name"):
            if key in out:
                out[key] = _with_claims(out[key], ids_for(out[key]))
        if rung.get("more"):
            out["more"] = [_with_claims(m, ids_for(m)) for m in rung["more"]]
        script["rungs"].append(out)
    if isinstance(draft.get("payoff"), list):
        script["payoff"] = [_with_claims(p, ids_for(p)) for p in draft["payoff"]]
    elif draft.get("payoff"):
        script["payoff"] = _with_claims(draft["payoff"], ids_for(draft["payoff"]))
    return script




def _is_analogy(sentence: dict[str, Any]) -> bool:
    """An everyday comparison ("Like a straw sinking in a milkshake.") is a figure of speech, not a claim about the topic: no
    quote needed, but it must be short, carry no figures and not stand in for a claim."""
    say = sentence["say"].strip()
    return (sentence["role"] == "more" and not sentence["claims"] and bool(ANALOGY.match(say))
            and not re.search(r"\d", say) and len(say.split()) <= 14)


def _is_grounded_name(sentence: dict[str, Any], corpus: str) -> bool:
    if sentence["role"] != "name" or sentence["claims"]:
        return False
    label = _norm(re.sub(r"^\s*that'?s\s+(the\s+|a\s+|an\s+)?", "", sentence["say"].strip(), flags=re.I).rstrip(".!"))
    return len(label) >= 3 and label in corpus


def _callback_problems(script: dict[str, Any]) -> list[str]:
    """The callback echoes the hook's idea; saying the hook again word for word is a repeat, not a callback."""
    hook, callback = (_norm(str(script.get(k, ""))).strip(". ") for k in ("hook", "callback"))
    if hook and callback and (callback == hook or hook in callback):
        return ["callback repeats the hook word for word; echo the idea in different words."]
    return []


def factual_entries(script: dict[str, Any], sources: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The sentences that state facts, and their ``{sentence, quote, source}`` entries for the grounding and entailment gates."""
    index = {s["url"]: i for i, s in enumerate(sources)}
    claims = script.get("claims") or {}
    sentences = compile_script(script)
    corpus = _norm(" ".join(" ".join(src["paragraphs"]) for src in sources))
    # A name sentence only labels the part the previous sentence just showed. It needs no quote of its own, but the
    # label itself must appear in a source passage: an invented name is still refused.
    factual = [s for s in sentences if s["role"] not in FRAMING_ROLES and not _is_grounded_name(s, corpus) and not _is_analogy(s)]
    entries = []
    for s in factual:
        cid = next((c for c in s["claims"] if c in claims), None)
        if cid is not None and claims[cid]["source"] in index:
            entries.append({"sentence": s["say"], "quote": claims[cid].get("quote", ""), "source": index[claims[cid]["source"]]})
    return factual, entries


def check_ladder(script: dict[str, Any], sources: list[dict[str, Any]], chain: ProviderChain | None = None,
                 model: str | None = None) -> tuple[list[str], dict[str, Any]]:
    """All gates for a drafted script. Returns ``(problems, planned_spec)``; the spec is only meaningful when no problems."""
    if is_sensitive(script.get("title"), narration_text(script)):
        script = {**script, "sensitive": True}  # health, drug, weapon and safety topics must carry a responsibility line
    checked = check_script(script)
    if checked["errors"]:
        return [f"script: {e}" for e in checked["errors"]], {}
    spec, problems = plan_visuals(script)
    problems = list(problems)
    from factflow.workshop import check_build_pace, check_motion
    problems += [f"pace: {m}" for m in check_build_pace(spec, 150.0)]  # something new on screen at least every 20 s
    problems += [f"motion: {m}" for m in check_motion(spec, 150.0)]  # no picture may be held for more than 2 seconds
    sentences = compile_script(script)
    factual, entries = factual_entries(script, sources)
    problems += _callback_problems(script)
    if model and (script.get("visuals") or {}).get("model") != model:
        problems.append(f"visuals.model must be '{model}': every topic is drawn from a model of its real parts, never plain boxes.")
    problems += check_structure(script) + check_length(script)
    problems += check_metadata(str(script.get("title", "")), spec.get("post_description", ""))
    problems += [f"unsafe: '{m.group(0)}' reads as instructions; explain how it works, never how to make, get or use it."
                 for m in [UNSAFE_HOWTO.search(" ".join(s["say"] for s in sentences))] if m]
    problems += check_grounding(" ".join(s["say"] for s in factual), entries, sources)
    if chain is not None and entries and not problems:
        problems += check_entailment(chain, entries, sources)
    return problems, spec


def repair_prompt(prompt: str, draft: dict[str, Any], problems: list[str]) -> str:
    """The repair request: the previous draft, the checks it failed grouped by kind, and what each kind needs."""
    import json
    uncited = [p for p in problems if "no cited quote" in p]
    other = [p for p in problems if p not in uncited]
    parts = [prompt, "\n\nYour previous draft (edit it, do not start over):\n" + json.dumps(draft, ensure_ascii=False, separators=(",", ":"))[:REPAIR_DRAFT_CHARS],
             "\n\nIt failed these checks. Fix every one and reply with the full corrected JSON of this part:"]
    if uncited:
        parts.append("\nSentences with no claim. Give each a claim whose quote is copied exactly from a passage. If no passage supports "
                     "the sentence, DELETE THE WHOLE RUNG that contains it (its problem, fix, name and comparison) rather than "
                     "keeping or inventing support:\n- " + "\n- ".join(uncited[:10]))
    if other:
        parts.append("\nOther problems:\n- " + "\n- ".join(other[:10]))
    parts.append("\nKeep this part's structure and length.")
    return "".join(parts)


def _part_ids(visuals: dict[str, Any]) -> set[str]:
    """The ids a fix may show: the chosen model's parts, or the objects the script defines."""
    from factflow.workshop_models import MODELS
    ids = set((visuals.get("objects") or {})) | {p["id"] for p in (visuals.get("parts") or []) if isinstance(p, dict) and p.get("id")}
    if visuals.get("model") in MODELS:
        ids |= set(MODELS[visuals["model"]]["parts"])
    return ids


def check_part(pass_name: str, part: dict[str, Any], visuals: dict[str, Any], sources: list[dict[str, Any]]) -> list[str]:
    """Gates one drafted part before the next is written: rung count, But/So openers, a shown part per fix, and grounding."""
    lo, hi = PASS_RUNGS[pass_name]
    rungs = [r for r in (part.get("rungs") or []) if isinstance(r, dict)]
    problems: list[str] = []
    if not lo <= len(rungs) <= hi:
        problems.append(f"this part needs {lo} to {hi} rungs, got {len(rungs)}.")
    ids = _part_ids({**visuals, "objects": {**(visuals.get("objects") or {}), **(part.get("objects") or {})},
                     "parts": list(visuals.get("parts") or []) + list(part.get("parts") or [])})
    for n, rung in enumerate(rungs, start=1):
        problem, fix = _text(rung.get("problem")), rung.get("fix")
        if not problem.lower().startswith(("but", "yet", "until", "however")) or problem.endswith("?"):
            problems.append(f"rung {n}: the problem must be a statement starting with But.")
        if not _text(fix).lower().startswith("so") or _text(fix).endswith("?"):
            problems.append(f"rung {n}: the fix must be a statement starting with So.")
        show = fix.get("show") if isinstance(fix, dict) else None
        if not isinstance(show, dict) or show.get("id") not in ids:
            problems.append(f"rung {n}: fix.show.id must be one of: {', '.join(sorted(ids)) or '(define objects first)'}.")
        elif isinstance(show.get("to"), str):
            from factflow.workshop_models import MODELS
            poses = (MODELS.get(visuals.get("model"), {}).get("parts", {}).get(show["id"], {}).get("poses") or {})
            if show["to"] not in poses:
                problems.append(f"rung {n}: part '{show['id']}' has no pose '{show['to']}' (poses: {', '.join(poses) or 'none'}).")
    script = assemble({k: v for k, v in part.items() if k in ("hook", "rungs", "payoff", "claims", "callback", "cta")}, sources)
    _, entries = factual_entries(script, sources)
    text = " ".join(s["say"] for s in compile_script(script) if s["role"] not in FRAMING_ROLES and not _is_analogy(s)
                    and not _is_grounded_name(s, _norm(" ".join(" ".join(src["paragraphs"]) for src in sources))))
    if text:
        problems += check_grounding(text, entries, sources)
    return problems


def _context(parts: list[dict[str, Any]], sources: list[dict[str, Any]]) -> str:
    """What the next part must know: the narration so far, the quotes already used and the parts it can still show."""
    merged = merge_parts(parts)
    script = assemble(merged, sources)
    said = " ".join(s["say"] for s in compile_script(script))
    quotes = [c.get("quote", "")[:60] for c in script.get("claims", {}).values()]
    shown = [(r.get("fix") or {}).get("show", {}).get("id") for r in merged.get("rungs", []) if isinstance(r.get("fix"), dict)]
    ids = sorted(_part_ids(merged.get("visuals") or {}) - set(shown))
    return (f"\n\nScript so far (continue from here, never repeat it):\n{said}\n\nQuotes already used (find new facts): "
            + " | ".join(quotes) + f"\n\nParts already shown: {', '.join(x for x in shown if x)}. Parts still available: {', '.join(ids) or 'define new objects'}.")


def merge_parts(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """The three drafted parts as one draft: rungs and claims joined, objects merged, closing fields from the ending."""
    merged: dict[str, Any] = {"rungs": [], "claims": []}
    visuals: dict[str, Any] = {}
    for part in parts:
        merged["rungs"] += [r for r in (part.get("rungs") or []) if isinstance(r, dict)]
        merged["claims"] += [c for c in (part.get("claims") or []) if isinstance(c, dict)]
        for key in ("title", "hook", "payoff", "callback", "cta", "responsibility"):
            if part.get(key):
                merged[key] = part[key]
        if isinstance(part.get("visuals"), dict):
            visuals = {**visuals, **part["visuals"]}
        if isinstance(part.get("objects"), dict) and part["objects"]:
            visuals["objects"] = {**(visuals.get("objects") or {}), **part["objects"]}
        if isinstance(part.get("parts"), list) and part["parts"]:
            have = {p.get("id") for p in visuals.get("parts") or [] if isinstance(p, dict)}
            visuals["parts"] = list(visuals.get("parts") or []) + [p for p in part["parts"] if isinstance(p, dict) and p.get("id") not in have]
    if visuals:
        merged["visuals"] = {k: v for k, v in visuals.items() if v not in ({}, None, "")}
    return merged


def write_ladder(chain: ProviderChain, question: str, sources: list[dict[str, Any]], model: str | None = None) -> dict[str, Any]:
    """Write a 110-180 s ladder script in three parts, gating each, then gate the whole. Returns
    ``{"accepted", "script", "spec", "problems", "attempts"}``; ``attempts`` counts model calls for drafting and repairs."""
    each = max(1500, PASSAGE_BUDGET // max(1, len(sources)))  # free tiers refuse oversized requests (HTTP 413), so the passages share a fixed budget
    passages = "\n\n".join(f"[Source {i}] ({s['publisher']}) " + " ".join(s["paragraphs"])[:each] for i, s in enumerate(sources))
    prompt = f"Question: {question}\n\n{passages}"
    parts: list[dict[str, Any]] = []
    calls = 0
    for pass_name in PASSES:
        base = prompt + (_context(parts, sources) if parts else "")
        visuals = merge_parts(parts).get("visuals") or {}
        problems: list[str] = []
        draft: dict[str, Any] = {}
        for attempt in range(MAX_REPAIRS + 1):
            user = base if not problems else repair_prompt(base, draft, problems)
            calls += 1
            try:
                draft = chain.complete_json(_system(pass_name, model), user, max_tokens=2600, temperature=0.4)
            except AllProvidersFailed as exc:
                return {"accepted": False, "script": {}, "spec": {}, "problems": [f"no model available: {exc}"], "attempts": calls}
            if not isinstance(draft, dict):
                problems = ["reply must be a JSON object."]
                continue
            if model and pass_name == "opening":
                draft["visuals"] = {"model": model}  # the topic's model is fixed; the writer only chooses the story
            problems = check_part(pass_name, draft, {**visuals, **(draft.get("visuals") or {})} if pass_name == "opening" else visuals, sources)
            if not problems:
                break
        if problems:
            return {"accepted": False, "script": assemble(merge_parts(parts + [draft]), sources), "spec": {},
                    "problems": [f"{pass_name} part: {p}" for p in problems], "attempts": calls}
        parts.append(draft)
    merged = merge_parts(parts)
    built = None
    if model:
        merged["visuals"] = {**(merged.get("visuals") or {}), "model": model}
    elif (merged.get("visuals") or {}).get("model") not in MODELS:
        from factflow.procedural_model import auto_name, parts_from_visuals, register
        try:  # no hand-built model: code builds one from the part names the script uses; the script is never discarded for lack of one
            model = auto_name(question)
            built = register(model, parts_from_visuals(merged.get("visuals") or {}))
        except ValueError as exc:
            return {"accepted": False, "script": assemble(merged, sources), "spec": {}, "problems": [f"parts: {exc}"], "attempts": calls}
        merged["visuals"] = {"model": model}
    script = assemble(merged, sources)
    try:
        problems, spec = check_ladder(script, sources, chain, model)
    except AllProvidersFailed as exc:  # the entailment check also needs a model; running out of quota there is not a crash
        return {"accepted": False, "script": script, "spec": {}, "problems": [f"no model available: {exc}"], "attempts": calls}
    if problems:
        return {"accepted": False, "script": script, "spec": {}, "problems": problems, "attempts": calls}
    spec["authored_by"] = "automated_ladder_writer"
    spec["estimated_seconds"] = round(estimate_seconds(script), 1)
    spec["source_assessment"] = ("Automated gates passed: script structure, visual plan, length window, each factual sentence tied to a verbatim source "
                                 "quote with matching numbers, and a model entailment check. Not complete fact verification; preview only.")
    return {"accepted": True, "script": script, "spec": spec, "problems": [], "attempts": calls,
            "built_model": {"name": model, "model": built} if built else None}
