import copy
import re

from factflow.ladder_writer import LADDER_SYSTEM, assemble, check_ladder, write_ladder
from factflow.llm_providers import AllProvidersFailed

SOURCES = [
    {"publisher": "Example Science Museum", "title": "Why boats float", "url": "https://museum.example.org/boats",
     "paragraphs": ["A boat floats because the water pushes up on its hull with a force equal to the weight of the water it moves aside.",
                    "Cargo placed low in the hull keeps a boat upright because it lowers the weight that could tip it over."]},
    {"publisher": "Example University", "title": "Ballast", "url": "https://university.example.edu/ballast",
     "paragraphs": ["Ships carry ballast so that they sit steady in rough water and do not roll over."]},
]

DRAFT = {
    "title": "Why a heavy boat does not sink",
    "hook": "If you push a boat onto the water, it just sits there.",
    "rungs": [{
        "problem": "But a boat is heavy, so why does it not sink?",
        "fix": {"say": "So the water pushes up on the hull.", "show": {"id": "hull", "action": "add"}},
        "name": "That's the buoyant force.",
    }, {
        "problem": "But a gust of wind could tip it over.",
        "fix": {"say": "So you keep the cargo low in the hull.", "show": {"id": "cargo", "action": "add"}},
        "name": "That's the ballast.",
    }],
    "payoff": ["Now the boat floats and stays upright."],
    "callback": "All that for one little boat.",
    "cta": "Send this to a friend who loves boats.",
    "visuals": {"world": "harbour", "objects": {
        "hull": {"shape": "box", "pos": [6, -0.1, -2], "size": [5, 1, 2.4], "color": "#c5382c"},
        "cargo": {"shape": "box", "pos": [6, -0.5, -2], "size": [3, 0.6, 1.6], "color": "#8a8f98"}}},
    "claims": [
        {"sentence": "But a boat is heavy, so why does it not sink?", "quote": "A boat floats because the water pushes up on its hull", "source": 0},
        {"sentence": "So the water pushes up on the hull.", "quote": "the water pushes up on its hull with a force equal to the weight", "source": 0},
        {"sentence": "That's the buoyant force.", "quote": "with a force equal to the weight of the water it moves aside", "source": 0},
        {"sentence": "But a gust of wind could tip it over.", "quote": "lowers the weight that could tip it over", "source": 0},
        {"sentence": "So you keep the cargo low in the hull.", "quote": "Cargo placed low in the hull keeps a boat upright", "source": 0},
        {"sentence": "That's the ballast.", "quote": "Ships carry ballast so that they sit steady in rough water", "source": 1},
        {"sentence": "Now the boat floats and stays upright.", "quote": "keeps a boat upright because it lowers the weight", "source": 0},
    ],
}


class FakeChain:
    def __init__(self, drafts, entail=True):
        self.drafts, self.entail, self.calls = list(drafts), entail, []

    def complete_json(self, system, user, **kwargs):
        self.calls.append((system, user))
        if system.startswith("You write a short educational video script"):
            if not self.drafts:
                raise AllProvidersFailed({"fake": "no drafts left"})
            return copy.deepcopy(self.drafts.pop(0))
        count = len(re.findall(r"SENTENCE:", user))
        return {"results": [{"i": i, "supported": self.entail} for i in range(count)], "conflicts": []}


def test_a_well_grounded_draft_is_accepted_and_planned():
    result = write_ladder(FakeChain([DRAFT]), "Why does a heavy boat float?", SOURCES)
    assert result["accepted"], result["problems"]
    assert result["attempts"] == 1 and result["spec"]["world"] == "harbour"
    assert result["spec"]["authored_by"] == "automated_ladder_writer" and "Not complete fact verification" in result["spec"]["source_assessment"]
    assert all(c["source"].startswith("https://") and c["quote"] for c in result["script"]["claims"].values())


def test_a_quote_that_is_not_in_the_source_is_rejected():
    bad = copy.deepcopy(DRAFT)
    bad["claims"][1]["quote"] = "the water always pushes boats up by exactly ten tonnes"
    result = write_ladder(FakeChain([bad, bad, bad]), "q", SOURCES)
    assert not result["accepted"] and any("quote not found verbatim" in p for p in result["problems"])
    assert result["spec"] == {}


