"""Gates for the reference procedure: length (110-180 s) and the fixed beats of the owner's scene-by-scene breakdowns.

The owner's rule: every video runs 110 to 180 seconds and follows the reference procedure from start to end:

1. a hook "If you [simplest thing], you've got [basic thing]."
2. at least ``MIN_RUNGS`` But/So rungs, each building the picture one step further
3. "That's the NAME." for the parts (at least ``MIN_NAMES``; each becomes an on-screen label)
4. everyday comparisons ("Like a straw in a milkshake.", at least ``MIN_ANALOGIES``)
5. a closing principle, then a callback that is an *open question*
6. "Follow us and send this to that friend who ..." as the last line

``estimate_seconds`` predicts the narrated length from the script with the renderer's own pacing constants, so a script that
cannot fit the window is repaired before any video is spent on it. The estimate is never trusted for the final decision: after
rendering, the measured duration is checked again (``check_video_seconds``).
"""
from __future__ import annotations

import re
from typing import Any

from factflow.script_ladder import compile_script
from factflow.video_render import NARRATION_SPEED, PAUSE_AFTER_QUESTION, PAUSE_AFTER_SENTENCE, PAUSE_AT_END

MIN_SECONDS, MAX_SECONDS = 110, 180
ESTIMATE_MARGIN = 6  # the estimate must land this far inside the window, because it is a prediction
SECONDS_PER_WORD = 0.33 / NARRATION_SPEED  # Kokoro at its default speed speaks about three words a second
MIN_RUNGS, MIN_NAMES, MIN_ANALOGIES = 8, 4, 3

_HOOK = re.compile(r"^if you\b[^.?!]*,\s*you(?:'ve| have| get| just| now)\b", re.I)
_CTA = re.compile(r"^follow us\b.*\bsend this to\b", re.I)
ANALOGY = re.compile(r"^(?:it'?s |that'?s |just )?like\s+\w+", re.I)  # an everyday comparison: "Like a straw in a milkshake."


def estimate_seconds(script: dict[str, Any]) -> float:
    """Narrated length of a script in seconds, from word counts and the renderer's pauses."""
    sentences = [s["say"] for s in compile_script(script)]
    total = 0.0
    for i, text in enumerate(sentences):
        total += len(text.split()) * SECONDS_PER_WORD
        total += PAUSE_AT_END if i == len(sentences) - 1 else (PAUSE_AFTER_QUESTION if text.endswith("?") else PAUSE_AFTER_SENTENCE)
    return total


def check_length(script: dict[str, Any]) -> list[str]:
    """The estimated narration must fit the 110-180 s window with a margin; the message says how much to add or cut."""
    seconds = estimate_seconds(script)
    sentences = compile_script(script)
    per_sentence = seconds / max(1, len(sentences))
    low, high = MIN_SECONDS + ESTIMATE_MARGIN, MAX_SECONDS - ESTIMATE_MARGIN
    if seconds < low:
        need = round((low - seconds) / (per_sentence * 4.5))
        return [f"too short: about {seconds:.0f} s of narration but the video must run {MIN_SECONDS}-{MAX_SECONDS} s; "
                f"add about {max(1, need)} more rungs (But problem, So fix, That's the name) using facts from passages not yet used."]
    if seconds > high:
        cut = round((seconds - high) / (per_sentence * 4.5))
        return [f"too long: about {seconds:.0f} s of narration but the video must run {MIN_SECONDS}-{MAX_SECONDS} s; "
                f"cut about {max(1, cut)} rungs or shorten sentences."]
    return []


def check_structure(script: dict[str, Any]) -> list[str]:
    """The fixed beats of the reference scene-by-scene procedure."""
    problems: list[str] = []
    sentences = compile_script(script)
    hook = next((s["say"] for s in sentences if s["role"] == "hook"), "")
    if not _HOOK.match(hook.strip()):
        problems.append("hook must open like the reference: \"If you [do the simplest thing], you've got [the basic thing].\"")
    rungs = [r for r in (script.get("rungs") or []) if isinstance(r, dict)]
    if len(rungs) < MIN_RUNGS:
        problems.append(f"only {len(rungs)} rungs; the reference procedure builds the idea in at least {MIN_RUNGS} But/So steps.")
    names = sum(1 for s in sentences if s["role"] == "name")
    if names < MIN_NAMES:
        problems.append(f"only {names} \"That's the NAME.\" sentences; name at least {MIN_NAMES} parts the passages name, one after showing each.")
    analogies = sum(1 for s in sentences if s["role"] == "more" and ANALOGY.match(s["say"].strip()))
    if analogies < MIN_ANALOGIES:
        problems.append(f"only {analogies} everyday comparisons (\"Like a straw in a milkshake.\"); add at least {MIN_ANALOGIES}, short, with no numbers.")
    callback = str(script.get("callback") or "").strip()
    if not callback.endswith("?"):
        problems.append("callback must be an open question that echoes the hook's idea, left unanswered.")
    cta = str(script.get("cta") or "").strip()
    if not _CTA.match(cta):
        problems.append("cta must read \"Follow us and send this to that friend who ...\".")
    return problems


def check_video_seconds(seconds: float) -> list[str]:
    """The measured duration of a finished video. Authoritative: the estimate above only predicts it."""
    if MIN_SECONDS <= seconds <= MAX_SECONDS:
        return []
    return [f"video is {seconds:.1f} s; every video must run {MIN_SECONDS}-{MAX_SECONDS} s."]
