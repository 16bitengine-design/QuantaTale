"""A complete, grounded, reference-shaped script in three parts, for the writer and batch tests (fictional example sources)."""
from __future__ import annotations

import copy
import re
from typing import Any

from factflow.ladder_writer import merge_parts
from factflow.llm_providers import AllProvidersFailed, ProviderChain

S0 = [
    "A boat floats because the water pushes up on its hull with a force equal to the weight of the water it moves aside.",
    "Steel is much denser than water, but a hull is mostly air, so the whole ship weighs less than the water it displaces.",
    "A wide hull spreads the weight of a boat over a large area of water, so the boat sits higher.",
    "Cargo placed low in the hull keeps a boat upright because it lowers the weight that could tip it over.",
    "The keel is a long fin along the bottom of the hull that stops a boat sliding sideways in the water.",
    "A rudder at the back of the boat turns the boat by pushing the water to one side.",
]
S1 = [
    "Ships carry ballast so that they sit steady in rough water and do not roll over.",
    "A propeller spins in the water and pushes it backwards, which pushes the ship forwards.",
    "The deck is the flat top of the hull that keeps water out and gives the crew a place to work.",
    "An anchor is a heavy hook that digs into the seabed and holds a ship in place against the wind.",
    "A ship's engine burns about 200 tons of fuel a day on a long voyage.",
    "A large container ship can carry more than 20,000 containers across the ocean.",
]
SOURCES = [
    {"publisher": "Example Science Museum", "title": "Why boats float", "url": "https://museum.example.org/boats", "paragraphs": S0},
    {"publisher": "Example University", "title": "Ships", "url": "https://university.example.edu/ships", "paragraphs": S1},
]


def _c(sentence: str, quote: str, source: int) -> dict[str, Any]:
    return {"sentence": sentence, "quote": quote, "source": source}


def _rung(problem, fix, show, name=None, more=()):
    r: dict[str, Any] = {"problem": problem, "fix": {"say": fix, "show": {"id": show, "action": "add"}}}
    if name:
        r["name"] = name
    if more:
        r["more"] = list(more)
    return r