def test_a_failed_draft_is_repaired_once_with_the_problems_fed_back():
    bad = copy.deepcopy(DRAFT)
    bad["claims"][3]["quote"] = "a gust of wind will always flip every boat"
    chain = FakeChain([bad, DRAFT])
    result = write_ladder(chain, "q", SOURCES)
    assert result["accepted"] and result["attempts"] == 2
    assert "failed these checks" in chain.calls[1][1] and "quote not found verbatim" in chain.calls[1][1]


def test_unsupported_by_the_second_model_pass_is_rejected():
    result = write_ladder(FakeChain([DRAFT, DRAFT, DRAFT], entail=False), "q", SOURCES)
    assert not result["accepted"] and any("not supported" in p for p in result["problems"])


def test_a_fix_that_changes_nothing_is_rejected_by_the_planner():
    bad = copy.deepcopy(DRAFT)
    del bad["rungs"][0]["fix"]["show"]
    problems, spec = check_ladder(assemble(bad, SOURCES), SOURCES)
    assert spec == {} or problems
    assert any("must 'show'" in p for p in problems)


def test_a_factual_sentence_without_a_quote_is_rejected_but_framing_needs_none():
    bad = copy.deepcopy(DRAFT)
    bad["claims"] = [c for c in bad["claims"] if c["sentence"] != "That's the buoyant force."]
    problems, _ = check_ladder(assemble(bad, SOURCES), SOURCES)
    assert any("no cited quote" in p and "buoyant force" in p for p in problems)
    assert not any("hook" in p.lower() or "Send this" in p for p in problems)


def test_a_name_sentence_needs_no_quote_when_its_label_is_in_a_passage():
    draft = copy.deepcopy(DRAFT)
    draft["claims"] = [c for c in draft["claims"] if c["sentence"] != "That's the ballast."]  # "ballast" is in source 1
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert problems == []


def test_an_invented_name_is_still_refused_without_a_quote():
    draft = copy.deepcopy(DRAFT)
    draft["rungs"][1]["name"] = "That's the quantum keel."
    draft["claims"] = [c for c in draft["claims"] if c["sentence"] != "That's the ballast."]
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any("no cited quote" in p and "quantum keel" in p for p in problems)


def test_no_available_model_is_reported_not_raised():
    result = write_ladder(FakeChain([]), "q", SOURCES)
    assert not result["accepted"] and "no model available" in result["problems"][0]


def test_prompt_lists_every_world_and_states_the_method():
    from factflow.ladder_writer import _system
    text = _system()
    assert "harbour" in text and "valley" in text and "workshop" in text
    assert "WORLDS" not in text and "But" in LADDER_SYSTEM and "So" in LADDER_SYSTEM


def test_cli_writes_files_only_when_accepted(monkeypatch, tmp_path, capsys):
    import json, sys
    from factflow import ladder_writer
    from factflow.cli import main
    sources = tmp_path / "s.json"
    sources.write_text(json.dumps(SOURCES))
    args = ["quantatale", "script-write", "--question", "q", "--sources-file", str(sources),
            "--script-out", str(tmp_path / "script.json"), "--spec-out", str(tmp_path / "spec.json")]
    monkeypatch.setattr(ladder_writer, "write_ladder", lambda chain, q, s: {"accepted": False, "script": {}, "spec": {}, "problems": ["quote not found"], "attempts": 2})
    monkeypatch.setattr(sys, "argv", args)
    assert main() == 1 and not (tmp_path / "script.json").exists() and "REJECTED: quote not found" in capsys.readouterr().err
    monkeypatch.setattr(ladder_writer, "write_ladder", lambda chain, q, s: {"accepted": True, "script": {"title": "t"}, "spec": {"world": "harbour"}, "problems": [], "attempts": 1})
    assert main() == 0 and json.loads((tmp_path / "spec.json").read_text())["world"] == "harbour"
    one = tmp_path / "one.json"
    one.write_text(json.dumps(SOURCES[:1]))
    monkeypatch.setattr(sys, "argv", args[:5] + [str(one)] + args[6:])
    assert main() == 1 and "at least two pages" in capsys.readouterr().err


