"""The entry for the orchestrator's registry, made from the same words and names the fixed phrases know."""

import json
import re
from collections.abc import Iterable

from jarvis.house import House
from jarvis.words import FILLERS, NUMBERS, SEPARATORS, SMALL, UNITS, VAGUE, VERBS

EXAMPLES = (
    "bedroom light off",
    "make the living room a bit darker",
    "set the AC to 24 degrees",
    "pankha band karo",
    "good night",
    "is the front door locked?",
    "unlock the front door",
)
GAP = r"[ ,.!?]*"


def entry(house: House) -> str:
    """docs/agent.toml. Each phrase is a regular expression for a whole sentence, in small or large letters."""
    values = {
        "id": "home",
        "name": "Jarvis",
        "command": ["jarvis", "agent"],
        "good_for": "The home: lights, fan, air conditioner, front door, scenes such as movie or good night, and how warm it is",
        "examples": list(EXAMPLES),
        "phrases": phrase_patterns(house),
        "slow": False,
        "enabled": True,
    }
    head = "# The suggested entry for agents.toml. Made by `jarvis entry`, do not edit it here.\n"
    head += "# `phrases` are regular expressions: match the whole sentence and ignore the case (Python: re.fullmatch, re.I).\n"
    lines = [f"{name} = {_shown(value)}" for name, value in values.items()]
    return head + "\n[[agent]]\n" + "\n".join(lines) + "\n"


def phrase_patterns(house: House) -> list[str]:
    """Commands, questions, scenes. Like the fixed phrases, they fit only when every word is known."""
    devices = [name for device in house.devices.values() for name in device.names]
    rooms = [name for names in house.rooms.values() for name in names]
    things = _one_of(
        [
            *devices,
            *rooms,
            "light",
            "lights",
            "lamp",
            "lamps",
            "batti",
            "everything",
            "cooler",
            "warmer",
            "colder",
        ]
    )
    known = [*devices, *rooms, *VERBS, *VAGUE, *UNITS, *SMALL, *NUMBERS, *FILLERS, "to", "at", "pe", "by"]
    words = _one_of([*known, *(word for word in SEPARATORS if word.isalpha())])
    asked = r"(?:is|are) (?:the )?" + _one_of(devices) + r" (?:on|off|locked|unlocked|running)"
    measured = (
        r"(?:what(?:'s| is) )?(?:the )?(?:temperature|humidity)(?: (?:in|of) (?:the )?"
        + _one_of(rooms)
        + ")?"
    )
    scenes = _one_of(name for scene in house.scenes.values() for name in scene.names)
    return [
        rf"(?=.*\b{things}\b)(?:(?:{words}\b|\d{{1,3}} ?%?){GAP})+",
        rf"(?:{asked}|which lights are on|{measured}){GAP}",
        rf"(?:start |activate |i'm |i am )?{scenes}(?: mode| scene)?(?: please)?{GAP}",
    ]


def _one_of(names: Iterable[str]) -> str:
    ordered = sorted(
        set(names), key=lambda name: (-len(name), name)
    )  # the longest first, or "a" would hide "ac"
    return f"(?:{'|'.join(re.escape(name).replace(chr(92) + ' ', ' ') for name in ordered)})"


def _shown(value: object) -> str:
    if isinstance(value, list) and len(value) > 2:
        return "[\n" + "".join(f"  {json.dumps(one)},\n" for one in value) + "]"
    return json.dumps(value)
