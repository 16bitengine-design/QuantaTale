"""Uganda documentary episodes: plan, script and publication-readiness rules.

A documentary episode runs about five minutes. Its strength is the narrative, but
every factual sentence must trace to a cited passage, and every "what if" sentence
must be labelled as speculation that rests on cited facts. This module only checks
structure and discipline; it never decides that a claim is true. A human still reads
the sources.

Two JSON shapes are used:

* a *plan* (``documentaries/slate.json``): the story to research, no asserted facts;
* a *script*: chapters of beats, each beat tied to claims, claims tied to sources.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

KINDS = ("history", "progress", "achievement", "counterfactual")
PLAN_STATUSES = ("planned", "researching", "scripted", "approved", "rendered")
BEAT_TYPES = ("fact", "transition", "speculation")
VISUAL_TYPES = ("map", "timeline", "chart", "archival_image", "diagram", "title", "scene")

#: Sensitivity tags that require the owner's approval before an episode can publish.
SENSITIVE_TAGS = frozenset({"politics", "conflict", "ethnicity", "religion", "violence", "contested"})

#: Who is speaking. Every script must let several of them speak, and at least one must be local.
VOICE_TYPES = ("local_community", "local_leader", "local_organisation", "local_voice", "government", "institution",
               "scholar", "tourism", "historical_account", "news")
LOCAL_VOICES = frozenset({"local_community", "local_leader", "local_organisation", "local_voice"})
MIN_VOICE_TYPES = 3
MIN_STAKEHOLDERS = 3

TARGET_SECONDS = 300
MIN_SECONDS = 270
MAX_SECONDS = 330
#: Kokoro narration at normal speed is close to 150 words a minute.
WORDS_PER_SECOND = 2.5
MAX_BEAT_WORDS = 32
MIN_CHAPTERS = 5

#: Image licences QuantaTale accepts. Non-commercial and no-derivatives licences are excluded.
# AI illustrations may stand in only for generic places and things, never for real people,
# real events or anything offered as evidence. They are always labelled on screen.
# "historical_scene" = a stylised cartoon reconstruction (simplified figures, no likenesses, nobody living),
# labelled AI RECONSTRUCTION on screen. It illustrates the narration; it is never evidence.
AI_ILLUSTRATION_SUBJECTS = frozenset({"landscape", "water", "generic_object", "generic_scene", "historical_scene"})
ALLOWED_IMAGE_LICENSES = frozenset({
    "public-domain", "CC0", "CC-BY-4.0", "CC-BY-3.0", "CC-BY-2.0",
    "CC-BY-SA-4.0", "CC-BY-SA-3.0", "CC-BY-SA-2.0", "OGL-UK", "US-gov-public-domain",
})

#: A speculation beat must sound like speculation.
HEDGES = ("might", "could", "may ", "perhaps", "possibly", "imagine", "would have", "would not have", "would likely", "if ")

REGISTRY_PATH = Path(__file__).resolve().parents[2] / "data" / "source_registry.json"
SLATE_PATH = Path(__file__).resolve().parents[2] / "documentaries" / "slate.json"


def load_registry(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or REGISTRY_PATH).read_text(encoding="utf-8"))


def load_slate(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or SLATE_PATH).read_text(encoding="utf-8"))


def publisher_for_url(url: str, registry: dict[str, Any]) -> dict[str, Any] | None:
    """Return the registry publisher whose domain matches *url*, or ``None``."""
    host = (urlparse(url).hostname or "").lower()
    for publisher in registry.get("publishers", []):
        for domain in publisher.get("domains", []):
            if host == domain or host.endswith("." + domain):
                return publisher
    return None


def estimate_seconds(narration: str) -> float:
    return len(narration.split()) / WORDS_PER_SECOND


def requires_human_approval(episode: dict[str, Any]) -> bool:
    """Counterfactual episodes and any episode tagged sensitive need the owner's approval."""
    if episode.get("kind") == "counterfactual":
        return True
    return bool(SENSITIVE_TAGS & {str(tag).lower() for tag in episode.get("sensitivity", [])})


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,.]*\d|\d", text))


def _is_https(url: Any) -> bool:
    return isinstance(url, str) and url.startswith("https://") and bool(urlparse(url).hostname)


