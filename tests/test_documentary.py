import copy
import json
from pathlib import Path

import pytest

from factflow import documentary as d
from factflow import documentary_images as di

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = d.load_registry()

SRC_A = {"url": "https://www.britannica.com/place/Uganda", "passage": "Uganda became independent in 1962.", "retrieved": "2026-12-15"}
SRC_B = {"url": "https://www.nationalarchives.gov.uk/x", "passage": "Independence was granted on 9 October 1962.", "retrieved": "2026-12-15"}


def beat(text, claim="c1", visual=None, **extra):
    base = {"type": "fact", "narration": text, "claim_ids": [claim],
            "visual": visual or {"type": "map", "spec": {"region": "uganda"}}}
    base.update(extra)
    return base


def filler(n):
    # n factual beats of 7 words (2.8 s each) about the independence claim
    return [beat("Uganda became independent in the year 1962.") for _ in range(n)]


def make_script(kind="history", words_per_chapter_beats=9):
    chapters = [{"id": "hook" if i == 0 else f"ch{i}", "beats": filler(words_per_chapter_beats)} for i in range(6)]
    return {
        "title": "Test", "kind": kind, "publishing_enabled": True,
        "sensitivity": [],
        "claims": {"c1": {"text": "Uganda became independent in 1962.", "important": True, "sources": [SRC_A, SRC_B]}},
        "chapters": chapters,
    }


def full_script(kind="history"):
    return make_script(kind, words_per_chapter_beats=18)  # 6 chapters * 18 beats * 2.8 s = 302 s


def test_slate_in_repo_is_valid_and_covers_every_kind():
    assert d.validate_slate(d.load_slate()) == []


def test_slate_counterfactuals_and_sensitive_need_owner_approval_but_achievements_do_not():
    by_id = {p["id"]: p for p in d.load_slate()["episodes"]}
    assert by_id["what-if-1972"]["approval_required"] is True
    assert by_id["nine-october-1962"]["approval_required"] is True
    assert by_id["the-gorillas-came-back"]["approval_required"] is False
    assert all(p["publishing_enabled"] is False for p in by_id.values())


def test_every_candidate_source_in_slate_is_registered():
    known = {p["id"] for p in REGISTRY["publishers"]}
    for plan in d.load_slate()["episodes"]:
        assert set(plan["candidate_source_ids"]) <= known


def test_plan_must_not_assert_claims_or_enable_publishing():
    plan = copy.deepcopy(d.load_slate()["episodes"][0])
    plan["claims"] = {}
    plan["publishing_enabled"] = True
    errors = d.validate_plan(plan)
    assert any("must not assert claims" in e for e in errors)
    assert any("publishing_enabled" in e for e in errors)


def test_counterfactual_plan_needs_divergence_point():
    plan = next(p for p in d.load_slate()["episodes"] if p["kind"] == "counterfactual")
    plan = {**plan, "divergence_point": ""}
    assert any("divergence_point" in e for e in d.validate_plan(plan))


def test_valid_history_script_passes():
    result = d.validate_script(full_script())
    assert result["errors"] == []
    assert result["warnings"] == []


def test_duration_gate_rejects_short_and_long_scripts():
    short = d.validate_script(make_script(words_per_chapter_beats=3))
    assert any("must run 270-330s" in e for e in short["errors"])
    long = d.validate_script(make_script(words_per_chapter_beats=25))
    assert any("must run 270-330s" in e for e in long["errors"])


def test_fact_beat_requires_claim_and_numbers_must_match_claim():
    script = full_script()
    script["chapters"][1]["beats"][0] = {"type": "fact", "narration": "Uganda became independent in 1961.", "claim_ids": ["c1"], "visual": {"type": "map"}}
    script["chapters"][1]["beats"][1] = {"type": "fact", "narration": "Something happened.", "claim_ids": [], "visual": {"type": "map"}}
    errors = d.validate_script(script)["errors"]
    assert any("'1961'" in e and "do not appear" in e for e in errors)
    assert any("must cite claim_ids" in e for e in errors)


