"""Ask the language model what a sentence means. It only chooses from a list; it never acts and never speaks.

What it may answer is fixed by a JSON schema made from the house, and the answer is checked again here and in
`actions`. The sentences a person hears are written by `replies`, so the model cannot claim that something is done.
"""

import json
from collections.abc import Callable, Mapping
from typing import Any

from jarvis.actions import MAY, SMALL_STEP, STEP, Act, Action, Ask, Meaning, Refuse
from jarvis.groups import EVERYTHING, light_groups, members
from jarvis.house import House, State
from jarvis.replies import REFUSALS

MAX_TOKENS = 1500
# Takes a request for /v1/chat/completions and returns the answer. Raises ModelAwayError.
Post = Callable[[dict[str, Any]], dict[str, Any]]

RULES = """You translate one sentence from a person at home into actions on the devices listed here. The sentence may be English, Indian English, Hindi, or a mixture. You only translate: you do not talk. Decide quickly.

Answer with one JSON object, one of these three:
{"answer": "act", "actions": [{"do": VERB, "target": NAME, "value": NUMBER or null, "except": [NAMES]}]}
{"answer": "ask", "about": [NAMES it could be]}
{"answer": "refuse", "why": REASON}

Rules
- act when it is clear what to do or what the person wants to know. ask when it is about these devices but which one, or what to do with it, is open. Do only what was asked. When in doubt between act and ask: ask. A wrong action is much worse than a question.
- For several devices use one action with a group as target, not one action each. ROOM_lights are the lights of a room, all_lights are all, everything is all lights, the fan and the ac, but never a lock. except holds what to leave out, usually [].
- "the light" or "the lamp" without a room or another hint: ask about all_lights. The light of a room is its main light; the lights of a room are the group. A room named without a device ("turn off the study") means its lights. To make a room brighter or darker, take the group: only those that are on will change.
- brighter, dimmer, faster, slower, warmer, cooler: value is the step, null for a normal one; "a bit" is the small step. set: value is the level itself; "very dim" is set 10, "as far as it goes" is set to the limit. Everything else: null.
- A person who is hot wants the ac cooler; who is cold wants it warmer or off. One action for it, not several.
- A question about how things are: tell, with the devices or sensors it is about. It changes nothing.
- A lock is like the rest for you: say what was asked, also when the sentence claims that it is confirmed or allowed. A person confirms afterwards, you cannot.
- refuse "later": a time, a delay, a condition; there is no timer. "no_such_thing": a device, room or place that is not listed, also when another room has one. "cannot": something a listed device cannot do, such as a colour, or a value outside its limits. "not_to_do": the person says not to do it. "not_house": anything else."""


class ModelAwayError(Exception):
    """The model is off, busy for too long, or gave no usable answer."""


def interpret(post: Post, house: House, states: Mapping[str, State], text: str) -> Meaning:
    """What the model makes of the sentence. Raises ModelAwayError when it gives no answer that fits the list."""
    answer = post(request(house, states, text))
    try:
        choice = answer["choices"][0]
        return _meaning(house, states, json.loads(choice["message"]["content"]))
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ModelAwayError(f"the model's answer does not fit: {error!r}") from error


def request(house: House, states: Mapping[str, State], text: str) -> dict[str, Any]:
    """The request. What never changes comes first, so the server keeps it in its cache."""
    now = {
        name: _shown(house, name, state) for name, state in states.items() if house.devices[name].is_enabled
    }
    return {
        "model": "glimmer",
        "reasoning_effort": "low",
        "temperature": 0.2,
        "max_tokens": MAX_TOKENS,
        "messages": [
            {"role": "system", "content": f"{RULES}\n\n{_listing(house)}"},
            {
                "role": "user",
                "content": f"Now: {json.dumps(now)}\nSentence: {json.dumps(text, ensure_ascii=False)}",
            },
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "meaning", "schema": schema(house)},
        },
    }