def validate_plan(plan: dict[str, Any], registry: dict[str, Any] | None = None) -> list[str]:
    """Check one slate entry. Plans assert no facts, so they must carry no claims."""
    registry = registry or load_registry()
    known = {p["id"] for p in registry.get("publishers", [])}
    errors: list[str] = []
    pid = plan.get("id", "<missing id>")

    def err(message: str) -> None:
        errors.append(f"{pid}: {message}")

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", str(plan.get("id", ""))):
        err("id must be lowercase letters, digits and hyphens")
    if not str(plan.get("title", "")).strip():
        err("title is required")
    if plan.get("kind") not in KINDS:
        err(f"kind must be one of {', '.join(KINDS)}")
    if plan.get("status") not in PLAN_STATUSES:
        err(f"status must be one of {', '.join(PLAN_STATUSES)}")
    if not str(plan.get("logline", "")).strip():
        err("logline is required")
    questions = plan.get("research_questions")
    if not isinstance(questions, list) or len(questions) < 3:
        err("at least three research_questions are required")
    sources = plan.get("candidate_source_ids")
    if not isinstance(sources, list) or len(sources) < 2:
        err("at least two candidate_source_ids are required so claims can be corroborated")
    else:
        for source_id in sources:
            if source_id not in known:
                err(f"candidate_source_ids contains unknown source {source_id!r}")
    stakeholders = plan.get("stakeholders")
    if not isinstance(stakeholders, list) or len(stakeholders) < MIN_STAKEHOLDERS or not all(
            isinstance(x, dict) and str(x.get("who", "")).strip() and str(x.get("why", "")).strip() for x in stakeholders):
        err(f"at least {MIN_STAKEHOLDERS} stakeholders (who, why) are required: whose voices will the episode include?")
    if "claims" in plan:
        err("a plan must not assert claims; claims belong in the script after research")
    if plan.get("publishing_enabled") is not False:
        err("publishing_enabled must be false in a plan")
    if plan.get("kind") == "counterfactual":
        if not str(plan.get("divergence_point", "")).strip():
            err("a counterfactual needs a divergence_point describing the real decision or event")
        if not plan.get("real_outcome_questions"):
            err("a counterfactual needs real_outcome_questions about what actually happened")
    expected = requires_human_approval(plan)
    if bool(plan.get("approval_required")) != expected:
        err(f"approval_required must be {str(expected).lower()} for this kind and sensitivity")
    return errors


def validate_slate(slate: dict[str, Any], registry: dict[str, Any] | None = None) -> list[str]:
    registry = registry or load_registry()
    errors: list[str] = []
    episodes = slate.get("episodes")
    if not isinstance(episodes, list) or not episodes:
        return ["slate has no episodes"]
    seen: set[str] = set()
    for plan in episodes:
        errors.extend(validate_plan(plan, registry))
        pid = plan.get("id")
        if pid in seen:
            errors.append(f"{pid}: duplicate id")
        seen.add(pid)
    kinds = {plan.get("kind") for plan in episodes}
    for kind in KINDS:
        if kind not in kinds:
            errors.append(f"slate has no {kind} episode")
    return errors


