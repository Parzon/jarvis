import json

import pytest

from jarvis.actions import MAY, Act, Action, Ask, Refuse
from jarvis.model import ModelAwayError, interpret, request, schema


def answers(content):
    """A model that always says this."""
    return lambda _body: {
        "choices": [{"message": {"content": content if isinstance(content, str) else json.dumps(content)}}]
    }


def act(do, target, value=None, left_out=()):
    return {
        "answer": "act",
        "actions": [{"do": do, "target": target, "value": value, "except": list(left_out)}],
    }


def test_a_group_with_an_exception_becomes_single_devices(house):
    meaning = interpret(
        answers(act("off", "everything", left_out=["fan", "kitchen_lights"])), house, house.start, "x"
    )
    names = {action.target for action in meaning.actions}
    assert "ac" in names
    assert not names & {"fan", "kitchen_light", "counter_light", "front_door"}


def test_making_a_group_darker_leaves_what_is_off_alone(house):
    meaning = interpret(answers(act("dimmer", "bedroom_lights", 20)), house, house.start, "x")
    assert meaning == Act((Action("dimmer", "bedroom_light", 20),))


def test_questions_and_refusals(house):
    assert interpret(answers({"answer": "ask", "about": ["fan", "ac"]}), house, house.start, "x") == Ask(
        ("fan", "ac")
    )
    assert interpret(answers({"answer": "refuse", "why": "later"}), house, house.start, "x") == Refuse(
        "later"
    )


@pytest.mark.parametrize(
    "content",
    [
        "",
        "Done, the door is open.",
        "[]",
        "null",
        "{}",
        {"answer": "act", "actions": []},
        {"answer": "act", "actions": ["off"]},
        {"answer": "refuse", "why": "because"},
        {"answer": "dance"},
        act("set", "fan", 2.5),
        act("set", "fan", True),
        act("set", "fan", "3"),
        act(["on"], "fan"),
        '{"answer": "act", "actions": [{"do": "on"',
    ],
)
def test_an_answer_of_the_wrong_shape_is_no_answer(house, content):
    with pytest.raises(ModelAwayError):
        interpret(answers(content), house, house.start, "x")


def test_an_empty_reply_is_no_answer(house):
    with pytest.raises(ModelAwayError):
        interpret(lambda _body: {"choices": []}, house, house.start, "x")


def test_the_model_can_only_choose_what_the_gate_allows(house):
    actions = schema(house)["anyOf"][0]["properties"]["actions"]["items"]["anyOf"]
    verbs = {name: set() for name in house.devices}
    for one in actions:
        for target in set(one["properties"]["target"]["enum"]) & set(house.devices):
            verbs[target] |= set(one["properties"]["do"]["enum"])
    assert verbs == {device.id: {*MAY[device.kind], "tell"} for device in house.devices.values()}


def test_the_start_of_the_prompt_never_changes(house):
    one, other = (
        request(house, {**house.start, **new}, text)
        for new, text in [({}, "a"), ({"fan": house.start["ac"]}, "b")]
    )
    assert one["messages"][0] == other["messages"][0]
    assert one["messages"][1] != other["messages"][1]
