import copy
import json
import re

from factflow.ladder_batch import author_previews, used_preview_urls
from factflow.research import load_source_registry

from ladder_fixture import ENDING, MIDDLE, OPENING, S0, S1, FakeChain as _Fake


def fetcher(url, publisher):
    body = S0 if "nasa" in url else S1
    return {"final_url": url, "html": "<html><title>T</title><main>" + "".join(f"<p>{p}</p>" for p in body) + "</main></html>",
            "content_type": "text/html"}


TOPIC = {"question": "Why does a heavy boat float?", "category": "physics",
         "source_urls": ["https://science.nasa.gov/x", "https://www.noaa.gov/y"]}


def FakeChain(topics, queues=None):
    return _Fake(queues=queues, topics=topics)


def _bad_opening():
    bad = copy.deepcopy(OPENING)
    for c in bad["claims"]:
        c["quote"] = "words that appear nowhere in any fetched page at all"
    return bad


def run(tmp_path, chain, **kw):
    return author_previews(chain, load_source_registry(), tmp_path / "previews", fetcher=fetcher, **kw)


def test_an_accepted_topic_gets_its_own_folder_with_script_and_spec(tmp_path):
    report = run(tmp_path, FakeChain([TOPIC]), count=1)
    assert len(report["accepted"]) == 1 and report["rejected"] == []
    folders = list((tmp_path / "previews").iterdir())
    assert len(folders) == 1
    spec = json.loads((folders[0] / "spec.json").read_text())
    assert (folders[0] / "script.json").exists() and spec["world"] == "stage" and spec["authored_by"] == "automated_ladder_writer"
    assert all(len(b["phrase"].split()) <= 5 for b in spec["beats"])


def test_previews_never_touch_the_library_or_publishing(tmp_path):
    (tmp_path / "production").mkdir()
    ledger = tmp_path / "production" / "publishing-ledger.json"
    ledger.write_text("{}")
    run(tmp_path, FakeChain([TOPIC]), count=1)
    assert ledger.read_text() == "{}"
    assert sorted(p.name for p in (tmp_path / "production").iterdir()) == ["publishing-ledger.json"]


def test_a_rejected_draft_writes_nothing_and_is_reported(tmp_path):
    report = run(tmp_path, FakeChain([TOPIC], [[_bad_opening()], [MIDDLE], [ENDING]]), count=1)
    assert report["accepted"] == [] and "quote not found verbatim" in report["rejected"][0]["reason"]
    assert not (tmp_path / "previews").exists() or not list((tmp_path / "previews").iterdir())


def test_fewer_than_two_publishers_is_rejected_before_any_writing(tmp_path):
    one = {**TOPIC, "source_urls": ["https://science.nasa.gov/x"]}
    chain = FakeChain([one])
    report = run(tmp_path, chain, count=1)
    assert report["accepted"] == [] and "fewer than two" in report["rejected"][0]["reason"]
    assert not any(sys.startswith("You write one part") for sys, _ in chain.calls)


def test_a_second_topic_on_the_same_subject_is_not_added(tmp_path):
    report = run(tmp_path, FakeChain([TOPIC, {**TOPIC, "question": "Why do heavy boats float?"}]), count=2)
    assert len(report["accepted"]) == 1
    assert any("same subject" in r["reason"] for r in report["rejected"])


def test_sources_already_used_by_a_preview_are_not_offered_again(tmp_path):
    run(tmp_path, FakeChain([TOPIC]), count=1)
    assert used_preview_urls(tmp_path / "previews") == {"https://science.nasa.gov/x", "https://www.noaa.gov/y"}
    seeds = [{"url": "https://science.nasa.gov/x", "group": "NASA"}, {"url": "https://www.noaa.gov/y", "group": "NOAA"}]
    chain = FakeChain([TOPIC], [[], [], []])
    report = run(tmp_path, chain, count=1, seeds=seeds)
    assert report["accepted"] == [] and "no unused verified pages" in report["note"]


def test_model_outage_is_reported_as_an_error(tmp_path):
    report = run(tmp_path, FakeChain([TOPIC], [[], [], []]), count=1)
    assert report["accepted"] == [] and "no model available" in report["error"]


def test_render_previews_reports_each_topic_and_never_hides_a_failure(tmp_path):
    from factflow.ladder_batch import render_previews
    root = tmp_path / "previews"
    for slug in ("a-topic", "b-topic"):
        (root / slug).mkdir(parents=True)
        (root / slug / "spec.json").write_text("{}")

    def render(spec, out):
        if spec.parent.name == "a-topic":
            raise RuntimeError("Chromium missing")
        return {"video": str(out / "v.mp4"), "duration_seconds": 143.2}

    report = render_previews(root, tmp_path / "videos", render=render)
    assert [r["topic"] for r in report["rendered"]] == ["b-topic"]
    assert report["failed"] == [{"topic": "a-topic", "error": "RuntimeError: Chromium missing"}]


