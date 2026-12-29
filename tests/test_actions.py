import pytest

from jarvis.actions import MAY, Action, NotAllowedError, plan
from jarvis.house import State


def wanted(house, *actions, **start):
    return plan(house, {**house.start, **start}, actions)


def test_relative_steps_become_exact_states_inside_the_limits(house):
    assert wanted(house, Action("dimmer", "bedroom_light", 20)).changes == {"bedroom_light": State(True, 40)}
    assert wanted(house, Action("dimmer", "bedroom_light", 90)).changes == {"bedroom_light": State(True, 10)}
    assert wanted(house, Action("brighter", "kitchen_light")).changes == {"kitchen_light": State(True, 100)}
    assert wanted(house, Action("cooler", "ac", 9), ac=State(True, 20)).changes == {"ac": State(True, 18)}


def test_darker_never_makes_a_dim_lamp_brighter(house):
    assert (
        wanted(house, Action("dimmer", "bedside_lamp"), bedside_lamp=State(True, 5))
        .changes["bedside_lamp"]
        .level
        == 5
    )


def test_weaker_does_not_switch_on_what_is_off(house):
    assert not wanted(house, Action("dimmer", "study_light")).changes["study_light"].on
    assert wanted(house, Action("cooler", "ac")).changes["ac"].on


@pytest.mark.parametrize(
    "action",
    [
        Action("set", "ac", 10),
        Action("set", "fan", 9),
        Action("set", "kitchen_light", 400),
        Action("set", "kitchen_light"),
        Action("set", "kitchen_light", -5),
        Action("brighter", "kitchen_light", -5),
        Action("unlock", "kitchen_light"),
        Action("on", "front_door"),
        Action("on", "geyser"),
        Action("restart", "ac"),
        Action("scene", "party"),
        Action("tell", "password"),
    ],
)
def test_what_is_not_on_the_list_is_refused(house, action):
    with pytest.raises(NotAllowedError):
        wanted(house, action)


def test_one_bad_action_stops_the_good_ones(house):
    with pytest.raises(NotAllowedError):
        wanted(house, Action("off", "fan"), Action("set", "ac", 99))


def test_contradictions_are_refused_and_refinements_are_not(house):
    with pytest.raises(NotAllowedError, match="two different things"):
        wanted(house, Action("on", "fan"), Action("off", "fan"))
    assert wanted(house, Action("on", "ac"), Action("set", "ac", 21)).changes == {"ac": State(True, 21)}


def test_a_lock_always_waits_and_never_travels_with_other_changes(house):
    planned = wanted(house, Action("unlock", "front_door"))
    assert planned.changes == {}
    assert planned.to_confirm == {"front_door": State(False)}
    with pytest.raises(NotAllowedError):
        wanted(house, Action("unlock", "front_door"), Action("off", "fan"))


def test_a_device_that_does_not_answer_is_not_guessed(house):
    states = {name: state for name, state in house.start.items() if name != "fan"}
    with pytest.raises(NotAllowedError, match="not answering"):
        plan(house, states, [Action("faster", "fan")])


def test_no_verb_reaches_a_sensitive_device_without_confirmation(house):
    for device in house.devices.values():
        for do in MAY[device.kind]:
            planned = wanted(house, Action(do, device.id, 20 if device.kind == "ac" else 3))
            assert (device.id in planned.to_confirm) == device.is_sensitive
            assert (device.id in planned.changes) != device.is_sensitive
