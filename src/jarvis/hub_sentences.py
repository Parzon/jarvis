"""The simple commands as Home Assistant's own sentences, for when the server is out of reach.

They are made from the same names, words, limits and steps as Jarvis's fixed phrases, and they run on the hub alone.
Nothing sensitive is in them: whoever stands in the room can say them, and so can a television.
"""

import json
from typing import Any

from jarvis.actions import DIMMEST, SMALL_STEP, STEP
from jarvis.house import Device, House
from jarvis.virtual_home import entity, scene_configuration
from jarvis.words import VERBS

LANGUAGE = "en"  # Hindi words in Latin letters come through an English pipeline
WAIT_SECONDS = 3
PLEASE = "[please|kindly|can you|could you]"
DO = "[karo|kar do|kar dena|karna|do]"
SMALL = "(a bit|a little|slightly|thoda)"

Template = dict[str, Any]


def files(house: House) -> dict[str, str]:
    """What belongs into the configuration folder of the hub, by its place in there."""
    return {
        f"custom_sentences/{LANGUAGE}/jarvis.yaml": sentences(house),
        "packages/jarvis.yaml": package(house),
    }


def sentences(house: House) -> str:
    """The file custom_sentences/en/jarvis.yaml, as JSON, which is also YAML."""
    whole = {
        "language": LANGUAGE,
        "intents": {n: {"data": d} for n, d in _sentences().items()},
        "lists": _lists(house),
    }
    return _file(whole)


def package(house: House) -> str:
    """The file packages/jarvis.yaml: what the sentences do, and the scenes."""
    return _file(
        {
            "intent_script": scripts(house),
            "scene": [scene_configuration(house, name) for name in house.scenes],
        }
    )


def _file(whole: Template) -> str:
    head = "# Made by jarvis from home/house.toml. Change that file, not this one.\n"
    return head + json.dumps(whole, indent=1, ensure_ascii=False) + "\n"


def _said(verb: str) -> str:
    return "(" + "|".join(word for word, meaning in VERBS.items() if meaning == verb) + ")"


def _sentences() -> dict[str, list[Template]]:
    """What can be said. Every one of them must mean the same to `phrases`: a test says all of them to both."""
    turn, to = "(turn|switch|put)", "(to|at)"
    return {
        "JarvisOn": _switching("on", "{on_target:target}"),
        "JarvisOff": _switching("off", "{off_target:target}"),
        "JarvisLightLevel": [
            {
                "sentences": [
                    f"{PLEASE} (set|put|turn|dim) [the] {{light_target:target}} {to} {{percent:level}} (percent|%) [please]",
                    f"{PLEASE} (set|put) [the] {{light_target:target}} {to} {{percent:level}} [please]",
                    "[the] {light_target:target} [to|at] {percent:level} [percent|%]",
                ]
            }
        ],
        "JarvisFanSpeed": [
            {
                "sentences": [
                    f"{PLEASE} (set|put) [the] {{fan_target:target}} (to|on) [speed] {{speed:level}} [please]",
                    f"[the] {{fan_target:target}} [speed] {{speed:level}} [pe] {DO}",
                    f"{{fan_target:target}} ko {{speed:level}} pe {DO}",
                ]
            }
        ],
        "JarvisAcLevel": [
            {
                "sentences": [
                    f"{PLEASE} (set|put|keep) [the] {{ac_target:target}} (to|at|on) {{degrees:level}} [degrees] [please]",
                    "[the] {ac_target:target} [on|to] {degrees:level} [degrees]",
                    f"{{ac_target:target}} [ko] {{degrees:level}} pe [set] {DO}",
                ]
            }
        ],
        "JarvisLightMove": _moving(
            "light", "{light_target:target}", _said("brighter"), "(dim|dimmer|darker)"
        ),
        "JarvisFanMove": _moving("fan", "{fan_target:target}", _said("faster"), _said("slower")),
        "JarvisAcMove": [
            *_moving("ac", "{ac_target:target}", _said("warmer"), _said("cooler")),
            *[
                {
                    "sentences": [f"{PLEASE} make it {size} {word}"],
                    "slots": {"way": way, "step": step, "target": "ac"},
                }
                for way, word in ((1, _said("warmer")), (-1, _said("cooler")))
                for size, step in (("", STEP["ac"]), (SMALL, SMALL_STEP["ac"]))
            ],
        ],
        "JarvisScene": [
            {
                "sentences": [
                    "[start|activate] {scene_name:target} [mode|scene] [please]",
                    "(i am|i'm) {scene_name:target}",
                ]
            }
        ],
        "JarvisEverythingOff": [
            {"sentences": [f"{turn} off everything", f"{turn} everything off", "everything off"]}
        ],
    }


