"""Script stage: the "ladder" format of the QuantaTale reference videos (docs/reference-videos.md, docs/script-stage.md).

A ladder script is a hook, then as many rungs as the story needs, then a payoff, a callback and one call to
action. Each rung is a problem ("But ...") answered by a fix ("So you ..."), optionally followed by the name of
the thing that was just shown ("That's the cofferdam."). There is **no length rule**: one rung is a short video,
thirty is a documentary.

The stage turns that structure into:

* ``compile_script``: the narration text and a sentence list with roles, claims and tag hints;
* ``check_script``: errors that block the script and warnings about style;
* ``split_phrases`` / ``skeleton_spec``: captions of at most five words, as beats that still need their
  objects and camera moves (visual planning is a separate stage).

Everything is deterministic and free: no model call. Accuracy rules stay in force: any sentence that states a
figure must cite a claim with an https source.

Script JSON::

    {
      "title": "...", "sensitive": false,
      "claims": {"c1": {"text": "A cable holds 27,572 wires.", "source": "https://..."}},
      "hook": "If you drop a log across a river, you've got a bridge.",
      "rungs": [
        {"problem": "But make it longer, and it snaps in the middle.",
         "fix": "So you stand a post in the river.",
         "name": "That's a pier.",
         "more": [{"say": "Each cable holds 27,572 wires.", "claims": ["c1"]}]}
      ],
      "payoff": ["..."], "callback": "...", "responsibility": "...", "cta": "..."
    }

A sentence is a string or ``{"say": "...", "claims": ["c1"], "tag": "THE PIER"}``.
"""
from __future__ import annotations

import math
import re
from typing import Any

_SENSITIVE_TOPIC = re.compile(
    r"\b(?:heart|cardiac|kidney|liver|lung|eye|eyes|ear|ears|brain|blood|artery|vein|nerve|muscle|bone|skin|stomach|disease|illness|infection|"
    r"cancer|diabetes|medicine|medication|drug|drugs|opium|opioid|opioids|heroin|morphine|alcohol|nicotine|tobacco|caffeine|poison|toxic|"
    r"overdose|pain|injury|sneeze|sneezing|cough|fever|allergy|vaccine|gun|guns|firearm|firearms|rifle|pistol|bullet|missile|missiles|"
    r"weapon|weapons|explosive|bomb|radiation|nuclear|electric shock|electrocution|carbon monoxide|fire|burn)\b", re.I)


def is_sensitive(*texts: Any) -> bool:
    """True when a topic touches health, drugs, weapons or other safety matters, so the script needs a responsibility line."""
    return bool(_SENSITIVE_TOPIC.search(" ".join(str(t or "") for t in texts)))


PROBLEM_OPENERS = ("but", "yet", "until", "however")
FIX_OPENER = "so"
NAME_PATTERN = re.compile(r"^(?:that's|that is|those are|these are|this is|they're|it's called|we call (?:it|this|that)|meet)\b\s*(?:the |a |an )?(.+?)[.!?]*$", re.I)
_DIGIT = re.compile(r"\d")
_BIG_NUMBER_WORDS = re.compile(r"\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|hundreds|thousand|thousands|million|millions|billion|billions|trillion|percent)\b", re.I)
_RESPONSIBILITY = re.compile(r"\b(?:doctor|physician|nurse|pharmacist|professional|emergency|clinic|hospital|specialist|call|seek)\b", re.I)
_SENTENCE_BREAK = re.compile(r"[.!?][\"')\]]*\s+[A-Z\"']")
_FUNCTION_END = {"the", "a", "an", "of", "to", "in", "on", "at", "for", "with", "and", "or", "but", "so", "that", "is", "are", "its", "your", "our"}
_BREAK_BEFORE = {"and", "but", "so", "that", "which", "because", "while", "when", "until", "if", "then", "or", "to", "of", "in", "on", "with", "from"}
MAX_PHRASE_WORDS = 5