def validate_script(script: dict[str, Any], registry: dict[str, Any] | None = None) -> dict[str, list[str]]:
    """Check a researched script. Returns ``{"errors": [...], "warnings": [...]}``."""
    registry = registry or load_registry()
    errors: list[str] = []
    warnings: list[str] = []

    if script.get("kind") not in KINDS:
        errors.append(f"kind must be one of {', '.join(KINDS)}")
    if not str(script.get("title", "")).strip():
        errors.append("title is required")

    claims = script.get("claims")
    if not isinstance(claims, dict) or not claims:
        errors.append("claims must be a non-empty object of claim id to claim")
        claims = {}

    for claim_id, claim in claims.items():
        label = f"claim {claim_id}"
        if not str(claim.get("text", "")).strip():
            errors.append(f"{label}: text is required")
        evidence = claim.get("sources")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"{label}: at least one source is required")
            continue
        groups: set[str] = set()
        for item in evidence:
            url = item.get("url")
            if not _is_https(url):
                errors.append(f"{label}: source url must be https")
                continue
            publisher = publisher_for_url(url, registry)
            if publisher is None:
                errors.append(f"{label}: {urlparse(url).hostname} is not in the Uganda source registry")
                continue
            if "claims" not in publisher.get("usable_for", []):
                errors.append(f"{label}: {publisher['id']} may be used for images only, not for claims")
                continue
            if not str(item.get("passage", "")).strip():
                errors.append(f"{label}: the supporting passage from {publisher['id']} is required")
            if not item.get("retrieved"):
                errors.append(f"{label}: retrieved date is required for {url}")
            groups.add(publisher.get("independence_group", publisher["id"]))
        if claim.get("important") and len(groups) < 2:
            errors.append(f"{label}: an important claim needs two independent publishers")
        if claim.get("voice_type") not in VOICE_TYPES:
            errors.append(f"{label}: voice_type must be one of {', '.join(VOICE_TYPES)}")
        if claim.get("status") == "disputed" and not claim.get("dispute_note"):
            errors.append(f"{label}: a disputed claim needs a dispute_note")

    chapters = script.get("chapters")
    if not isinstance(chapters, list) or len(chapters) < MIN_CHAPTERS:
        errors.append(f"at least {MIN_CHAPTERS} chapters are required")
        chapters = chapters if isinstance(chapters, list) else []

    total = 0.0
    has_speculation = False
    for index, chapter in enumerate(chapters):
        cid = chapter.get("id", f"#{index + 1}")
        beats = chapter.get("beats")
        if not isinstance(beats, list) or not beats:
            errors.append(f"chapter {cid}: beats are required")
            continue
        for number, beat in enumerate(beats, start=1):
            label = f"chapter {cid} beat {number}"
            narration = str(beat.get("narration", "")).strip()
            kind = beat.get("type", "fact")
            if not narration:
                errors.append(f"{label}: narration is required")
                continue
            if kind not in BEAT_TYPES:
                errors.append(f"{label}: type must be one of {', '.join(BEAT_TYPES)}")
                continue
            words = len(narration.split())
            total += estimate_seconds(narration)
            if words > MAX_BEAT_WORDS:
                errors.append(f"{label}: {words} words is too long for one visual; split it (max {MAX_BEAT_WORDS})")

            claim_ids = beat.get("claim_ids", [])
            missing = [c for c in claim_ids if c not in claims]
            if missing:
                errors.append(f"{label}: unknown claim ids {missing}")
            if kind == "fact":
                if not claim_ids:
                    errors.append(f"{label}: a factual beat must cite claim_ids")
                support = " ".join(
                    str(claims[c].get("text", "")) + " " + " ".join(str(s.get("passage", "")) for s in claims[c].get("sources", []))
                    for c in claim_ids if c in claims
                )
                loose = _numbers(narration) - _numbers(support)
                if loose:
                    errors.append(f"{label}: numbers {sorted(loose)} do not appear in the cited claims")
            elif kind == "transition":
                if claim_ids or _numbers(narration):
                    errors.append(f"{label}: a transition must contain no numbers or claims")
            else:
                has_speculation = True
                basis = beat.get("basis_claim_ids", [])
                if not basis or any(b not in claims for b in basis):
                    errors.append(f"{label}: speculation must name basis_claim_ids that exist")
                if not any(h in (narration.lower() + " ") for h in HEDGES):
                    errors.append(f"{label}: speculation must sound like speculation (might, could, imagine, if ...)")
                if (beat.get("visual") or {}).get("label") != "WHAT IF":
                    errors.append(f"{label}: a speculation visual must carry the on-screen label 'WHAT IF'")

            visual = beat.get("visual")
            if not isinstance(visual, dict) or visual.get("type") not in VISUAL_TYPES:
                errors.append(f"{label}: visual.type must be one of {', '.join(VISUAL_TYPES)}")
            elif visual["type"] == "archival_image":
                errors.extend(f"{label}: {e}" for e in _image_errors(visual.get("image"), registry))
            picture = visual.get("picture") if isinstance(visual, dict) else None
            if isinstance(picture, dict) and picture.get("ai_prompt"):
                if picture.get("depicts") not in AI_ILLUSTRATION_SUBJECTS:
                    errors.append(f"{label}: an AI illustration may only depict one of {sorted(AI_ILLUSTRATION_SUBJECTS)}, never a real person or event")
                if not str(picture.get("query", "")).strip():
                    errors.append(f"{label}: an AI illustration is only a fallback; give the Commons query to try first")

    cited = {c for chapter in chapters for b in chapter.get("beats", []) for c in (b.get("claim_ids", []) + b.get("basis_claim_ids", []))}
    voices = {claims[c].get("voice_type") for c in cited if c in claims} - {None}
    if len(voices) < MIN_VOICE_TYPES:
        errors.append(f"only {len(voices)} kinds of voice are heard; at least {MIN_VOICE_TYPES} are required")
    if not voices & LOCAL_VOICES:
        errors.append("no local voice is heard: include local people, leaders, organisations or local historians")

    if script.get("kind") == "counterfactual" and not has_speculation:
        errors.append("a counterfactual episode needs at least one speculation beat")
    if script.get("kind") != "counterfactual" and has_speculation:
        errors.append("speculation beats are only allowed in counterfactual episodes")

    if chapters and chapters[0].get("id") != "hook":
        warnings.append("the first chapter should be a 'hook' that opens on action, not background")
    if not MIN_SECONDS <= total <= MAX_SECONDS:
        errors.append(f"narration is about {total:.0f}s; a documentary must run {MIN_SECONDS}-{MAX_SECONDS}s")

    return {"errors": errors, "warnings": warnings}


def _image_errors(image: Any, registry: dict[str, Any]) -> list[str]:
    if not isinstance(image, dict):
        return ["archival_image needs an image object"]
    errors: list[str] = []
    if image.get("license") not in ALLOWED_IMAGE_LICENSES:
        errors.append(f"image licence {image.get('license')!r} is not on the allowed list")
    if not str(image.get("credit", "")).strip():
        errors.append("image credit is required for the on-screen credit")
    page = image.get("source_page")
    publisher = publisher_for_url(page, registry) if _is_https(page) else None
    if publisher is None or "images" not in publisher.get("usable_for", []):
        errors.append("image source_page must be an https page of a registry source approved for images")
    return errors


def readiness(script: dict[str, Any], registry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Whether a script may be rendered for publication, and what blocks it."""
    result = validate_script(script, registry)
    blockers = list(result["errors"])
    approval = script.get("approval") or {}
    needs_approval = requires_human_approval(script)
    if needs_approval and not (approval.get("approved_by") and approval.get("approved_at")):
        blockers.append("owner approval is required (approval.approved_by and approval.approved_at)")
    if script.get("publishing_enabled") is not True:
        blockers.append("publishing_enabled is not true")
    return {"ready": not blockers, "approval_required": needs_approval, "blockers": blockers, "warnings": result["warnings"]}
