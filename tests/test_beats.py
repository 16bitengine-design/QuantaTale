import pytest

from factflow.beats import check_beats, validate_beats

NARRATION = ("If you light a drop of gasoline inside a can, it explodes. But a piston only pushes once. "
             "So you add valves that open and close. At three thousand RPM it fires twenty five times a second.")  # beats use <= 5 words


def beat(phrase, role, oid, action="add", camera="hold", **extra):
    return {"phrase": phrase, "role": role, "object": {"id": oid, "action": action}, "camera": camera, **extra}


def good_spec():
    return {"narration": NARRATION, "beats": [
        beat("If you light a drop", "hook", "can"),
        beat("a piston only pushes once", "problem", "can", "change", "push_in"),
        beat("So you add valves", "solution", "valves", "add", "orbit"),
        beat("twenty five times a second", "payoff", "gauge", "add",
             overlay={"kind": "counter", "text": "25 / second", "source": "https://example.org/engine"}),
    ]}


def test_valid_storyboard_has_no_problems():
    assert check_beats(good_spec()) == []
    validate_beats(good_spec())


def test_missing_beats_and_non_hook_opening_are_reported():
    assert check_beats({"narration": NARRATION}) == ["Spec has no 'beats' list."]
    spec = good_spec()
    spec["beats"][0]["role"] = "setup"
    assert any("hook" in p for p in check_beats(spec))


def test_phrase_must_be_short_and_come_from_the_narration():
    spec = good_spec()
    spec["beats"][0]["phrase"] = "If you light a drop of"  # six words: over the five-word caption limit
    spec["beats"][2]["phrase"] = "So you add something never said by the narrator at all today"
    problems = check_beats(spec)
    assert any("beat 1" in p and "words" in p for p in problems)
    assert any("beat 3" in p and "words" in p for p in problems)
    spec = good_spec()
    spec["beats"][2]["phrase"] = "So you add pistons"
    assert any("contiguous" in p for p in check_beats(spec))


def test_objects_persist_and_cannot_be_changed_before_they_exist():
    spec = good_spec()
    spec["beats"][1]["object"] = {"id": "ghost", "action": "change"}
    assert any("ghost" in p for p in check_beats(spec))
    spec = good_spec()
    spec["beats"][2]["object"]["id"] = "can"  # adding something already in the scene
    assert any("already in the scene" in p for p in check_beats(spec))


def test_every_problem_needs_a_solution_that_changes_the_scene():
    spec = good_spec()
    spec["beats"][2]["role"] = "payoff"
    assert any("beat 2" in p and "solution" in p for p in check_beats(spec))
    spec = good_spec()
    spec["beats"][2]["object"]["action"] = "remove"
    spec["beats"][2]["object"]["id"] = "can"
    assert any("beat 2" in p and "solution" in p for p in check_beats(spec))
    spec = good_spec()
    spec["beats"] = spec["beats"][:2]  # ends on an unanswered problem
    assert any("beat 2" in p for p in check_beats(spec))


def test_numeric_overlays_must_cite_a_source():
    spec = good_spec()
    del spec["beats"][3]["overlay"]["source"]
    assert any("needs an https 'source'" in p for p in check_beats(spec))
    spec = good_spec()
    spec["beats"][3]["overlay"] = {"kind": "sparkle", "text": "x"}
    assert any("overlay kind" in p for p in check_beats(spec))


def test_validate_beats_raises_with_all_problems():
    spec = good_spec()
    spec["beats"][0]["camera"] = "teleport"
    with pytest.raises(ValueError, match="camera"):
        validate_beats(spec)