def test_unregistered_or_image_only_sources_cannot_support_claims():
    script = full_script()
    script["claims"]["c2"] = {"text": "x", "sources": [{"url": "https://random-blog.example/post", "passage": "p", "retrieved": "2026-12-15"}]}
    script["claims"]["c3"] = {"text": "y", "sources": [{"url": "https://commons.wikimedia.org/wiki/File:A.jpg", "passage": "p", "retrieved": "2026-12-15"}]}
    errors = d.validate_script(script)["errors"]
    assert any("not in the Uganda source registry" in e for e in errors)
    assert any("images only" in e for e in errors)


def test_wikipedia_is_not_a_citable_source():
    assert d.publisher_for_url("https://en.wikipedia.org/wiki/Uganda", REGISTRY) is None


def test_important_claim_needs_independent_publishers():
    script = full_script()
    script["claims"]["c1"]["sources"] = [SRC_A, {**SRC_A, "url": "https://www.britannica.com/other"}]
    assert any("two independent publishers" in e for e in d.validate_script(script)["errors"])


def test_transition_beats_cannot_smuggle_numbers():
    script = full_script()
    script["chapters"][2]["beats"][0] = {"type": "transition", "narration": "Then, in 1972, everything changed.", "visual": {"type": "title"}}
    assert any("transition must contain no numbers" in e for e in d.validate_script(script)["errors"])


def test_speculation_only_in_counterfactual_and_must_be_labelled_and_hedged():
    script = full_script()
    script["chapters"][1]["beats"][0] = {"type": "speculation", "narration": "The railway could have run north.", "basis_claim_ids": ["c1"], "visual": {"type": "map", "label": "WHAT IF"}}
    assert any("only allowed in counterfactual" in e for e in d.validate_script(script)["errors"])

    cf = full_script("counterfactual")
    cf["chapters"][1]["beats"][0] = {"type": "speculation", "narration": "The railway could have run north.", "basis_claim_ids": ["c1"], "visual": {"type": "map", "label": "WHAT IF"}}
    assert d.validate_script(cf)["errors"] == []

    unhedged = copy.deepcopy(cf)
    unhedged["chapters"][1]["beats"][0]["narration"] = "The railway ran north instead."
    assert any("sound like speculation" in e for e in d.validate_script(unhedged)["errors"])

    unlabelled = copy.deepcopy(cf)
    unlabelled["chapters"][1]["beats"][0]["visual"].pop("label")
    assert any("WHAT IF" in e for e in d.validate_script(unlabelled)["errors"])

    ungrounded = copy.deepcopy(cf)
    ungrounded["chapters"][1]["beats"][0]["basis_claim_ids"] = []
    assert any("basis_claim_ids" in e for e in d.validate_script(ungrounded)["errors"])


def test_counterfactual_without_speculation_is_rejected():
    assert any("at least one speculation beat" in e for e in d.validate_script(full_script("counterfactual"))["errors"])


def test_archival_image_needs_allowed_licence_credit_and_image_source():
    script = full_script()
    image = {"license": "CC-BY-4.0", "credit": "A. Photographer, Wikimedia Commons", "source_page": "https://commons.wikimedia.org/wiki/File:X.jpg"}
    script["chapters"][1]["beats"][0]["visual"] = {"type": "archival_image", "image": image}
    assert d.validate_script(script)["errors"] == []

    for bad in ({**image, "license": "CC-BY-NC-4.0"}, {**image, "credit": ""}, {**image, "source_page": "https://example.com/x.jpg"}):
        script["chapters"][1]["beats"][0]["visual"] = {"type": "archival_image", "image": bad}
        assert d.validate_script(script)["errors"], bad


def test_overlong_beat_is_rejected_for_pacing():
    script = full_script()
    script["chapters"][1]["beats"][0]["narration"] = "Uganda became independent in 1962 " + "and " * 40
    assert any("too long for one visual" in e for e in d.validate_script(script)["errors"])