def _switching(verb: str, target: str) -> list[Template]:
    word = _said(verb)
    return [
        {
            "sentences": [
                f"{PLEASE} (turn|switch|put) {verb} [the] {target} [please]",
                f"{PLEASE} (turn|switch|put) [the] {target} {verb} [please]",
                f"[the] {target} [ko] {word} {DO}",
                f"{verb} [the] {target}",
            ]
        }
    ]


def _moving(kind: str, target: str, up: str, down: str) -> list[Template]:
    return [
        {
            "sentences": [
                f"{PLEASE} [make] [the] {target} {size} {word} {DO}",
                f"{PLEASE} {word} [the] {target} {size}",
            ],
            "slots": {"way": way, "step": step},
        }
        for way, word in ((1, up), (-1, down))
        for size, step in (("", STEP[kind]), (SMALL, SMALL_STEP[kind]))
    ]


def _lists(house: House) -> dict[str, Any]:
    simple = [device for device in house.enabled() if not device.is_sensitive]
    lights = [_value(d.names, [d]) for d in simple if d.kind == "light"]
    for room, names in house.rooms.items():
        here = sorted(
            house.lights(room), key=lambda light: not light.is_main
        )  # the main one first, see _light_move
        if here:
            called = "(" + "|".join(names) + ")"
            lights.append({"in": f"{called} [ki|ka] light", "out": entity(here[0])})
            lights.append({"in": f"[all] [the] {called} [ki] lights", "out": ",".join(map(entity, here))})
    every = {"in": "(all [the]|sab) lights", "out": ",".join(entity(light) for light in house.lights())}
    fans = [_value(d.names, [d]) for d in simple if d.kind == "fan"]
    acs = [_value(d.names, [d]) for d in simple if d.kind == "ac"]
    result: dict[str, Any] = {
        "light_target": lights,
        "fan_target": fans,
        "ac_target": acs,
        "on_target": [*lights, every, *fans, *acs],
        "off_target": [*lights, every, *fans, *acs],
        "scene_name": [
            {"in": _any(scene.names), "out": f"scene.{scene.id}"} for scene in house.scenes.values()
        ],
    }
    limits = {"percent": "light", "speed": "fan", "degrees": "ac"}
    ranges = {
        name: {"range": {"from": house.limits[k][0], "to": house.limits[k][1]}} for name, k in limits.items()
    }
    return {name: {"values": values} for name, values in result.items()} | ranges


def _value(names: tuple[str, ...], devices: list[Device]) -> Template:
    return {"in": _any(names), "out": ",".join(map(entity, devices))}


def _any(names: tuple[str, ...]) -> str:
    return names[0] if len(names) == 1 else f"({'|'.join(names)})"


