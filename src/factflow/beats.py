"""Storyboard ``beats`` for the build-it-up video direction (pipeline stage 7, scene planning).

A beat ties one short narration phrase to one visible change in a single persistent scene, so the video
can run as one continuous take and every "But..." in the script adds or changes an object.
See docs/video-direction.md. This module only checks a spec; it does not render anything.

Beat shape::

    {"phrase": "But a piston only pushes once.", "role": "problem",
     "object": {"id": "piston", "action": "change"},
     "camera": "push_in",
     "overlay": {"kind": "tag", "text": "4,000 °F", "source": "https://..."}}   # overlay is optional
"""
from __future__ import annotations

import re
from typing import Any

ROLES = ("hook", "setup", "problem", "solution", "payoff", "twist", "cta")
ACTIONS = ("add", "change", "remove", "hold")  # "hold": keep the object as it is (caption-only beat)
CAMERA_MOVES = ("hold", "dolly", "orbit", "push_in", "pull_back", "follow")
OVERLAY_KINDS = ("chip", "gauge", "ratio", "tag", "counter", "bar", "label", "figure")
PHRASE_WORDS = (1, 5)  # captions show at most five words at a time (owner decision)


def _words(text: str) -> list[str]:
    return re.findall(r"[\w'’°%]+", text.casefold())


def _narration_has(narration_words: list[str], phrase_words: list[str]) -> bool:
    n = len(phrase_words)
    return any(narration_words[i:i + n] == phrase_words for i in range(len(narration_words) - n + 1))


def check_beats(spec: dict[str, Any]) -> list[str]:
    """Return a list of human-readable problems; an empty list means the beats are valid."""
    beats = spec.get("beats")
    if not isinstance(beats, list) or not beats:
        return ["Spec has no 'beats' list."]
    problems: list[str] = []
    narration = _words(str(spec.get("narration", "")))
    live: set[str] = set()  # object ids currently in the scene (objects persist across beats)
    pending_problem: int | None = None

    for i, beat in enumerate(beats, start=1):
        tag = f"beat {i}"
        if not isinstance(beat, dict):
            problems.append(f"{tag}: must be an object.")
            continue
        phrase = str(beat.get("phrase", "")).strip()
        words = _words(phrase)
        lo, hi = PHRASE_WORDS
        if not lo <= len(words) <= hi:
            problems.append(f"{tag}: phrase must be {lo}-{hi} words, got {len(words)}.")
        elif narration and not _narration_has(narration, words):
            problems.append(f"{tag}: phrase is not a contiguous part of the narration.")
        role = beat.get("role")
        if role not in ROLES:
            problems.append(f"{tag}: role must be one of {', '.join(ROLES)}.")
        if beat.get("camera") not in CAMERA_MOVES:
            problems.append(f"{tag}: camera must be one of {', '.join(CAMERA_MOVES)}.")

        obj = beat.get("object")
        action = obj.get("action") if isinstance(obj, dict) else None
        oid = str(obj.get("id", "")).strip() if isinstance(obj, dict) else ""
        if not oid or action not in ACTIONS:
            problems.append(f"{tag}: needs object {{id, action}} with action in {', '.join(ACTIONS)}.")
        else:
            if action == "add":
                if oid in live:
                    problems.append(f"{tag}: object '{oid}' is already in the scene.")
                live.add(oid)
            elif oid not in live:
                problems.append(f"{tag}: cannot {action} '{oid}' before it is added.")
            elif action == "remove":
                live.discard(oid)

        overlay = beat.get("overlay")
        if overlay is not None:
            if not isinstance(overlay, dict) or overlay.get("kind") not in OVERLAY_KINDS:
                problems.append(f"{tag}: overlay kind must be one of {', '.join(OVERLAY_KINDS)}.")
            elif overlay.get("kind") != "chip" and re.search(r"\d", str(overlay.get("text", ""))) \
                    and not str(overlay.get("source", "")).startswith("https://"):  # chips are list markers, not facts
                problems.append(f"{tag}: overlay shows a number, so it needs an https 'source'.")

        # Every problem must be answered by a solution that visibly adds or changes an object.
        if pending_problem is not None and role != "problem":
            if role == "solution" and action in ("add", "change"):
                pending_problem = None
            else:
                problems.append(f"beat {pending_problem}: problem is not followed by a solution that adds or changes an object.")
                pending_problem = None
        if role == "problem":
            if pending_problem is not None:
                problems.append(f"beat {pending_problem}: problem is not followed by a solution that adds or changes an object.")
            pending_problem = i

    if pending_problem is not None:
        problems.append(f"beat {pending_problem}: problem is not followed by a solution that adds or changes an object.")
    if isinstance(beats[0], dict) and beats[0].get("role") != "hook":
        problems.append("beat 1: the video must open with a 'hook' beat.")
    return problems


def validate_beats(spec: dict[str, Any]) -> None:
    problems = check_beats(spec)
    if problems:
        raise ValueError("Invalid storyboard beats:\n- " + "\n- ".join(problems))
