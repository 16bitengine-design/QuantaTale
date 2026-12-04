import copy
import json
import re

from factflow.ladder_batch import author_previews, used_preview_urls
from factflow.llm_providers import AllProvidersFailed, ProviderChain
from factflow.research import load_source_registry

P1 = ["A boat floats because the water pushes up on its hull with a force equal to the weight of the water it moves aside.",
      "Cargo placed low in the hull keeps a boat upright because it lowers the weight that could tip it over."]
P2 = ["Ships carry ballast so that they sit steady in rough water and do not roll over.",
      "Ballast is heavy material kept low in a ship so that the vessel stays stable when waves push on it."]


def fetcher(url, publisher):
    body = P1 if "nasa" in url else P2
    return {"final_url": url, "html": "<html><title>T</title><main>" + "".join(f"<p>{p}</p>" for p in body) + "</main></html>",
            "content_type": "text/html"}


DRAFT = {
    "title": "Why a heavy boat does not sink",
    "hook": "If you push a boat onto the water, it just sits there.",
    "rungs": [{
        "problem": "But a gust of wind could tip it over.",
        "fix": {"say": "So you keep the cargo low in the hull.", "show": {"id": "cargo", "action": "add"}},
        "name": "That's the ballast.",
    }],
    "payoff": ["Now the boat stays upright."],
    "callback": "All that for one little boat.",
    "cta": "Send this to a friend who loves boats.",
    "visuals": {"objects": {"cargo": {"shape": "box", "pos": [6, -0.5, -2], "size": [3, 0.6, 1.6], "color": "#8a8f98"}}},
    "claims": [
        {"sentence": "But a gust of wind could tip it over.", "quote": "lowers the weight that could tip it over", "source": 0},
        {"sentence": "So you keep the cargo low in the hull.", "quote": "Cargo placed low in the hull keeps a boat upright", "source": 0},
        {"sentence": "That's the ballast.", "quote": "Ships carry ballast so that they sit steady in rough water", "source": 1},
        {"sentence": "Now the boat stays upright.", "quote": "keeps a boat upright because it lowers the weight", "source": 0},
    ],
}
TOPIC = {"question": "Why does a heavy boat float?", "category": "physics",
         "source_urls": ["https://science.nasa.gov/x", "https://www.noaa.gov/y"]}


class FakeChain(ProviderChain):
    def __init__(self, topics, drafts):
        super().__init__([])
        self.topics, self.drafts = topics, list(drafts)

    def complete_json(self, system, user, **kw):
        self.usage["fake"] = self.usage.get("fake", 0) + 1
        if system.startswith("You propose"):
            return {"topics": self.topics}
        if system.startswith("You write a short educational video script"):
            if not self.drafts:
                raise AllProvidersFailed({"fake": "none left"})
            return copy.deepcopy(self.drafts.pop(0))
        return {"results": [{"i": i, "supported": True} for i in range(len(re.findall(r"SENTENCE:", user)))], "conflicts": []}


def run(tmp_path, chain, **kw):
    return author_previews(chain, load_source_registry(), tmp_path / "previews", fetcher=fetcher, **kw)


def test_an_accepted_topic_gets_its_own_folder_with_script_and_spec(tmp_path):
    report = run(tmp_path, FakeChain([TOPIC], [DRAFT]), count=1)
    assert len(report["accepted"]) == 1 and report["rejected"] == []
    folders = list((tmp_path / "previews").iterdir())
    assert len(folders) == 1
    spec = json.loads((folders[0] / "spec.json").read_text())
    assert (folders[0] / "script.json").exists() and spec["world"] == "harbour" and spec["authored_by"] == "automated_ladder_writer"
    assert all(len(b["phrase"].split()) <= 5 for b in spec["beats"])


def test_previews_never_touch_the_library_or_publishing(tmp_path):
    (tmp_path / "production").mkdir()
    ledger = tmp_path / "production" / "publishing-ledger.json"
    ledger.write_text("{}")
    run(tmp_path, FakeChain([TOPIC], [DRAFT]), count=1)
    assert ledger.read_text() == "{}"
    assert sorted(p.name for p in (tmp_path / "production").iterdir()) == ["publishing-ledger.json"]


def test_a_rejected_draft_writes_nothing_and_is_reported(tmp_path):
    bad = copy.deepcopy(DRAFT)
    for c in bad["claims"]:
        c["quote"] = "words that appear nowhere in any fetched page at all"
    report = run(tmp_path, FakeChain([TOPIC], [bad, bad, bad]), count=1)
    assert report["accepted"] == [] and "quote not found verbatim" in report["rejected"][0]["reason"]
    assert not (tmp_path / "previews").exists() or not list((tmp_path / "previews").iterdir())


def test_fewer_than_two_publishers_is_rejected_before_any_writing(tmp_path):
    one = {**TOPIC, "source_urls": ["https://science.nasa.gov/x"]}
    chain = FakeChain([one], [DRAFT])
    report = run(tmp_path, chain, count=1)
    assert report["accepted"] == [] and "fewer than two" in report["rejected"][0]["reason"] and chain.drafts


def test_a_second_topic_on_the_same_subject_is_not_added(tmp_path):
    report = run(tmp_path, FakeChain([TOPIC, {**TOPIC, "question": "Why do heavy boats float?"}], [DRAFT, DRAFT]), count=2)
    assert len(report["accepted"]) == 1
    assert any("same subject" in r["reason"] for r in report["rejected"])


def test_sources_already_used_by_a_preview_are_not_offered_again(tmp_path):
    run(tmp_path, FakeChain([TOPIC], [DRAFT]), count=1)
    assert used_preview_urls(tmp_path / "previews") == {"https://science.nasa.gov/x", "https://www.noaa.gov/y"}
    seeds = [{"url": "https://science.nasa.gov/x", "group": "NASA"}, {"url": "https://www.noaa.gov/y", "group": "NOAA"}]
    chain = FakeChain([TOPIC], [])
    report = run(tmp_path, chain, count=1, seeds=seeds)
    assert report["accepted"] == [] and "no unused verified pages" in report["note"]


def test_model_outage_is_reported_as_an_error(tmp_path):
    report = run(tmp_path, FakeChain([TOPIC], []), count=1)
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
        return {"video": str(out / "v.mp4"), "duration_seconds": 31.5}

    report = render_previews(root, tmp_path / "videos", render=render)
    assert [r["topic"] for r in report["rendered"]] == ["b-topic"]
    assert report["failed"] == [{"topic": "a-topic", "error": "RuntimeError: Chromium missing"}]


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
    report = run(tmp_path, FakeChain([same], [DRAFT]), count=1)
    reason = report["rejected"][0]["reason"]
    assert "fewer than two independent publisher groups" in reason and "loaded:" in reason and reason.split("loaded:")[1].strip()


def test_a_proposal_from_one_seed_group_is_rejected_before_any_fetch(tmp_path):
    seeds = [{"url": "https://science.nasa.gov/x", "group": "NASA"}, {"url": "https://science.nasa.gov/y", "group": "NASA"},
             {"url": "https://www.noaa.gov/y", "group": "NOAA"}]
    one_group = {**TOPIC, "source_urls": ["https://science.nasa.gov/x", "https://science.nasa.gov/y"]}
    calls = []
    report = author_previews(FakeChain([one_group], [DRAFT]), load_source_registry(), tmp_path / "p", fetcher=lambda u, p: calls.append(u),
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