OPENING = {
    "title": "Why a heavy steel boat does not sink",
    "hook": "If you press a bowl onto the water, you've got a boat.",
    "visuals": {"world": "harbour", "objects": {
        "hull": {"shape": "box", "pos": [6, -0.1, -2], "size": [5, 1, 2.4], "color": "#c5382c"},
        "water": {"shape": "box", "pos": [6, -0.6, -2], "size": [9, 0.4, 5], "color": "#3d7fc4"},
        "cargo": {"shape": "box", "pos": [6, -0.5, -2], "size": [3, 0.6, 1.6], "color": "#8a8f98"},
        "keel": {"shape": "box", "pos": [6, -1.0, -2], "size": [4, 0.8, 0.2], "color": "#555b66"},
        "rudder": {"shape": "box", "pos": [3.4, -0.7, -2], "size": [0.2, 1, 0.9], "color": "#555b66"},
        "propeller": {"shape": "cylinder", "pos": [3.6, -1.0, -2], "size": [0.8, 0.2, 0.8], "color": "#e0a020"},
        "deck": {"shape": "box", "pos": [6, 0.5, -2], "size": [4.6, 0.15, 2.2], "color": "#b9b4aa"},
        "anchor": {"shape": "cone", "pos": [9.4, -1.0, -2], "size": [0.6, 1, 0.6], "color": "#3a3f48"},
        "engine": {"shape": "cylinder", "pos": [5, 0.1, -2], "size": [1.2, 0.8, 1.2], "color": "#4f6fa0"}}},
    "rungs": [
        _rung("But steel is much denser than water.", "So a hull that is mostly air weighs less than the water it moves.", "hull",
              "That's the hull.", ["Like a bowl floating in a sink."]),
        _rung("But the whole boat still needs something to hold it up.", "So the water pushes up on the hull with a force equal to the weight it moves aside.", "water",
              None, ["Like a snowshoe on soft snow."]),
        _rung("But cargo could tip the boat over.", "So cargo placed low in the hull keeps the boat upright.", "cargo",
              "That's the ballast.", ["Like a weight at the bottom of a toy."]),
    ],
    "claims": [
        _c("But steel is much denser than water.", "Steel is much denser than water, but a hull is mostly air", 0),
        _c("So a hull that is mostly air weighs less than the water it moves.", "so the whole ship weighs less than the water it displaces", 0),
        _c("But the whole boat still needs something to hold it up.", "A boat floats because the water pushes up on its hull", 0),
        _c("So the water pushes up on the hull with a force equal to the weight it moves aside.", "the water pushes up on its hull with a force equal to the weight of the water", 0),
        _c("But cargo could tip the boat over.", "it lowers the weight that could tip it over", 0),
        _c("So cargo placed low in the hull keeps the boat upright.", "Cargo placed low in the hull keeps a boat upright", 0),
    ],
}
MIDDLE = {
    "rungs": [
        _rung("But the wind can push a boat sideways.", "So a long fin on the bottom stops it sliding sideways.", "keel",
              "That's the keel.", ["Like a fin on a surfboard."]),
        _rung("But a boat also has to turn.", "So a rudder at the back pushes the water to one side.", "rudder",
              "That's the rudder.", ["Like dragging one oar to steer."]),
        _rung("But something has to push the ship forward.", "So a propeller pushes the water backwards.", "propeller",
              "That's the propeller.", ["Like a fan pushing air."]),
    ],
    "claims": [
        _c("But the wind can push a boat sideways.", "stops a boat sliding sideways in the water", 0),
        _c("So a long fin on the bottom stops it sliding sideways.", "a long fin along the bottom of the hull that stops a boat sliding sideways", 0),
        _c("But a boat also has to turn.", "turns the boat by pushing the water to one side", 0),
        _c("So a rudder at the back pushes the water to one side.", "A rudder at the back of the boat turns the boat by pushing the water", 0),
        _c("But something has to push the ship forward.", "pushes it backwards, which pushes the ship forwards", 1),
        _c("So a propeller pushes the water backwards.", "A propeller spins in the water and pushes it backwards", 1),
    ],
}
ENDING = {
    "rungs": [
        _rung("But waves keep trying to flood the hull.", "So the deck keeps water out of the hull.", "deck",
              "That's the deck.", ["Like a lid on a pot."]),
        _rung("But wind can push a ship off its place.", "So an anchor digs into the seabed and holds the ship.", "anchor",
              "That's the anchor.", ["Like a tent peg in the ground."]),
        _rung("But a big ship burns a lot of fuel.", "So the engine burns about 200 tons of fuel a day on a long voyage.", "engine",
              None, ["A large container ship can carry more than 20,000 containers across the ocean.", "Like a thirsty truck on a highway."]),
    ],
    "payoff": ["A ship does not float in spite of its size, it floats because most of it is air."],
    "callback": "So what is the simplest boat you could build?",
    "cta": "Follow us and send this to that friend who loves ships.",
    "claims": [
        _c("But waves keep trying to flood the hull.", "keeps water out and gives the crew a place to work", 1),
        _c("So the deck keeps water out of the hull.", "the flat top of the hull that keeps water out", 1),
        _c("But wind can push a ship off its place.", "holds a ship in place against the wind", 1),
        _c("So an anchor digs into the seabed and holds the ship.", "heavy hook that digs into the seabed and holds a ship in place", 1),
        _c("But a big ship burns a lot of fuel.", "burns about 200 tons of fuel a day on a long voyage", 1),
        _c("So the engine burns about 200 tons of fuel a day on a long voyage.", "burns about 200 tons of fuel a day on a long voyage", 1),
        _c("A large container ship can carry more than 20,000 containers across the ocean.", "can carry more than 20,000 containers across the ocean", 1),
        _c("A ship does not float in spite of its size, it floats because most of it is air.", "a hull is mostly air, so the whole ship weighs less than the water it displaces", 0),
    ],
}


def parts() -> list[dict[str, Any]]:
    return [copy.deepcopy(OPENING), copy.deepcopy(MIDDLE), copy.deepcopy(ENDING)]


def full_draft() -> dict[str, Any]:
    return merge_parts(parts())


PASS_OF = {"PART 1 OF 3": 0, "PART 2 OF 3": 1, "PART 3 OF 3": 2}


class FakeChain(ProviderChain):
    """Writer calls are answered from per-pass queues (first item of each, then repairs); entailment says supported."""

    def __init__(self, queues=None, entail=True, topics=None):
        super().__init__([])
        self.queues = queues if queues is not None else [[p] for p in parts()]
        self.entail, self.topics, self.calls = entail, topics, []

    def complete_json(self, system, user, **kwargs):
        self.usage["fake"] = self.usage.get("fake", 0) + 1
        self.calls.append((system, user))
        if system.startswith("You propose"):
            return {"topics": self.topics}
        if system.startswith("You write one part"):
            n = next(i for key, i in PASS_OF.items() if key in system)
            if not self.queues[n]:
                raise AllProvidersFailed({"fake": "no drafts left"})
            q = self.queues[n]
            return copy.deepcopy(q.pop(0) if len(q) > 1 else q[0])
        count = len(re.findall(r"SENTENCE:", user))
        return {"results": [{"i": i, "supported": self.entail} for i in range(count)], "conflicts": []}