def _sentence(item: Any) -> dict[str, Any]:
    if isinstance(item, str):
        return {"say": item.strip(), "claims": [], "tag": None}
    if isinstance(item, dict):
        out = {"say": str(item.get("say", "")).strip(), "claims": list(item.get("claims") or []), "tag": item.get("tag")}
        for key in ("show", "camera"):  # visual directions, used only by the visual-planning stage
            if key in item:
                out[key] = item[key]
        return out
    return {"say": "", "claims": [], "tag": None}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def compile_script(script: dict[str, Any]) -> list[dict[str, Any]]:
    """Ordered sentences: ``{"say", "role", "claims", "tag", "rung"}``. Roles: hook, problem, fix, name, more,
    payoff, callback, responsibility, cta."""
    out: list[dict[str, Any]] = []

    def add(item: Any, role: str, rung: int | None = None) -> None:
        if item in (None, ""):
            return
        s = _sentence(item)
        s.update(role=role, rung=rung)
        if role == "name" and not s["tag"]:
            match = NAME_PATTERN.match(s["say"])
            s["tag"] = match.group(1).strip().upper() if match else None
        out.append(s)

    add(script.get("hook"), "hook")
    for index, rung in enumerate(script.get("rungs") or []):
        if not isinstance(rung, dict):
            continue
        add(rung.get("problem"), "problem", index)
        add(rung.get("fix"), "fix", index)
        add(rung.get("name"), "name", index)
        for extra in _as_list(rung.get("more")):
            add(extra, "more", index)
    for item in _as_list(script.get("payoff")):
        add(item, "payoff")
    add(script.get("callback"), "callback")
    add(script.get("responsibility"), "responsibility")
    add(script.get("cta"), "cta")
    return out


def narration_text(script: dict[str, Any]) -> str:
    return " ".join(s["say"] for s in compile_script(script))


def _first_word(text: str) -> str:
    match = re.match(r"[A-Za-z']+", text.strip())
    return match.group(0).lower() if match else ""


def _states_figure(text: str) -> bool:
    return bool(_DIGIT.search(text) or _BIG_NUMBER_WORDS.search(text))


