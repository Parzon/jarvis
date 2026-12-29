"""Everything Jarvis says. Short, true, and written here, never by the model."""

from collections.abc import Mapping, Sequence

from jarvis.house import LEVEL_NAME, House, State

REFUSALS = {
    "no_such_thing": "There is no such thing in this house that I can control.",
    "cannot": "It cannot do that.",
    "later": "I can only do things now. I have no timers and cannot wait for something to happen.",
    "not_to_do": "Fine, I leave it as it is.",
    "not_house": "I only look after the lights, the fan, the air conditioner and the front door.",
}
MODEL_AWAY = "I did not understand that with my fixed phrases, and the language model is not answering. Say it simply, like: bedroom light off."
TOO_LONG = "Say one short sentence, please."
CANCELLED = "Fine, I leave it as it is."
TOO_LATE = "That question is over. Please ask me again."
ONLY_A_TAP = "For this a spoken yes is not enough. Please tap the button."
NOTHING_WAITS = "There is nothing waiting for a yes."


def done(house: House, changed: Mapping[str, State], already: Mapping[str, State]) -> str:
    """What was changed, after it was seen to be so."""
    if not changed:
        if len(already) == 1:
            name, state = next(iter(already.items()))
            return f"{_the(house, name)} is {_how(house, name, state)} already."
        return "Everything is so already."
    if len(changed) <= 3:
        return _sentence(house, changed)
    if len({state.on for state in changed.values()}) == 1:
        return f"Done. {len(changed)} things are {'on' if next(iter(changed.values())).on else 'off'}."
    return f"Done. {len(changed)} things are set."


def told(house: House, states: Mapping[str, State], values: Mapping[str, float], names: Sequence[str]) -> str:
    """How things are, read from the house."""
    parts = []
    for name in names:
        if name in house.sensors:
            sensor = house.sensors[name]
            room = house.rooms[sensor.room][0]
            unit = " degrees" if sensor.unit == "°C" else " percent"
            known = f"{values[name]:g}{unit}" if name in values else "not known now"
            parts.append(f"the {sensor.measures} in the {room} is {known}")
        else:
            how = f"is {_how(house, name, states[name])}" if name in states else "is not answering"
            parts.append(f"{_the(house, name).lower()} {how}")
    return _capital(_joined(parts)) + "." if parts else "No light is on."


def question(house: House, about: Sequence[str]) -> str:
    """Ask what was meant."""
    lights = {light.id for light in house.lights()}
    if len(about) > 4 and set(about) <= lights:
        return "Which light? Say a room or a lamp, or say all."
    if 0 < len(about) <= 4:
        return (
            f"What shall I do, and with what: {_joined([_the(house, name).lower() for name in about], 'or')}?"
        )
    return "What do you mean? Say the device and what to do, like: fan off."


def confirmation(house: House, wishes: Mapping[str, State]) -> str:
    """Ask for the yes that only a person can give."""
    parts = [
        f"{'lock' if state.on else 'unlock'} {_the(house, name).lower()}" for name, state in wishes.items()
    ]
    return f"Shall I {_joined(parts)}?"


def not_changed(house: House, missing: Mapping[str, State]) -> str:
    """The home did not do what was asked. No part of it, heard alone, may sound as if it had."""
    return f"I could not {_deeds(house, missing)}."


def not_known(house: House, wishes: Mapping[str, State]) -> str:
    """The connection broke after the request was sent. The same care as in not_changed."""
    return f"I lost the connection to your home and do not know whether I could {_deeds(house, wishes)}."


def _deeds(house: House, wishes: Mapping[str, State]) -> str:
    if len(wishes) > 3:
        return f"change all {len(wishes)} things"
    return _joined([_deed(house, name, wish) for name, wish in wishes.items()], "or")


def _deed(house: House, name: str, wish: State) -> str:
    kind, called = house.devices[name].kind, _the(house, name).lower()
    if kind == "lock":
        return f"{'lock' if wish.on else 'unlock'} {called}"
    if not wish.on or wish.level is None:
        return f"switch {'on' if wish.on else 'off'} {called}"
    unit = f"speed {wish.level}" if kind == "fan" else f"{wish.level} {LEVEL_NAME[kind]}"
    return f"set {called} to {unit}"


def _sentence(house: House, states: Mapping[str, State]) -> str:
    return (
        _capital(_joined([f"{_the(house, n).lower()} is {_how(house, n, s)}" for n, s in states.items()]))
        + "."
    )


def _the(house: House, name: str) -> str:
    called = house.devices[name].names[0]
    return f"The {called}"


def _how(house: House, name: str, state: State) -> str:
    kind = house.devices[name].kind
    if kind == "lock":
        return "locked" if state.on else "unlocked"
    if not state.on:
        return "off"
    if state.level is None:
        return "on"
    return {
        "light": f"at {state.level} percent",
        "fan": f"at speed {state.level}",
        "ac": f"on at {state.level} degrees",
    }[kind]


def _joined(parts: Sequence[str], word: str = "and") -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} {word} {parts[-1]}"


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]
