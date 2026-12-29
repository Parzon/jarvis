"""Fixed phrases: sentences understood without a model.

The rule that keeps this safe: every word must be known. One unknown word ("don't", "after", "except"),
and the sentence is not understood here. It is never half understood.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from jarvis.actions import DOWN, MAY, SMALL_STEP, UP, Act, Action, Ask, Meaning
from jarvis.groups import ALL_LIGHTS, EVERYTHING, RELATIVE, members
from jarvis.house import House, State
from jarvis.words import FILLERS, NUMBERS, SEPARATORS, SMALL, UNITS, VAGUE, VERBS, plain

ABOUT_WEAKER = {"light": "dimmer", "fan": "slower", "ac": "cooler"}
ABOUT_STRONGER = {"light": "brighter", "fan": "faster", "ac": "warmer"}
SCENE_WORDS = {
    "start",
    "activate",
    "mode",
    "scene",
    "time",
    "on",
    "i",
    "am",
    "im",
    "the",
    "please",
    "jarvis",
    "hey",
}


@dataclass
class Heard:
    """The known words of one part of a sentence, sorted by what they are."""

    verbs: set[str] = field(default_factory=set)
    devices: list[str] = field(default_factory=list)
    rooms: list[str] = field(default_factory=list)
    nouns: set[str] = field(default_factory=set)  # light, lights, lamp, it, all, everything
    units: set[str] = field(default_factory=set)
    number: int | None = None
    is_small: bool = False
    is_set_to: bool = False  # the number came after "to", "at", "pe": a level, not a step
    is_perhaps_time: bool = False  # "at 7"
    is_level: bool = False  # it stands where a level stands, not like the "one" in "one light"

    def has_target(self) -> bool:
        return bool(self.devices or self.rooms or self.nouns & {"lights", "everything"})


class _NotKnownError(Exception):
    """A word, or a mixture of words, that the fixed phrases do not cover."""


def understand(house: House, states: Mapping[str, State], text: str) -> Meaning | None:
    """The meaning of a fixed phrase, or None when this is not one."""
    words = plain(text)
    if not words:
        return None
    scene = _scene(house, words)
    if scene:
        return Act((Action("scene", scene),))
    told = _question(house, states, words)
    if told:
        return Act(tuple(Action("tell", name) for name in told))
    try:
        return _command(house, states, words)
    except _NotKnownError:
        return None


def completed(house: House, text: str, answer: str) -> str:
    """The sentence that needed a question, together with the answer to it."""
    names = {name for device in house.devices.values() for name in device.names}
    said = f" {' '.join(plain(answer))} "
    kept = plain(text)
    if any(
        f" {name} " in said for name in names
    ):  # "the light" + "desk lamp": the vague word has been replaced
        kept = [word for word in kept if word not in VAGUE]
    return f"{' '.join(kept)} {said.strip()}"


def _scene(house: House, words: Sequence[str]) -> str | None:
    for scene in house.scenes.values():
        for name in scene.names:
            rest = f" {' '.join(words)} ".replace(f" {name} ", " ", 1).split()
            if len(rest) < len(words) and set(rest) <= SCENE_WORDS:
                return scene.id
    return None


def _question(house: House, states: Mapping[str, State], words: Sequence[str]) -> list[str]:
    """Which things a plain question is about: "is the fan on", "what is the temperature in the study"."""
    text = " ".join(word for word in words if word not in ("the", "please", "in", "of", "currently", "now"))
    device = re.fullmatch(r"(?:is|are) (.+?) (?:on|off|locked|unlocked|running)", text)
    if device:
        return [d.id for d in house.devices.values() if device[1] in d.names]
    if text in ("which lights are on", "what lights are on"):
        return [light.id for light in house.lights() if light.id in states and states[light.id].on]
    measure = re.fullmatch(
        r"(?:what is |whats |how much is )?(temperature|humidity) ?(.*?)(?: temperature)?", text
    )
    if measure:
        room = _room_called(house, measure[2])
        if room or not measure[2]:
            return [
                s.id for s in house.sensors.values() if s.measures == measure[1] and room in (None, s.room)
            ]
    return []


def _room_called(house: House, name: str) -> str | None:
    return next((room for room, names in house.rooms.items() if name in names), None)


def _command(house: House, states: Mapping[str, State], words: Sequence[str]) -> Meaning:
    parts = [part for part in _split(words) if part]
    verbs = {VERBS[word] for part in parts for word in part if word in VERBS}
    if len(parts) > 1 and len(verbs) <= 1 and not _several_numbers(parts):  # "kitchen and hall lights off"
        return _meaning(house, states, _hear(house, [word for part in parts for word in part]))
    heard = [_hear(house, part) for part in parts]
    if len(heard) > 1 and not all(part.has_target() for part in heard):
        raise _NotKnownError
    meanings = [_meaning(house, states, part) for part in heard]
    actions: list[Action] = []
    for meaning in meanings:
        if not isinstance(meaning, Act):
            return meaning
        actions += meaning.actions
    if not actions:
        raise _NotKnownError
    return Act(tuple(actions))


def _split(words: Sequence[str]) -> list[list[str]]:
    parts: list[list[str]] = [[]]
    for word in words:
        if word in SEPARATORS:
            parts.append([])
        else:
            parts[-1].append(word)
    return parts


def _several_numbers(parts: Sequence[Sequence[str]]) -> bool:
    with_number = [part for part in parts if any(word.isdigit() or word in NUMBERS for word in part)]
    # "fan on, bedroom light 20": one verb and one number, yet two wishes
    return len(with_number) > 1 or (
        bool(with_number) and any(set(p) & set(VERBS) for p in parts if p not in with_number)
    )


def _hear(house: House, words: Sequence[str]) -> Heard:
    """Sort every word. Raises _NotKnownError at the first one that is not in the lists."""
    names = {tuple(n.split()): ("room", room) for room, called in house.rooms.items() for n in called}
    rooms_with_light = {f"{' '.join(name)} light" for name in names}  # "kitchen light" is a room and a noun
    names |= {
        tuple(n.split()): ("device", d.id)
        for d in house.devices.values()
        for n in d.names
        if n not in rooms_with_light
    }
    longest = max(len(name) for name in names)
    left = [word for word in words if word not in FILLERS]
    heard = Heard()
    at = 0
    while at < len(left):
        length = next((n for n in range(longest, 0, -1) if tuple(left[at : at + n]) in names), 0)
        if length:
            what, name = names[tuple(left[at : at + length])]
            (heard.devices if what == "device" else heard.rooms).append(name)
            at += length
            continue
        _sort_word(heard, left, at)
        at += 1
    return heard


def _sort_word(heard: Heard, words: Sequence[str], at: int) -> None:
    word = words[at]
    number = int(word) if word.isdigit() and len(word) < 5 else NUMBERS.get(word)
    if number is not None:
        if heard.number is not None:
            raise _NotKnownError
        heard.number = number
        before, after = (words[at - 1] if at else ""), (words[at + 1] if at + 1 < len(words) else "")
        heard.is_set_to = before in ("to", "at") or after == "pe"
        heard.is_level = heard.is_set_to or not after or after in UNITS
        heard.is_perhaps_time = before == "at"
    elif word in VERBS:
        heard.verbs.add(VERBS[word])
    elif word in VAGUE:
        heard.nouns.add(VAGUE[word])
    elif word in UNITS:
        heard.units.add(UNITS[word])
    elif word in SMALL:
        heard.is_small = True
    elif word not in ("to", "at", "pe", "by"):
        raise _NotKnownError


def _meaning(house: House, states: Mapping[str, State], heard: Heard) -> Meaning:
    verb = _verb(heard)
    targets = _targets(house, states, heard, verb)
    if not targets:
        return Ask(_could_be(house, heard))
    actions = []
    for name in targets:
        action = _action(house, name, verb, heard)
        actions.append(action)
    return Act(tuple(actions))


def _verb(heard: Heard) -> str:
    """The one thing to do, or "set" for a number. "on 24" and "down to 30" are set."""
    verbs = heard.verbs - {"on"} if heard.verbs == {"on", "max"} else heard.verbs
    moving = {"up", "down", *UP, *DOWN}
    if heard.is_level and (verbs <= {"on"} or (heard.is_set_to and verbs <= moving)):
        return "set"
    if len(verbs) != 1 or (heard.number is not None and not verbs <= moving):
        raise _NotKnownError
    return next(iter(verbs))


def _targets(house: House, states: Mapping[str, State], heard: Heard, verb: str) -> list[str]:
    """The devices meant. Empty when the sentence names none and a question is needed."""
    nouns, rooms, devices = heard.nouns, heard.rooms, list(dict.fromkeys(heard.devices))
    is_named = bool(devices or rooms)
    if {"light", "lights"} <= nouns or (nouns & {"it", "lamp"} and (is_named or "lights" in nouns)):
        raise _NotKnownError  # "the hall light and the kitchen lights": which is which is lost by now
    if "everything" in nouns:
        if verb != "off" or is_named:
            raise _NotKnownError
        return members(house, states, EVERYTHING, verb)
    if nouns & {"light", "lights"}:
        return _with_lights(house, states, heard, verb)
    if not is_named and nouns <= {"it"} and verb in ("cooler", "warmer", "faster", "slower"):
        fitting = [d.id for d in house.devices.values() if verb in MAY[d.kind]]
        return fitting if len(fitting) == 1 else []
    if "all" in nouns or (rooms and any(house.devices[d].room not in rooms for d in devices)):
        raise _NotKnownError  # "the kitchen fan", when the fan is in another room
    if rooms and not devices:
        if _light_verb(verb) not in RELATIVE:
            raise _NotKnownError  # "turn off the bedroom": the lights, or everything?
        return [name for room in rooms for name in _lights(house, states, room, heard, verb)]
    return devices


def _with_lights(house: House, states: Mapping[str, State], heard: Heard, verb: str) -> list[str]:
    """The devices named, and the lights of the rooms named, or all lights."""
    if not heard.rooms and "all" not in heard.nouns:
        if heard.devices:
            raise _NotKnownError
        return []
    rooms: list[str | None] = [*heard.rooms] or [None]
    found = [name for room in rooms for name in _lights(house, states, room, heard, verb)]
    return list(dict.fromkeys(heard.devices + found))


def _lights(
    house: House, states: Mapping[str, State], room: str | None, heard: Heard, verb: str
) -> list[str]:
    lights = house.lights(room)
    if not lights:
        raise _NotKnownError
    main = [light.id for light in lights if light.is_main]
    group = members(house, states, f"{room}_lights" if room else ALL_LIGHTS, _light_verb(verb))
    is_one = "light" in heard.nouns and "all" not in heard.nouns
    if is_one and (_light_verb(verb) not in RELATIVE or set(main) & set(group)):
        return main
    return group


def _light_verb(verb: str) -> str:
    return {"up": "brighter", "down": "dimmer"}.get(verb, verb)


def _action(house: House, name: str, verb: str, heard: Heard) -> Action:
    kind = house.devices[name].kind
    if kind == "lock":
        return Action(_lock_verb(verb, heard), name)
    fits = {"light": {"percent", "brightness"}, "fan": {"speed"}, "ac": {"degree", "temperature"}}[kind]
    if not heard.units <= fits:
        raise _NotKnownError
    if heard.is_perhaps_time and "on" in heard.verbs and not heard.units and kind != "ac":
        raise _NotKnownError  # "turn on the light at 7" is not 7 percent
    if verb in ("on", "off", "set"):
        return Action(verb, name, heard.number if verb == "set" else None)
    if verb == "open":
        return Action("on", name)
    if verb in ("max", "close"):
        if verb == "max" and kind == "ac":
            raise _NotKnownError
        return Action("set", name, 100 if kind == "light" else 5) if verb == "max" else Action("off", name)
    if verb in ("up", "down"):
        if kind == "ac" and not heard.units:
            raise _NotKnownError  # "turn the AC up": colder or warmer? people mean both
        verb = (ABOUT_STRONGER if verb == "up" else ABOUT_WEAKER)[kind]
    if verb not in (ABOUT_STRONGER[kind], ABOUT_WEAKER[kind]):
        raise _NotKnownError
    return Action(verb, name, heard.number or (SMALL_STEP[kind] if heard.is_small else None))


def _lock_verb(verb: str, heard: Heard) -> str:
    if (
        len(heard.devices) != 1
        or heard.nouns
        or heard.rooms
        or heard.units
        or verb not in ("lock", "unlock", "open")
    ):
        raise _NotKnownError
    return "lock" if verb == "lock" else "unlock"


def _could_be(house: House, heard: Heard) -> tuple[str, ...]:
    if heard.nouns & {"light", "lights", "lamp"} or heard.verbs & {"brighter", "dimmer"}:
        return tuple(light.id for light in house.lights())
    return tuple(d.id for d in house.devices.values() if not d.is_sensitive)
