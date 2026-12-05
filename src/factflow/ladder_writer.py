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
from factflow.script_ladder import check_script, compile_script, is_sensitive, narration_text
from factflow.topic_authoring import _norm, check_entailment, check_grounding
from factflow.visual_plan import plan_visuals
from factflow.workshop_models import model_catalog_text, model_names
from factflow.workshop_worlds import world_names

UNSAFE_HOWTO = re.compile(
    r"\b(?:how to (?:make|build|buy|obtain|get|cook|extract|synthesi[sz]e|assemble|aim|hide|smuggle)|step[- ]by[- ]step|recipe|"
    r"you(?:'ll| will)? need (?:to buy|a license)|dos(?:e|age) of|\d+\s?(?:mg|milligrams?) )", re.I)
FRAMING_ROLES = {"hook", "callback", "cta", "responsibility"}
MAX_REPAIRS = 2

LADDER_SYSTEM = (
    "You write a short educational video script in your OWN WORDS using ONLY the supplied source passages. Never copy phrases "
    "and never add facts that are not in the passages. Reply with JSON only, in this shape (the angle-bracket parts are instructions, "
    "replace them with real sentences): "
    '{"title":"<a curious title>","hook":"<one everyday sentence that opens the story>",'
    '"rungs":[{"problem":"<a But... sentence stating a real difficulty the passages describe>",'
    '"fix":{"say":"<a So... sentence stating the real answer the passages give>","show":{"id":"<a key of visuals.objects>","action":"add"}},'
    '"name":"<That\'s the X. naming a real part or idea from the passages>","more":["<optional extra sentence>"]}],'
    '"payoff":["<a sentence showing the finished idea working>"],"callback":"<a sentence that echoes the hook>",'
    '"cta":"<one personal call to action>","responsibility":"<health or safety topics only: say a doctor or professional should be consulted>",'
    '"visuals":{"model":"<a topic model from MODELNAMES, or omit>","world":"<one of: WORLDS>","objects":{"<id>":{"shape":"box|cylinder|sphere|cone|ring|globe","pos":[x,y,z],"size":[w,h,d],"color":"#rrggbb"}}},'
    '"claims":[{"sentence":"<exact sentence text>","quote":"<verbatim 6+ word excerpt from a passage>","source":0}]}. '
    "Method: build the thing up one problem at a time. Each problem starts with But and each fix starts with So; both are plain statements, never questions (\"But the water has nowhere to go.\", not \"But where does the water go?\"). A fix is a TRUE statement "
    "from the passages about how the thing works (\"So the water pushes up on the hull.\"), never an instruction about the picture "
    "(never \"So you add a sphere\"). The picture is carried by the fix's show: it must add or change one object, and show.id must be a key "
    "of visuals.objects. Add a name sentence, \"That's the X.\", ONLY when a passage gives a real named part or idea; otherwise omit the \"name\" field. Follow the reference videos: open the hook as \"If you [do something simple], you've got [the basic thing].\", then climb rung by rung (as many rungs as the passages support, up to 12, usually 6 or more). After a fix or a name you may add one short everyday comparison as a \"more\" sentence that starts with \"Like\" (\"Like a straw sinking in a milkshake.\"); a comparison has no numbers and needs no claim. The payoff states the finished idea as a closing principle, the callback is an unanswered question that echoes the hook, and the call to action reads \"Follow us and send this to a friend who ...\". Write for the general public like a warm, curious friend: everyday "
    "words, one thought per sentence, no lecturing. The story decides the length. EVERY sentence except the hook, callback, call to action "
    "and responsibility line, including every problem, fix, name and payoff, needs its own claim whose quote is copied exactly from the "
    "passage with that source index, and the claim's sentence must equal the script sentence exactly. If the passages do not support a "
    "sentence, do not write it. Do not state numbers unless the number is in the quote. Objects are a few simple 3D shapes in a toy-like "
    "scene. Do not invent sources or quotations. "
    "TOPIC MODELS: when the topic matches one of these models, set visuals.model to its name and omit world and objects; every fix's "
    "show.id must then be one of that model's part ids, and the part you show must be the part the sentence is about. Add the parts "
    "in the order the story needs them. Models:\nMODELCATALOG\n"
    "Without a matching model, define your own objects. The callback must echo the hook's idea in different words, never repeat it. "
    "The title must contain at least three meaningful keywords besides question words (\"How a microwave heats food\" has microwave, "
    "heats, food). Topics are how everyday things, machines, infrastructure and the human body work, so build the story around the "
    "mechanism step by step. For weapons, drugs, alcohol and anything dangerous, explain only how it works and what it does to the "
    "body or the world, never how to make, get, aim, use or hide it, and never doses or amounts. When the topic touches health or "
    "safety, add the responsibility line saying when to see a doctor or call a professional.")


