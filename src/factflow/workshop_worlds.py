"""The world menu (docs/reference-videos.md, section 2).

Every video lives in **one world chosen for its subject** and never leaves it. A spec picks one with
``"world": "valley"``; the default is ``workshop``, so existing specs are unchanged.

Python knows how the camera may move in each world (limits, opening shot); the three.js page
(``web/workshop_scene.html``) knows how to draw it. Both sides must list the same names, which a test checks.

The camera shot is ``(azimuth degrees, distance, height)`` around the focused object.
"""
from __future__ import annotations

from typing import Any

DEFAULT_WORLD = "workshop"

WORLDS: dict[str, dict[str, Any]] = {
    "workshop": {
        "label": "Warm low-poly workshop",
        "best_for": "machines and mechanisms, small objects you can hold, how things work inside",
        "default_shot": (25.0, 5.5, 1.6),
        "limits": {"az": (-55.0, 70.0), "dist": (2.6, 9.0), "height": (0.9, 4.5)},  # walls behind and to the left
    },
    "valley": {
        "label": "Low-poly river valley with a layered cutaway",
        "best_for": "bridges, dams, tunnels, foundations, water and ground: anything built in, under or across land and water",
        "default_shot": (14.0, 26.0, 6.0),  # portrait frames are narrow, so the camera stands well back
        "limits": {"az": (-60.0, 60.0), "dist": (8.0, 52.0), "height": (2.5, 26.0)},  # in front of the cut face (z=4)
    },
    "harbour": {
        "label": "Toy harbour with an underwater cutaway",
        "best_for": "ships, boats, ports, buoyancy, tides, anything floating, diving or sitting in water",
        "default_shot": (16.0, 30.0, 6.0),
        "limits": {"az": (-60.0, 60.0), "dist": (8.0, 56.0), "height": (2.5, 28.0)},  # in front of the cut face (z=4)
    },
    "street": {
        "label": "City street cut away to its road layers",
        "best_for": "roads, traffic, lights, cables, pipes, signs, buildings, anything in a town or city",
        "default_shot": (16.0, 30.0, 6.0),
        "limits": {"az": (-60.0, 60.0), "dist": (8.0, 56.0), "height": (2.5, 28.0)},  # in front of the cut face (z=4)
    },
    "rooftop": {
        "label": "Rooftop against a skyline, cut away to the roof layers",
        "best_for": "roofs, rain and drains, antennas, tanks, solar panels, wind, heat, skyscrapers, anything high up in a city",
        "default_shot": (16.0, 28.0, 7.0),
        "limits": {"az": (-60.0, 60.0), "dist": (8.0, 52.0), "height": (2.5, 26.0)},  # in front of the cut face (z=4)
    },
    "organ": {
        "label": "Dark stage for a whole organ or body system, magnified parts beside it",
        "best_for": "kidney, heart, lungs, liver, stomach, bladder, blood vessels, any organ and how its parts work",
        "default_shot": (4.0, 22.0, 6.0),
        "limits": {"az": (-45.0, 45.0), "dist": (6.0, 40.0), "height": (1.0, 20.0)},
    },
    "stage": {
        "label": "Plain dark-blue stage for a machine or device shown as named parts, nothing else in the frame",
        "best_for": "microwave oven, engine, dam, solar panel, any machine or device explained as a set of parts",
        "default_shot": (4.0, 22.0, 6.0),
        "limits": {"az": (-45.0, 45.0), "dist": (6.0, 70.0), "height": (1.0, 20.0)},
    },
    "kitchen": {
        "label": "Bright home kitchen: checker floor, tiled wall, window, shelf, lamp, plant, counter",
        "best_for": "household machines and appliances at real size: fridge, freezer, oven, microwave, kettle, washing machine, dishwasher, food and cooking",
        "default_shot": (10.0, 38.0, 8.0),
        "limits": {"az": (-30.0, 30.0), "dist": (6.0, 70.0), "height": (1.0, 30.0)},
    },
    "macro": {
        "label": "Realistic illustrated tissue close-up, cut away through skin, fat and muscle",
        "best_for": "the body, skin, muscle, nerves, senses, pain, blood, cells, health and anything too small or too deep to see",
        "default_shot": (12.0, 15.0, 4.0),
        "limits": {"az": (-50.0, 50.0), "dist": (5.0, 34.0), "height": (1.5, 16.0)},  # in front of the cut face (z=4)
    },
}


# Words that point at a world. Used only when a script does not name its world; an explicit choice always wins.
KEYWORDS: dict[str, tuple[str, ...]] = {
    "valley": ("bridge", "river", "dam", "tunnel", "foundation", "canyon", "valley", "soil", "bedrock", "flood"),
    "street": ("road", "street", "traffic", "city", "town", "pavement", "sidewalk", "lamp", "streetlight", "pothole", "asphalt", "junction", "crossing", "building"),
    "rooftop": ("roof", "rooftop", "skyscraper", "antenna", "chimney", "skyline", "tower", "satellite dish", "gutter", "drain", "solar panel", "rainwater"),
    "organ": ("kidney", "nephron", "heart", "lung", "liver", "stomach", "bladder", "artery", "vein", "organ", "ureter", "glomerulus"),
    "kitchen": ("kitchen", "fridge", "refrigerator", "freezer", "oven", "microwave", "toaster", "kettle", "dishwasher", "washing machine", "blender", "stove", "cooking"),
    "stage": (),
    "macro": ("skin", "muscle", "nerve", "blood", "cell", "eyelid", "tissue", "body", "bone", "brain", "pain", "touch", "immune"),
    "harbour": ("ship", "boat", "sail", "ocean", "sea", "port", "harbour", "harbor", "float", "sink", "cargo", "buoyan", "tide", "submarine"),
}


def suggest_world(text: str) -> str:
    """The world whose keywords appear most in ``text``; the workshop when none match (ties go to registry order)."""
    lowered = text.lower()
    scores = {name: sum(lowered.count(word) for word in words) for name, words in KEYWORDS.items()}
    best = max(scores.values(), default=0)
    return next((name for name, n in scores.items() if n == best), DEFAULT_WORLD) if best else DEFAULT_WORLD


def world_names() -> list[str]:
    return list(WORLDS)


def world_of(spec: dict[str, Any]) -> str:
    return str(spec.get("world", DEFAULT_WORLD))


def check_world(spec: dict[str, Any]) -> list[str]:
    name = spec.get("world", DEFAULT_WORLD)
    if name not in WORLDS:
        return [f"world must be one of {', '.join(WORLDS)}, got '{name}'."]
    return []


def clamp_shot(world: str, shot: tuple[float, float, float]) -> tuple[float, float, float]:
    lim = WORLDS[world]["limits"]
    az, dist, height = shot
    return (max(lim["az"][0], min(lim["az"][1], az)), max(lim["dist"][0], min(lim["dist"][1], dist)),
            max(lim["height"][0], min(lim["height"][1], height)))
