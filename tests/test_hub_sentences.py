"""The hub's sentences and Jarvis's fixed phrases must mean the same. Here every sentence is said to both."""

import itertools
import json
import random
import re

import pytest

from jarvis.actions import Act, plan
from jarvis.home import agrees
from jarvis.house import State
from jarvis.hub_sentences import package, sentences
from jarvis.phrases import understand

PIECE = re.compile(r"[()\[\]|]|[^()\[\]|]+")


def spoken(template):
    """Every way to say a template: (one|of these), [or nothing]."""
    pieces = PIECE.findall(template)

    def alternatives(at):
        found, line = [], [""]
        while at < len(pieces) and pieces[at] not in ")]":
            if pieces[at] == "|":
                found += line
                line = [""]
            elif pieces[at] in "([":
                inner, end = alternatives(at + 1)
                inner = inner + [""] if pieces[at] == "[" else inner
                line = [a + b for a, b in itertools.product(line, inner)]
                at = end
            else:
                line = [a + pieces[at] for a in line]
            at += 1
        return found + line, at

    return [" ".join(one.split()) for one in alternatives(0)[0]]


def read(text):
    return json.loads(text.split("\n", 1)[1])


def all_said(house):
    """(intent, slots, sentence) for every template and name; numbers and long mixtures are sampled."""
    made = read(sentences(house))
    luck = random.Random(1)
    for intent, blocks in made["intents"].items():
        for block in blocks["data"]:
            for template in block["sentences"]:
                name = re.search(r"\{(\w+):target\}", template)
                values = made["lists"][name[1]]["values"] if name else [{"in": "", "out": None}]
                forms = spoken(template)
                for value in values:
                    called = luck.choice(spoken(value["in"]))
                    for form in luck.sample(forms, min(len(forms), 40)):
                        slots = {"target": value["out"], **block.get("slots", {})}
                        text = re.sub(r"\{\w+:target\}", called, form)
                        number = re.search(r"\{(\w+):level\}", text)
                        if number:
                            limits = made["lists"][number[1]]["range"]
                            slots["level"] = luck.randint(limits["from"], limits["to"])
                            text = text.replace(number[0], str(slots["level"]))
                        yield intent, slots, text


def wanted(house, intent, slots):
    """What the hub's script does with these slots, for the intents that name a state."""
    names = [one.split(".")[1] for one in (slots["target"] or "x.x").split(",")]
    if intent == "JarvisOn":
        return {name: State(True) for name in names}
    if intent == "JarvisOff":
        return {name: State(False) for name in names}
    if intent.endswith("Level") or intent == "JarvisFanSpeed":
        return {name: State(True, slots["level"]) for name in names}
    if intent == "JarvisScene":
        return dict(house.scenes[names[0]].wishes)
    return {device.id: State(False) for device in house.enabled() if not device.is_sensitive}


def test_every_sentence_of_the_hub_means_the_same_to_jarvis(house_today):
    house, count = house_today, 0
    for intent, slots, text in all_said(house):
        meaning = understand(house, house.start, text)
        assert isinstance(meaning, Act), f"{intent}: {text!r} gives {meaning}"
        if intent.endswith("Move"):
            assert all(
                (a.do in ("brighter", "faster", "warmer")) == (slots["way"] > 0) for a in meaning.actions
            ), text
            assert {a.value for a in meaning.actions} <= {None, slots["step"]}, text
        else:
            changes = plan(house, house.start, meaning.actions).changes
            wishes = wanted(house, intent, slots)
            assert set(changes) == set(wishes), text
            assert all(
                agrees(State(c.on, c.level or wishes[n].level), wishes[n]) for n, c in changes.items()
            ), text
        count += 1
    assert count > 1000


def test_nothing_sensitive_is_in_the_hubs_files(house):
    """Not even when the lock is enabled for Jarvis."""
    for text in (sentences(house), package(house)):
        assert "lock" not in text
        assert "front_door" not in text


def test_every_sentence_has_a_script(house_today):
    assert set(read(sentences(house_today))["intents"]) == set(read(package(house_today))["intent_script"])


@pytest.mark.parametrize("template", ["(a|b) [c] d"])
def test_the_way_this_test_reads_templates(template):
    assert sorted(spoken(template)) == ["a c d", "a d", "b c d", "b d"]
