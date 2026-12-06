from factflow.research import load_source_registry
from factflow.topic_discovery import discover_sources, keywords, relevance, wikipedia_leads

REG = load_source_registry()
PARA = ["A microwave oven heats food by sending microwaves into the cooking chamber of the oven.",
        "The magnetron makes the microwaves and the waves make water molecules in food spin and warm up."]


def api(url):
    if "list=search" in url:
        return {"query": {"search": [{"title": "Microwave oven"}]}}
    return {"parse": {"externallinks": ["//www.energy.gov/a", "https://www.mayoclinic.org/b", "https://spam.example.com/c",
                                          "https://www.fda.gov/d", "https://www.nasa.gov/off"]}}


def fetcher(url, publisher):
    body = "".join(f"<p>{p}</p>" for p in (PARA if "nasa" not in url else ["Rockets burn fuel to leave the planet and reach orbit around it."] * 2))
    return {"html": f"<html><title>t</title><body>{body}</body></html>", "final_url": url}


def test_keywords_drop_filler():
    assert keywords("How does a microwave oven work?") == ["microwave", "oven"]


def test_leads_are_collected_from_wikipedia_references():
    assert "https://www.energy.gov/a" in wikipedia_leads("microwave oven", api)


def test_discovery_keeps_relevant_registered_pages_in_two_groups():
    r = discover_sources("How does a microwave oven work?", REG, get_json=api, fetcher=fetcher)
    assert len(r["groups"]) >= 2
    assert all("spam.example" not in s["url"] and "nasa" not in s["url"] for s in r["sources"])


def test_discovery_reports_api_failure_instead_of_guessing():
    def boom(url):
        raise OSError("blocked")
    r = discover_sources("microwave oven", REG, get_json=boom, fetcher=fetcher)
    assert r["sources"] == [] and "lead search failed" in r["notes"][0]


def test_relevance_scores_topic_words():
    page = {"title": "x", "paragraphs": PARA}
    assert relevance(page, ["microwave", "oven"]) == 1.0 and relevance(page, ["volcano"]) == 0.0


def test_vocabulary_ranks_mechanism_pages_first():
    from factflow.topic_discovery import lead_vocabulary, mechanism_hits

    def wiki(url):
        if "prop=extracts" in url:
            return {"query": {"pages": {"1": {"extract": "A refrigerator uses a compressor. The compressor drives refrigerant through the condenser and the condenser sheds heat."}}}}
        return api(url)
    vocab = lead_vocabulary("How does a refrigerator work?", wiki)
    assert "compressor" in vocab and "condenser" in vocab and "refrigerator" not in vocab
    assert mechanism_hits({"paragraphs": ["the compressor and condenser"]}, vocab) == 2


def test_owner_pages_and_suggested_pages_join_the_leads():
    class Chain:
        def complete_json(self, system, user, **kw):
            return {"urls": ["https://www.energy.gov/suggested", "http://insecure.example/x", "https://spam.example.com/q"]}
    def empty(url):
        return {"query": {"search": []}}
    r = discover_sources("How does a microwave oven work?", REG, get_json=empty, fetcher=fetcher,
                         extra_urls=["https://www.mayoclinic.org/mine"], chain=Chain())
    assert {"MAYO_CLINIC", "DOE"} <= set(r["groups"])


def test_a_failing_suggestion_call_is_ignored():
    class Broken:
        def complete_json(self, *a, **k):
            raise RuntimeError("quota")
    r = discover_sources("How does a microwave oven work?", REG, get_json=api, fetcher=fetcher, chain=Broken())
    assert len(r["groups"]) >= 2
