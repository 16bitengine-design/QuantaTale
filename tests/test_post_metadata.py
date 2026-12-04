import copy

from factflow.post_metadata import build_description, check_metadata, hashtag, title_keywords
from factflow.script_ladder import is_sensitive


def test_keywords_skip_question_and_glue_words_and_keep_order():
    assert title_keywords("How does a microwave heat food?") == ["microwave", "heat", "food"]
    assert title_keywords("Why your two-stroke engine needs oil mixed in") == ["two-stroke", "engine", "needs"]


def test_hashtag_capitalises_each_part():
    assert hashtag("microwave") == "#Microwave" and hashtag("two-stroke") == "#TwoStroke"


def test_description_has_every_keyword_and_the_first_three_hashtags_are_the_keywords():
    title = "How does a microwave heat food?"
    desc = build_description(title, "Invisible waves shake the water inside your dinner.", [("Energy.gov", "https://energy.gov/x")])
    assert check_metadata(title, desc) == []
    assert desc.split("#", 1)[1].startswith("Microwave #Heat #Food")  # the first hashtags, in title order
    for word in ("microwave", "heat", "food"):
        assert word in desc.lower().split("#")[0]  # named in the text before the tags, not only as a tag


def test_a_missing_keyword_is_added_in_a_lead_in_and_a_bad_description_is_caught():
    title = "How does a microwave heat food?"
    assert build_description(title, "Waves shake water.").startswith("About microwave, heat and food.")
    problems = check_metadata(title, "Waves shake water. #Food #Heat")
    assert any("first three hashtags" in p for p in problems) and any("'microwave' is missing" in p for p in problems)


def test_a_title_with_fewer_than_three_keywords_is_flagged():
    assert any("at least three" in p for p in check_metadata("Why do we sneeze?", "x"))


def test_body_drug_and_weapon_topics_are_sensitive_but_a_dam_is_not():
    for text in ("How your kidney cleans blood", "How a gun fires a bullet", "What opium does to the brain", "Why we sneeze"):
        assert is_sensitive(text), text
    assert not is_sensitive("How a canal lock lifts a boat")