def _system() -> str:
    return (LADDER_SYSTEM.replace("WORLDS", ", ".join(world_names())).replace("MODELCATALOG", model_catalog_text())
            .replace("MODELNAMES", ", ".join(model_names())))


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


_ANALOGY = re.compile(r"^(?:it'?s |that'?s |just )?like (?:a|an|the|your|you|two|toy|squeezing|pushing|stepping|shoving|hanging|drawing)\b", re.I)


def _is_analogy(sentence: dict[str, Any]) -> bool:
    """An everyday comparison ("Like a straw sinking in a milkshake.") is a figure of speech, not a claim about the topic: no
    quote needed, but it must be short, carry no figures and not stand in for a claim."""
    say = sentence["say"].strip()
    return (sentence["role"] == "more" and not sentence["claims"] and bool(_ANALOGY.match(say))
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


def check_ladder(script: dict[str, Any], sources: list[dict[str, Any]], chain: ProviderChain | None = None) -> tuple[list[str], dict[str, Any]]:
    """All gates for a drafted script. Returns ``(problems, planned_spec)``; the spec is only meaningful when no problems."""
    if is_sensitive(script.get("title"), narration_text(script)):
        script = {**script, "sensitive": True}  # health, drug, weapon and safety topics must carry a responsibility line
    checked = check_script(script)
    if checked["errors"]:
        return [f"script: {e}" for e in checked["errors"]], {}
    spec, problems = plan_visuals(script)
    problems = list(problems)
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
    problems += _callback_problems(script)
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
    parts = [prompt, "\n\nYour previous draft (edit it, do not start over):\n" + json.dumps(draft, ensure_ascii=False)[:6000],
             "\n\nIt failed these checks. Fix every one and reply with the full corrected JSON:"]
    if uncited:
        parts.append("\nSentences with no claim. Give each a claim whose quote is copied exactly from a passage, or rewrite the sentence "
                     "so a passage supports it, or delete it:\n- " + "\n- ".join(uncited[:10]))
    if other:
        parts.append("\nOther problems:\n- " + "\n- ".join(other[:10]))
    parts.append("\nKeep the structure: title, hook, rungs (But problem, So fix with show, That's the X name), payoff, callback, "
                 "one call to action last, visuals, claims.")
    return "".join(parts)


def write_ladder(chain: ProviderChain, question: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Draft, gate and repair (up to ``MAX_REPAIRS`` times) a ladder script. Returns ``{"accepted", "script", "spec", "problems", "attempts"}``."""
    passages = "\n\n".join(f"[Source {i}] ({s['publisher']}) " + " ".join(s["paragraphs"])[:3500] for i, s in enumerate(sources))
    prompt = f"Question: {question}\n\n{passages}"
    problems: list[str] = []
    script: dict[str, Any] = {}
    spec: dict[str, Any] = {}
    draft: dict[str, Any] = {}
    for attempt in range(1, MAX_REPAIRS + 2):
        user = prompt if not problems else repair_prompt(prompt, draft, problems)
        try:
            draft = chain.complete_json(_system(), user, max_tokens=2600, temperature=0.4)
        except AllProvidersFailed as exc:
            return {"accepted": False, "script": script, "spec": {}, "problems": [f"no model available: {exc}"], "attempts": attempt}
        script = assemble(draft, sources)
        try:
            problems, spec = check_ladder(script, sources, chain)
        except AllProvidersFailed as exc:  # the entailment check also needs a model; running out of quota there is not a crash
            return {"accepted": False, "script": script, "spec": {}, "problems": [f"no model available: {exc}"], "attempts": attempt}
        if not problems:
            spec["authored_by"] = "automated_ladder_writer"
            spec["source_assessment"] = ("Automated gates passed: script structure, visual plan, each factual sentence tied to a verbatim source "
                                         "quote with matching numbers, and a model entailment check. Not complete fact verification; preview only.")
            return {"accepted": True, "script": script, "spec": spec, "problems": [], "attempts": attempt}
    return {"accepted": False, "script": script, "spec": {}, "problems": problems, "attempts": MAX_REPAIRS + 1}