def scripts(house: House) -> dict[str, Template]:
    """What each sentence does: ask for a state, wait until it is so, and say "done" only then."""
    low, high = house.limits["ac"]
    speeds = house.limits["fan"][1]
    ac = next((entity(d) for d in house.enabled() if d.kind == "ac"), "")
    everything = ",".join(entity(d) for d in house.enabled() if not d.is_sensitive)
    to_level = "{{ target.split(',') }}"
    move_light = (
        "{% set now = (state_attr(repeat.item, 'brightness') or 0) / 2.55 %}"
        f"{{{{ [now + step, 100] | min | round if way > 0 else [now, [now - step, {DIMMEST}] | max] | min | round }}}}"
    )
    fan_now = f"((state_attr(target, 'percentage') or 0) * {speeds} / 100)"
    fan_next = f"{{{{ ([[{fan_now} + (0 if is_state(target, 'off') else way * step), 1] | max, {speeds}] | min * 100 / {speeds}) | round }}}}"
    ac_step = f"(0 if is_state('{ac}', 'off') else way * step)"
    ac_next = f"{{{{ [[state_attr('{ac}', 'temperature') + {ac_step}, {low}] | max, {high}] | min }}}}"
    burning = "{% set on = target.split(',') | select('is_state', 'on') | list %}{{ on or (target.split(',')[:1] if way > 0 else []) }}"
    level_is = {
        "light": "(((state_attr(one, 'brightness') or 0) / 2.55) | round) == level | int",
        "fan": f"(((state_attr(one, 'percentage') or 0) * {speeds} / 100) | round) == level | int",
        "ac": "state_attr(one, 'temperature') == level | int and not is_state(one, 'off')",
    }
    return {
        "JarvisOn": _checked(_call("homeassistant.turn_on", to_level), "not is_state(one, 'off')"),
        "JarvisOff": _checked(_call("homeassistant.turn_off", to_level), "is_state(one, 'off')"),
        "JarvisLightLevel": _checked(
            _call("light.turn_on", to_level, brightness_pct="{{ level }}"), level_is["light"]
        ),
        "JarvisFanSpeed": _checked(
            _call("fan.turn_on", to_level, percentage=f"{{{{ level | int * 100 // {speeds} }}}}"),
            level_is["fan"],
        ),
        "JarvisAcLevel": _checked(
            _call("climate.set_temperature", to_level, temperature="{{ level }}", hvac_mode="cool"),
            level_is["ac"],
        ),
        "JarvisLightMove": _told(
            {
                "repeat": {
                    "for_each": burning,
                    "sequence": [_call("light.turn_on", "{{ repeat.item }}", brightness_pct=move_light)],
                }
            }
        ),
        # what is off gets stronger by being switched on, and stays off when it should get weaker
        "JarvisFanMove": _told(
            _only_if("way > 0 or not is_state(target, 'off')"),
            _call("fan.turn_on", "{{ target }}", percentage=fan_next),
        ),
        "JarvisAcMove": _told(
            _only_if(f"way < 0 or not is_state('{ac}', 'off')"),
            _call("climate.set_temperature", ac, temperature=ac_next, hvac_mode="cool"),
        ),
        "JarvisScene": _told(_call("scene.turn_on", "{{ target }}")),
        "JarvisEverythingOff": _checked(
            _call("homeassistant.turn_off", everything.split(",")), "is_state(one, 'off')", everything
        ),
    }


def _call(action: str, target: str | list[str], **data: Any) -> Template:
    return {"action": action, "target": {"entity_id": target}} | ({"data": data} if data else {})


def _checked(call: Template, is_so: str, targets: str = "") -> Template:
    """Do it, and say so when every target reports it, at the latest after WAIT_SECONDS."""
    those = f"'{targets}'" if targets else "target"
    count = f"{{% set ns = namespace(open=0) %}}{{% for one in {those}.split(',') %}}{{% if not ({is_so}) %}}"
    count += "{% set ns.open = ns.open + 1 %}{% endif %}{% endfor %}"
    wait = {"wait_template": count + "{{ ns.open == 0 }}", "timeout": {"seconds": WAIT_SECONDS}}
    text = count + "{{ 'Done.' if ns.open == 0 else 'I asked, but it did not happen.' }}"
    return {"action": [call, wait], "speech": {"text": text}}


def _only_if(test: str) -> Template:
    return {"condition": "template", "value_template": f"{{{{ {test} }}}}"}


def _told(*steps: Template) -> Template:
    return {"action": list(steps), "speech": {"text": "All right."}}