def test_a_rendered_video_outside_110_to_180_seconds_is_a_failure_not_a_success(tmp_path):
    from factflow.ladder_batch import render_previews
    root = tmp_path / "previews"
    for slug, estimate in (("short-topic", 140.0), ("ok-topic", 143.0), ("long-topic", 170.0)):
        (root / slug).mkdir(parents=True)
        (root / slug / "spec.json").write_text(json.dumps({"estimated_seconds": estimate}))
    lengths = {"short-topic": 74.0, "ok-topic": 143.2, "long-topic": 181.5}
    report = render_previews(root, tmp_path / "videos", render=lambda spec, out: {"video": str(out / "v.mp4"), "duration_seconds": lengths[spec.parent.name]})
    assert [r["topic"] for r in report["rendered"]] == ["ok-topic"] and report["rendered"][0]["estimated_seconds"] == 143.0
    assert {f["topic"] for f in report["failed"]} == {"short-topic", "long-topic"}
    assert all("every video must run 110-180 s" in f["error"] and f["estimated_seconds"] for f in report["failed"])


def test_cli_render_previews_exits_nonzero_when_any_topic_fails(monkeypatch, tmp_path):
    import sys
    from factflow import ladder_batch
    from factflow.cli import main
    monkeypatch.setattr(ladder_batch, "render_previews", lambda p, o: {"rendered": [], "failed": [{"topic": "x", "error": "boom"}]})
    monkeypatch.setattr(sys, "argv", ["quantatale", "render-previews", "--output", str(tmp_path / "r.json")])
    assert main() == 1
    monkeypatch.setattr(ladder_batch, "render_previews", lambda p, o: {"rendered": [{"topic": "x", "duration_seconds": 1.0}], "failed": []})
    assert main() == 0


def test_planned_spec_is_renderable_but_never_publishable():
    from factflow.video_render import validate_sample_spec
    from factflow.visual_plan import plan_visuals
    spec, problems = plan_visuals(json.loads((__import__("pathlib").Path(__file__).parent / "fixtures" / "ladder_planned.json").read_text()))
    assert problems == []
    validate_sample_spec(spec)
    assert spec["publishing_enabled"] is False and spec["editorial_approved"] is False


def test_same_publisher_pages_give_a_reason_that_names_what_loaded(tmp_path):
    same = {**TOPIC, "source_urls": ["https://science.nasa.gov/x", "https://science.nasa.gov/y"]}
    report = run(tmp_path, FakeChain([same]), count=1)
    reason = report["rejected"][0]["reason"]
    assert "fewer than two independent publisher groups" in reason and "loaded:" in reason and reason.split("loaded:")[1].strip()


def test_a_proposal_from_one_seed_group_is_rejected_before_any_fetch(tmp_path):
    seeds = [{"url": "https://science.nasa.gov/x", "group": "NASA"}, {"url": "https://science.nasa.gov/y", "group": "NASA"},
             {"url": "https://www.noaa.gov/y", "group": "NOAA"}]
    one_group = {**TOPIC, "source_urls": ["https://science.nasa.gov/x", "https://science.nasa.gov/y"]}
    calls = []
    report = author_previews(FakeChain([one_group]), load_source_registry(), tmp_path / "p", fetcher=lambda u, p: calls.append(u),
                             count=1, seeds=seeds)
    assert calls == [] and "fewer than two independent seed groups" in report["rejected"][0]["reason"]


def test_cli_ladder_previews_keeps_partial_results_but_fails_when_nothing_was_accepted(monkeypatch, tmp_path, capsys):
    import sys
    from factflow import ladder_batch, llm_providers, topic_authoring
    from factflow.cli import main
    monkeypatch.setattr(llm_providers, "ProviderChain", lambda: type("C", (), {"failures": []})())
    monkeypatch.setattr(topic_authoring, "load_seeds", lambda path: None)
    argv = ["quantatale", "ladder-previews", "--count", "3", "--previews-dir", str(tmp_path / "p"), "--output", str(tmp_path / "r.json")]
    monkeypatch.setattr(sys, "argv", argv)
    partial = {"accepted": [{"slug": "a"}], "rejected": [], "provider_usage": {}, "error": "no model available: quota"}
    monkeypatch.setattr(ladder_batch, "author_previews", lambda *a, **k: dict(partial))
    assert main() == 0  # one accepted preview survives an early stop and is still rendered
    assert "stopped early with 1 of 3" in capsys.readouterr().out
    monkeypatch.setattr(ladder_batch, "author_previews", lambda *a, **k: {**partial, "accepted": []})
    assert main() == 1  # nothing accepted: a real failure, never hidden


