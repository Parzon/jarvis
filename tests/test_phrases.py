import pytest

from jarvis.actions import Act, Action, Ask
from jarvis.phrases import completed, understand


def heard(house, text):
    return understand(house, house.start, text)


@pytest.mark.parametrize(
    ("text", "actions"),
    [
        ("Turn off the bedroom light.", [Action("off", "bedroom_light")]),
        ("hey jarvis, hall light on please", [Action("on", "living_light")]),
        ("bedroom lights off", [Action("off", "bedroom_light"), Action("off", "bedside_lamp")]),
        ("kitchen light 30, fan 2", [Action("set", "fan", 2), Action("set", "kitchen_light", 30)]),
        ("dim the desk lamp to thirty five percent", [Action("set", "desk_lamp", 35)]),
        ("desk lamp 10% brighter", [Action("brighter", "desk_lamp", 10)]),
        ("raise the ac temperature by do degree", [Action("warmer", "ac", 2)]),
        ("pankha band karo", [Action("off", "fan")]),
        ("AC on at 21", [Action("set", "ac", 21)]),
        ("dim the desk lamp, the table lamp", [Action("dimmer", "desk_lamp")]),  # one lamp, two names: once
        ("a.c. on", [Action("on", "ac")]),
        ("A/C on", [Action("on", "ac")]),
        ("study darker", [Action("dimmer", "desk_lamp")]),
        ("open the front door", [Action("unlock", "front_door")]),
        ("movie time", [Action("scene", "movie")]),
        ("what's the temperature in the hall?", [Action("tell", "living_temperature")]),
    ],
)
def test_fixed_phrases(house, text, actions):
    meaning = heard(house, text)
    assert isinstance(meaning, Act)
    assert sorted(meaning.actions, key=str) == sorted(actions, key=str)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "!!!",
        "don't turn off the bedroom light",
        "do not turn off the bedroom light",
        "never turn on the fan",
        "turn off the bedroom light in ten minutes",
        "turn off the bedroom light at 10",
        "turn off the bedroom light after dinner",
        "turn off all lights except the desk lamp",
        "turn on the light in the guest room",
        "turn on one light in the kitchen",
        "turn on the kitchen fan",
        "turn on the ac in the kitchen",
        "the balcony door open",
        "unlock the back door",
        "turn on the balcony light at 7",
        "turn on the fan at 5",
        "close the door",
        "turn off the bedroom",
        "turn the ac up",
        "hall light on and kitchen lights off and off",
        "the hall light and the kitchen lights off",
        "fan on 2.5",
        "desk lamp to -20",
        "desk lamp 99999999999999999999",
        "fan 30 degrees",
        "turn on everything",
        "is",
        "घर",
        "turn off the fan" + " and the fan" * 3 + " maybe",
    ],
)
def test_what_is_not_fully_understood_is_not_understood(house, text):
    assert heard(house, text) is None


@pytest.mark.parametrize(
    "text", ["turn on the light", "off", "turn it off", "lights on", "lamp off", "set it to 30"]
)
def test_an_open_sentence_leads_to_a_question(house, text):
    assert isinstance(heard(house, text), Ask)


@pytest.mark.parametrize(
    ("text", "answer", "action"),
    [
        ("turn on the light", "the study", Action("on", "study_light")),
        ("set the light to 50 percent", "desk lamp", Action("set", "desk_lamp", 50)),
        ("turn it off", "the fan", Action("off", "fan")),
    ],
)
def test_an_answer_completes_the_sentence(house, text, answer, action):
    assert heard(house, completed(house, text, answer)) == Act((action,))
