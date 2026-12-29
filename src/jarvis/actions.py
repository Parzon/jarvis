"""The gate. Every wish, whoever had it, becomes a plan here or is refused here."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from jarvis.house import LEVEL_NAME, Device, House, State

# The short list of what may be done to each kind of thing. A verb that is not here does not exist.
MAY = {
    "light": ("on", "off", "set", "brighter", "dimmer"),
    "fan": ("on", "off", "set", "faster", "slower"),
    "ac": ("on", "off", "set", "warmer", "cooler"),
    "lock": ("lock", "unlock"),
}
UP = ("brighter", "faster", "warmer")
DOWN = ("dimmer", "slower", "cooler")
STEP = {"light": 30, "fan": 1, "ac": 2}
SMALL_STEP = {"light": 20, "fan": 1, "ac": 1}
DIMMEST = 10  # "darker" never goes below this, or a light would look switched off


class NotAllowedError(Exception):
    """This may not or cannot be done. The message is a sentence for a person."""


@dataclass(frozen=True)
class Action:
    """One wish: do this to that. `value` is a level for set, a step for brighter and the like."""

    do: str
    target: str
    value: int | None = None


@dataclass(frozen=True)
class Act:
    """The sentence was understood as these actions."""

    actions: tuple[Action, ...]


@dataclass(frozen=True)
class Ask:
    """The sentence could mean several things. `about` are the devices it could be."""

    about: tuple[str, ...] = ()


@dataclass(frozen=True)
class Refuse:
    """The sentence asks for something this house cannot do. `why` is a key of replies.REFUSALS."""

    why: str


Meaning = Act | Ask | Refuse


@dataclass
class Plan:
    """What will be done now, what waits for a person's yes, and what is to be told."""

    changes: dict[str, State] = field(default_factory=dict)
    to_confirm: dict[str, State] = field(default_factory=dict)
    tell: list[str] = field(default_factory=list)


def plan(house: House, states: Mapping[str, State], actions: Sequence[Action]) -> Plan:
    """Turn actions into exact wanted states, or raise NotAllowedError. One bad action stops all of them.

    The result holds absolute states, so carrying it out twice changes nothing.
    A device that is as wanted already is in the plan too: the caller compares.
    """
    result = Plan()
    switched: dict[str, str] = {}
    for action in actions:
        if action.target in house.devices and not house.devices[action.target].is_enabled:
            raise NotAllowedError(f"I cannot reach the {house.devices[action.target].names[0]} from here.")
        if action.do == "scene" and action.target in house.scenes:
            result.changes.update(house.scenes[action.target].wishes)
        elif action.do == "tell" and (action.target in house.devices or action.target in house.sensors):
            result.tell.append(action.target)
        elif action.target in house.devices and action.do in MAY[house.devices[action.target].kind]:
            device = house.devices[action.target]
            if device.id not in states:
                raise NotAllowedError(f"The {device.names[0]} is not answering.")
            earlier = switched.setdefault(device.id, action.do)
            if earlier != action.do and (device.kind == "lock" or "off" in (earlier, action.do)):
                raise NotAllowedError(f"That says two different things about the {device.names[0]}.")
            wishes = result.to_confirm if device.is_sensitive else result.changes
            before = states[device.id]
            planned = result.changes.get(device.id)
            if planned:
                before = State(planned.on, before.level if planned.level is None else planned.level)
            wishes[device.id] = _wanted(house, device, before, action)
        else:
            raise NotAllowedError("That is not something I may do.")
    if result.to_confirm and (result.changes or result.tell):
        raise NotAllowedError("Ask for the lock on its own, please.")
    return result


def _wanted(house: House, device: Device, before: State, action: Action) -> State:
    if device.kind == "lock":
        return State(action.do == "lock")
    if action.do in ("on", "off"):
        return State(action.do == "on", before.level if action.do == "on" and before.on else None)
    low, high = house.limits[device.kind]
    if action.do == "set":
        if action.value == 0 and device.kind != "ac":
            return State(False)
        if action.value is None or not low <= action.value <= high:
            unit = LEVEL_NAME[device.kind]
            raise NotAllowedError(
                f"The {device.names[0]} goes from {low} to {high}{'' if unit == 'speed' else ' ' + unit}."
            )
        return State(True, action.value)
    return _moved(device, before, action, low, high)


def _moved(device: Device, before: State, action: Action, low: int, high: int) -> State:
    step = STEP[device.kind] if action.value is None else action.value
    if step <= 0:
        raise NotAllowedError("I did not understand by how much.")
    if not before.on:  # something that is off gets stronger by being switched on, and cannot get weaker
        return State(action.do in ("brighter", "faster", "cooler"))
    if before.level is None:
        raise NotAllowedError(f"The {device.names[0]} does not say how it is set now.")
    if action.do in UP:
        return State(True, max(before.level, min(high, before.level + step)))
    floor = DIMMEST if device.kind == "light" else low
    return State(True, min(before.level, max(floor, before.level - step)))