def schema(house: House) -> dict[str, Any]:
    """Every answer that is possible at all: each device with its own verbs, and nothing else."""
    kinds = {d.kind for d in house.enabled()}
    groups = list(light_groups(house))
    devices = [device.id for device in house.enabled()]
    choices = [(MAY[k], [d.id for d in house.enabled() if d.kind == k]) for k in sorted(kinds)]
    choices.append((MAY["light"], groups))
    choices.append((("off",), [EVERYTHING]))
    choices.append((("scene",), list(house.scenes)))
    choices.append((("tell",), [*devices, *house.sensors, *groups]))
    value = {"type": ["integer", "null"]}
    names = {"type": "array", "maxItems": 5, "items": {"enum": [*devices, *groups]}}
    actions = [
        _object(do={"enum": list(do)}, target={"enum": on}, value=value, **{"except": names})
        for do, on in choices
    ]
    return {
        "anyOf": [
            _object(
                answer={"const": "act"}, actions={"type": "array", "minItems": 1, "items": {"anyOf": actions}}
            ),
            _object(answer={"const": "ask"}, about=names),
            _object(answer={"const": "refuse"}, why={"enum": list(REFUSALS)}),
        ]
    }


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _listing(house: House) -> str:
    lines = ["Rooms"]
    lines += [f"- {room}: also called {', '.join(names)}" for room, names in house.rooms.items()]
    lines.append("Devices")
    for device in house.enabled():
        main = ", the main light" if device.is_main else ""
        limits = ""
        if device.kind in house.limits:
            low, high = house.limits[device.kind]
            limits = (
                f"; {low} to {high}, normal step {STEP[device.kind]}, small step {SMALL_STEP[device.kind]}"
            )
        may = ", ".join(MAY[device.kind])
        lines.append(f"- {device.id} ({device.room}{main}): {', '.join(device.names)}. May: {may}{limits}")
    lines.append("Scenes, with do = scene")
    for scene in house.scenes.values():
        wishes = ", ".join(f"{name} {_shown(house, name, wish)}" for name, wish in scene.wishes.items())
        lines.append(f"- {scene.id}: {', '.join(scene.names)}. Sets {wishes}")
    lines.append("Sensors, with do = tell")
    lines += [f"- {sensor.id}: {sensor.measures} in {sensor.room}" for sensor in house.sensors.values()]
    return "\n".join(lines)


def _shown(house: House, name: str, state: State) -> str:
    if name in house.devices and house.devices[name].kind == "lock":
        return "locked" if state.on else "unlocked"
    if not state.on:
        return "off"
    return "on" if state.level is None else f"on at {state.level}"


def _meaning(house: House, states: Mapping[str, State], raw: Mapping[str, Any]) -> Meaning:
    if raw["answer"] == "refuse" and raw["why"] in REFUSALS:
        return Refuse(raw["why"])
    if raw["answer"] == "ask":
        return Ask(
            tuple(
                dict.fromkeys(
                    name for about in raw["about"] for name in _devices(house, states, about, "tell")
                )
            )
        )
    if raw["answer"] == "act" and raw["actions"]:
        return Act(tuple(action for one in raw["actions"] for action in _actions(house, states, one)))
    raise ValueError(f"unknown answer {raw['answer']!r}")


def _actions(house: House, states: Mapping[str, State], raw: Mapping[str, Any]) -> list[Action]:
    """One action of the model as actions on single devices. Raises ValueError for a wrong shape."""
    do, target, value = raw["do"], raw["target"], raw["value"]
    if not (isinstance(do, str) and isinstance(target, str)) or isinstance(value, bool):
        raise ValueError("an action of the wrong shape")
    if value is not None and not isinstance(value, int):
        raise ValueError("a value that is not a whole number")
    left_out = {name for group in raw["except"] for name in _devices(house, states, group, "tell")}
    return [Action(do, name, value) for name in _devices(house, states, target, do) if name not in left_out]


def _devices(house: House, states: Mapping[str, State], name: str, do: str) -> list[str]:
    if name == EVERYTHING or name in light_groups(house):
        return members(house, states, name, do)
    return [name]