def test_cli_seen_file_carries_titles_across_runs(monkeypatch, tmp_path):
    import sys
    from factflow import ladder_batch, llm_providers, topic_authoring
    from factflow.cli import main
    seen_file = tmp_path / "seen.json"
    seen_file.write_text(json.dumps(["Ocean swings like a pendulum"]))
    got = {}

    def fake_author(chain, registry, previews_dir, **kwargs):
        got["existing"] = kwargs["existing_titles"]
        return {"accepted": [{"title": "Volcanoes explode"}], "rejected": [], "provider_usage": {}}

    monkeypatch.setattr(llm_providers, "ProviderChain", lambda: type("C", (), {"failures": []})())
    monkeypatch.setattr(topic_authoring, "load_seeds", lambda path: None)
    monkeypatch.setattr(ladder_batch, "author_previews", fake_author)
    monkeypatch.setattr(sys, "argv", ["quantatale", "ladder-previews", "--previews-dir", str(tmp_path / "p"),
                                      "--output", str(tmp_path / "r.json"), "--seen-file", str(seen_file)])
    assert main() == 0
    assert "Ocean swings like a pendulum" in got["existing"]  # earlier runs' titles are avoided
    assert json.loads(seen_file.read_text()) == ["Ocean swings like a pendulum", "Volcanoes explode"]  # and this run's are remembered


def test_cli_probe_seeds_reports_usable_thin_and_failed_pages(monkeypatch, tmp_path, capsys):
    import sys
    from factflow import topic_authoring
    from factflow.cli import main
    candidates = tmp_path / "c.json"
    candidates.write_text(json.dumps({"urls": ["https://a.example/good", "https://a.example/thin", "https://a.example/bad"]}))
    pages = {"https://a.example/good": {"group": "NIH", "paragraphs": ["x" * 400] * 6},
             "https://a.example/thin": {"group": "NIH", "paragraphs": ["short"]}}

    def fake(url, registry, why=None, **kwargs):
        if url in pages:
            return {**pages[url], "publisher": "P"}
        why.append("not found")
        return None

    monkeypatch.setattr(topic_authoring, "fetch_passages", fake)
    out = tmp_path / "o.json"
    monkeypatch.setattr(sys, "argv", ["quantatale", "probe-seeds", "--candidates", str(candidates), "--output", str(out)])
    assert main() == 0
    text = capsys.readouterr().out
    assert "OK   https://a.example/good" in text and "THIN https://a.example/thin" in text and "FAIL https://a.example/bad" in text
    assert [r["ok"] for r in json.loads(out.read_text())] == [True, False, False]


# ---- any-topic requests: discovered sources, coded model only

def _api(url):
    if "list=search" in url:
        return {"query": {"search": [{"title": "Boat"}]}}
    return {"parse": {"externallinks": ["https://science.nasa.gov/x", "https://www.noaa.gov/y"]}}


def test_a_requested_topic_without_a_hand_built_model_is_built_by_code_and_kept(tmp_path):
    from factflow.ladder_batch import author_requested
    from factflow.workshop_models import MODELS
    report = author_requested(_Fake(), load_source_registry(), tmp_path / "previews", ["How does a ship float?"], get_json=_api, fetcher=fetcher)
    MODELS.pop("auto-ship-float", None)
    assert [a["model_source"] for a in report["accepted"]] == ["procedural"], report["rejected"]
    folder = next((tmp_path / "previews").iterdir())
    assert (folder / "model.json").exists() and (folder / "spec.json").exists()


def test_a_requested_topic_with_a_coded_model_is_written(tmp_path):
    from factflow.ladder_batch import author_requested
    from factflow.workshop_models import MODELS, part
    MODELS["ship"] = {"label": "A ship", "world": "stage", "best_for": "ships, boats, floating", "framing": {"frame_all": 0.3, "distance_scale": 0.75},
                      "parts": {k: part("box", [i * 1.5 - 6, 3, 0], [1, 1, 1], f"#{(i * 37 + 40) % 200 + 30:02x}5a7a", f"the {k}") for i, k in enumerate(
                          ["hull", "water", "cargo", "keel", "rudder", "propeller", "deck", "anchor", "engine"])}}
    try:
        report = author_requested(_Fake(), load_source_registry(), tmp_path / "previews", ["How does a ship float?"], get_json=_api, fetcher=fetcher)
    finally:
        MODELS.pop("ship")
    assert [a["model"] for a in report["accepted"]] == ["ship"], report["rejected"]


def test_a_requested_topic_with_one_publisher_is_rejected_with_the_reason(tmp_path):
    from factflow.ladder_batch import author_requested

    def one(url):
        return {"query": {"search": [{"title": "Boat"}]}} if "list=search" in url else {"parse": {"externallinks": ["https://science.nasa.gov/x"]}}
    report = author_requested(_Fake(), load_source_registry(), tmp_path / "p", ["How does a kidney work?"], get_json=one, fetcher=fetcher)
    assert report["accepted"] == [] and "fewer than two" in report["rejected"][0]["reason"]


def test_catalog_model_is_used_when_the_question_names_one():
    from factflow.ladder_batch import catalog_model_for
    assert catalog_model_for("How does a kidney clean blood?") == "kidney"
    assert catalog_model_for("How does a ship float?") is None


def test_refrigerator_question_uses_the_catalog_model():
    from factflow.ladder_batch import catalog_model_for
    assert catalog_model_for("How does a refrigerator work?") == "refrigerator"