def check_script(script: dict[str, Any]) -> dict[str, list[str]]:
    """``{"errors": [...], "warnings": [...]}``. Errors block the script; warnings are style advice. Length is never checked."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(script, dict):
        return {"errors": ["Script must be a JSON object."], "warnings": []}
    if not str(script.get("title", "")).strip():
        errors.append("Script needs a title.")
    claims = script.get("claims") or {}
    if not isinstance(claims, dict):
        errors.append("'claims' must be an object of claim id to {text, source}.")
        claims = {}
    for cid, claim in claims.items():
        if not isinstance(claim, dict) or not str(claim.get("text", "")).strip():
            errors.append(f"claim '{cid}': needs a 'text'.")
        elif not str(claim.get("source", "")).startswith("https://"):
            errors.append(f"claim '{cid}': needs an https 'source'.")

    if not str(script.get("hook") if isinstance(script.get("hook"), str) else (script.get("hook") or {}).get("say", "")).strip():
        errors.append("Script needs a hook: one everyday sentence that opens the story.")
    rungs = script.get("rungs")
    if not isinstance(rungs, list) or not rungs:
        errors.append("Script needs at least one rung (a problem and its fix).")
        rungs = []
    for index, rung in enumerate(rungs, start=1):
        if not isinstance(rung, dict):
            errors.append(f"rung {index}: must be an object with 'problem' and 'fix'.")
            continue
        problem, fix = _sentence(rung.get("problem"))["say"], _sentence(rung.get("fix"))["say"]
        if not problem or not fix:
            errors.append(f"rung {index}: needs both a 'problem' and a 'fix' (every problem must be solved).")
            continue
        if _first_word(problem) not in PROBLEM_OPENERS:
            errors.append(f"rung {index}: the problem should start with {', '.join(w.title() for w in PROBLEM_OPENERS)}: '{problem[:50]}'.")
        if _first_word(fix) != FIX_OPENER:
            errors.append(f"rung {index}: the fix should start with 'So' and say what you do: '{fix[:50]}'.")
        name = _sentence(rung.get("name"))["say"]
        if name and not NAME_PATTERN.match(name):
            errors.append(f"rung {index}: a name sentence should read like \"That's the ...\": '{name[:50]}'.")

    sentences = compile_script(script)
    seen: set[str] = set()
    for s in sentences:
        say = s["say"]
        where = f"{s['role']}{'' if s['rung'] is None else f' (rung {s['rung'] + 1})'}"
        if not say:
            errors.append(f"{where}: empty sentence.")
            continue
        if not say[-1] in ".?!":
            errors.append(f"{where}: sentence must end with . ? or !: '{say[:50]}'.")
        if _SENTENCE_BREAK.search(say):
            errors.append(f"{where}: put one sentence per item (found two): '{say[:60]}'.")
        for cid in s["claims"]:
            if cid not in claims:
                errors.append(f"{where}: cites unknown claim '{cid}'.")
        if _states_figure(say) and not any(cid in claims for cid in s["claims"]):
            errors.append(f"{where}: states a figure without citing a claim with a source: '{say[:60]}'.")
        key = re.sub(r"\W+", " ", say.lower()).strip()
        if key in seen:
            warnings.append(f"{where}: repeats an earlier sentence: '{say[:50]}'.")
        seen.add(key)

    used = {cid for s in sentences for cid in s["claims"]}
    for cid in claims:
        if cid not in used:
            warnings.append(f"claim '{cid}' is not cited by any sentence.")
    if not script.get("cta"):
        errors.append("Script needs one call to action as its last sentence.")
    if script.get("sensitive"):
        text = _sentence(script.get("responsibility"))["say"]
        if not text:
            errors.append("A sensitive (health or safety) topic needs a 'responsibility' sentence saying when to get professional help.")
        elif not _RESPONSIBILITY.search(text):
            errors.append("The 'responsibility' sentence must point to a professional or emergency help (doctor, professional, call ...).")
    hook = _sentence(script.get("hook"))["say"]
    if hook and not (hook.endswith("?") or re.search(r"\b(?:you|your|you've|you're)\b", hook, re.I)):
        warnings.append("The hook works best as a question or a picture the viewer can see themselves in (use 'you').")
    if not script.get("callback"):
        warnings.append("No callback: end by returning to the opening image.")

    from .topic_authoring import hard_to_follow  # shared plain-language rules (sentence and word length)
    for note in hard_to_follow(narration_text(script)):
        warnings.append(f"hard to follow: {note}")
    return {"errors": errors, "warnings": warnings}


def validate_script(script: dict[str, Any]) -> None:
    result = check_script(script)
    if result["errors"]:
        raise ValueError("Script is invalid:\n- " + "\n- ".join(result["errors"]))


def split_phrases(sentence: str, max_words: int = MAX_PHRASE_WORDS) -> list[str]:
    """Split a sentence into caption phrases of at most ``max_words`` words, breaking at natural pauses.

    The phrases are the sentence's own words in order, so captions always cover the narration word for word.
    """
    from factflow.beats import _words  # the checkers count words this way, so hyphenated compounds count as several
    words = sentence.split()
    n = len(words)
    # two checkers count words differently: the beat check splits hyphenated compounds, the caption check counts each
    # whitespace token (even a lone dash); a phrase must satisfy both, so each token weighs the larger of the two
    weight = [max(1, len(_words(w))) for w in words]
    total_words = sum(weight)
    if total_words <= max_words:
        return [" ".join(words)] if words else []
    target = max(2.0, min(float(max_words), total_words / math.ceil(total_words / max_words)))
    best: list[tuple[float, int]] = [(math.inf, 0)] * (n + 1)
    best[0] = (0.0, 0)
    for end in range(1, n + 1):
        for start in range(end - 1, -1, -1):
            size = sum(weight[start:end])
            if size > max_words and start < end - 1:
                break  # a single over-long token may stand alone, but nothing longer than the limit is grown
            if best[start][0] == math.inf:
                continue
            last = re.sub(r"\W", "", words[end - 1]).lower()
            cost = (size - target) ** 2
            if end < n:
                if words[end - 1].endswith((",", ";", ":", "—")):
                    cost -= 3.0
                elif last in _FUNCTION_END:
                    cost += 3.0
                if re.sub(r"\W", "", words[end]).lower() in _BREAK_BEFORE:
                    cost -= 1.0
            if size <= 1 and total_words > 1:
                cost += 2.0  # avoid one-word orphans unless the pause is strong
            total = best[start][0] + cost
            if total < best[end][0]:
                best[end] = (total, start)
    phrases, end = [], n
    while end > 0:
        start = best[end][1]
        phrases.append(" ".join(words[start:end]))
        end = start
    return phrases[::-1]


def skeleton_spec(script: dict[str, Any]) -> dict[str, Any]:
    """A spec skeleton: narration, sources and caption beats with roles. Objects, camera moves and overlays are
    added by the visual-planning stage; until then the beats are intentionally incomplete."""
    validate_script(script)
    sentences = compile_script(script)
    beats: list[dict[str, Any]] = []
    for si, s in enumerate(sentences):
        phrases = split_phrases(s["say"])
        for pi, phrase in enumerate(phrases):
            first, last = pi == 0, pi == len(phrases) - 1
            role = {"hook": "hook" if si == 0 and first else "setup", "problem": "problem" if last else "setup",
                    "fix": "solution" if first else "setup", "payoff": "payoff", "callback": "payoff",
                    "cta": "cta"}.get(s["role"], "setup")
            beat: dict[str, Any] = {"phrase": phrase, "role": role, "sentence": si}
            if first and s["claims"]:
                beat["claims"] = list(s["claims"])
            if first and s["tag"]:
                beat["tag"] = s["tag"]
            beats.append(beat)
    claims = script.get("claims") or {}
    sources, seen = [], set()
    for claim in claims.values():
        if claim["source"] not in seen:
            seen.add(claim["source"])
            sources.append({"url": claim["source"]})
    return {"title": script["title"], "narration": " ".join(s["say"] for s in sentences),
            "sources": sources, "claims": claims, "sensitive": bool(script.get("sensitive")), "beats": beats}