def test_repair_prompt_shows_the_previous_draft_and_groups_uncited_sentences():
    bad = copy.deepcopy(DRAFT)
    bad["claims"] = [c for c in bad["claims"] if c["sentence"] != "That's the buoyant force."]
    chain = FakeChain([bad, DRAFT])
    result = write_ladder(chain, "q", SOURCES)
    assert result["accepted"] and result["attempts"] == 2
    text = next(u for _, u in chain.calls if "edit it, do not start over" in u)
    assert "Why a heavy boat does not sink" in text            # the previous draft is included
    assert "Sentences with no claim" in text and "buoyant force" in text


def test_a_second_repair_can_still_succeed():
    bad = copy.deepcopy(DRAFT)
    bad["claims"][0]["quote"] = "words that appear nowhere in any fetched page at all"
    result = write_ladder(FakeChain([bad, bad, DRAFT]), "q", SOURCES)
    assert result["accepted"] and result["attempts"] == 3


def test_it_gives_up_after_the_repairs_and_reports_the_last_problems():
    bad = copy.deepcopy(DRAFT)
    bad["claims"][0]["quote"] = "words that appear nowhere in any fetched page at all"
    result = write_ladder(FakeChain([bad, bad, bad, DRAFT]), "q", SOURCES)
    assert not result["accepted"] and result["attempts"] == 3 and "quote not found verbatim" in " ".join(result["problems"])


def test_planned_spec_carries_a_description_with_the_title_keywords_as_first_hashtags():
    from factflow.post_metadata import check_metadata, title_keywords
    problems, spec = check_ladder(assemble(copy.deepcopy(DRAFT), SOURCES), SOURCES)
    assert problems == []
    assert check_metadata(DRAFT["title"], spec["post_description"]) == []
    tags = [t for t in spec["post_description"].split() if t.startswith("#")][:3]
    assert [t.lower() for t in tags] == ["#" + k.replace("-", "") for k in title_keywords(DRAFT["title"])]


def test_a_health_topic_without_a_responsibility_line_is_refused():
    draft = copy.deepcopy(DRAFT)
    draft["title"] = "How your kidney cleans your blood"
    draft.pop("responsibility", None)
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any("responsibility" in p for p in problems)


def test_instruction_style_sentences_about_dangerous_things_are_refused():
    draft = copy.deepcopy(DRAFT)
    draft["hook"] = "Here is how to make a bomb at home."
    draft["responsibility"] = "If you are ever in danger, call emergency services."
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any(p.startswith("unsafe:") for p in problems)


def test_an_everyday_comparison_needs_no_quote_but_a_claim_dressed_as_one_does():
    draft = copy.deepcopy(DRAFT)
    draft["rungs"][0]["more"] = ["Like a straw sinking in a milkshake."]
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert problems == []
    draft["rungs"][0]["more"] = ["Like a straw, it holds 27 thousand wires."]  # a figure: not a pure comparison, so it needs a quote
    problems, _ = check_ladder(assemble(draft, SOURCES), SOURCES)
    assert any("states a figure without citing a claim" in p for p in problems)


class QuotaOutAtEntailment(FakeChain):
    """Writes a good draft, then every provider is out of quota when the entailment check needs a model."""
    def complete_json(self, system, user, **kwargs):
        if not system.startswith("You write a short educational video script"):
            raise AllProvidersFailed({"groq": "HTTP 429", "ovhcloud": "HTTP 429", "cloudflare": "HTTP 429"})
        return super().complete_json(system, user, **kwargs)


def test_running_out_of_quota_during_entailment_is_reported_not_raised():
    result = write_ladder(QuotaOutAtEntailment([DRAFT]), "Why does a heavy boat float?", SOURCES)
    assert not result["accepted"] and result["problems"][0].startswith("no model available")