def test_readiness_requires_owner_approval_for_sensitive_and_publishing_flag():
    script = full_script()
    script["sensitivity"] = ["politics"]
    blocked = d.readiness(script)
    assert not blocked["ready"] and blocked["approval_required"]
    assert any("owner approval" in b for b in blocked["blockers"])

    script["approval"] = {"approved_by": "owner", "approved_at": "2026-12-16T09:00:00+03:00"}
    assert d.readiness(script)["ready"]

    script["publishing_enabled"] = False
    assert any("publishing_enabled" in b for b in d.readiness(script)["blockers"])


def test_non_sensitive_episode_is_ready_without_owner_approval():
    ready = d.readiness(full_script())
    assert ready["ready"] and not ready["approval_required"]


# --- openly licensed image discovery -------------------------------------------------

def commons_payload(licence, mime="image/jpeg"):
    return {"query": {"pages": {"1": {"title": "File:Jinja.jpg", "imageinfo": [{
        "url": "https://upload.wikimedia.org/a.jpg", "thumburl": "https://upload.wikimedia.org/t.jpg", "mime": mime,
        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Jinja.jpg",
        "extmetadata": {"LicenseShortName": {"value": licence}, "Artist": {"value": "<a href='x'>Jane Doe</a>"},
                        "ImageDescription": {"value": "Source &amp; falls"}}}]}}}}


@pytest.mark.parametrize("label,expected", [
    ("CC BY-SA 4.0", "CC-BY-SA-4.0"), ("CC BY 3.0", "CC-BY-3.0"), ("Public domain", "public-domain"),
    ("CC0", "CC0"), ("PD-old-70", "public-domain"),
])
def test_licence_labels_map_to_allowed_ids(label, expected):
    assert di.normalise_license(label) == expected


@pytest.mark.parametrize("label", ["CC BY-NC 4.0", "CC BY-ND 2.0", "All rights reserved", "Fair use", ""])
def test_unusable_licences_are_dropped(label):
    assert di.normalise_license(label) is None
    assert di.parse_candidates(commons_payload(label)) == []


def test_candidates_carry_credit_and_review_flag():
    [candidate] = di.parse_candidates(commons_payload("CC BY-SA 4.0"))
    assert candidate["image"] == {"license": "CC-BY-SA-4.0", "credit": "Jane Doe, Wikimedia Commons, CC-BY-SA-4.0",
                                   "source_page": "https://commons.wikimedia.org/wiki/File:Jinja.jpg"}
    assert candidate["description"] == "Source & falls"
    assert candidate["review_status"] == "candidate_requires_human_check"
    assert d._image_errors(candidate["image"], REGISTRY) == []


def test_non_image_files_are_skipped_and_fetch_errors_reported():
    assert di.parse_candidates(commons_payload("CC0", mime="application/pdf")) == []

    def boom(url):
        raise OSError("blocked")
    report = di.find_images(["Jinja"], fetcher=boom)
    assert report["errors"] == {"Jinja": "blocked"}


def test_find_images_queries_commons_file_namespace():
    seen = []
    di.find_images(["Source of the Nile"], fetcher=lambda url: seen.append(url) or {})
    assert "gsrnamespace=6" in seen[0] and "Source+of+the+Nile" in seen[0]


# --- science publishing is paused ---------------------------------------------------

PAUSED = ["buffer-production-publish", "publishing-watchdog", "topic-library-replenish", "weekly-shorts-ideas", "topic-authoring"]


@pytest.mark.parametrize("name", PAUSED)
def test_paused_science_workflows_have_no_schedule_or_push_trigger(name):
    text = (ROOT / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8")
    head = text.split("\njobs:")[0]
    assert "\n  schedule:" not in head
    assert "cron:" not in head
    if name != "topic-authoring":  # its push trigger only reacts to human-submitted drafts
        assert "\n  push:" not in head
    assert "workflow_dispatch" in head


def test_monitor_recovery_cron_removed_so_it_cannot_dispatch_publishing():
    text = (ROOT / ".github" / "workflows" / "daily-project-monitor.yml").read_text(encoding="utf-8")
    assert '30 8,14' not in text.split("\njobs:")[0]
