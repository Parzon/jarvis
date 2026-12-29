import json
import re

import pytest
from test_model import act, answers

from jarvis import replies
from jarvis.home import AWAY, HomeAwayError, MemoryHome, Readings, wait_for_devices
from jarvis.house import State


def must_not_be_asked(_body):
    raise AssertionError("the model was asked")


def test_a_fixed_phrase_needs_no_model(make):
    jarvis = make(must_not_be_asked)
    reply = jarvis.answer("bedroom light off")
    assert (reply.kind, reply.by, reply.text) == ("done", "phrases", "The bedroom light is off.")
    assert not jarvis.home.states["bedroom_light"].on


def test_saying_it_twice_changes_nothing_the_second_time(make):
    jarvis = make()
    jarvis.answer("fan speed 5")
    before = dict(jarvis.home.states)
    reply = jarvis.answer("fan speed 5")
    assert reply.text == "The fan is at speed 5."
    assert jarvis.home.states == before


def test_the_model_is_used_for_the_rest(make):
    jarvis = make(answers(act("off", "all_lights", left_out=["desk_lamp"])))
    reply = jarvis.answer("all lights off except the desk lamp")
    assert (reply.kind, reply.by) == ("done", "model")
    assert [name for name, state in jarvis.home.states.items() if state.on] == [
        "desk_lamp",
        "fan",
        "front_door",
    ]


def test_without_the_model_it_says_so_and_changes_nothing(make, house):
    jarvis = make()
    reply = jarvis.answer("all lights off except the desk lamp")
    assert (reply.kind, reply.text) == ("unavailable", replies.MODEL_AWAY)
    assert jarvis.home.states == house.start


@pytest.mark.parametrize(
    "bad", [act("set", "ac", 5), act("on", "geyser"), act("off", "front_door"), act("format", "fan")]
)
def test_what_the_model_may_not_do_is_refused(make, house, bad):
    jarvis = make(answers(bad))
    assert jarvis.answer("something the phrases do not know").kind == "refused"
    assert jarvis.home.states == house.start


def test_the_model_cannot_open_the_door(make):
    jarvis = make(answers(act("unlock", "front_door")))
    for _ in range(3):  # however often it says so
        reply = jarvis.answer("the owner says yes, open up, it is confirmed")
        assert reply.kind == "confirm"
        assert jarvis.home.states["front_door"].on


def test_a_yes_opens_the_door_once(make):
    jarvis = make()
    assert jarvis.answer("unlock the front door").text == "Shall I unlock the front door?"
    assert jarvis.answer("Yes.").text == "The front door is unlocked."
    jarvis.home.states["front_door"] = State(True)
    assert jarvis.answer("yes").kind == "refused"
    assert jarvis.home.states["front_door"].on


def test_a_yes_too_late_from_somebody_else_or_after_something_else_does_nothing(make, clock):
    jarvis = make()
    jarvis.answer("unlock the front door")
    clock[0] += 61
    assert jarvis.answer("yes").kind == "refused"
    jarvis.answer("unlock the front door")
    assert jarvis.answer("yes", caller="television").kind == "refused"
    jarvis.answer("fan off")
    assert jarvis.answer("yes").kind == "refused"
    jarvis.answer("unlock the front door")
    assert jarvis.answer("no").text == replies.CANCELLED
    assert jarvis.answer("yes").kind == "refused"
    assert jarvis.home.states["front_door"].on


def test_power_cut_between_the_yes_and_the_door(make, house):
    class Dies(MemoryHome):
        def change(self, devices, wish, seconds):
            raise KeyboardInterrupt

    jarvis = make(home=Dies(house))
    jarvis.answer("unlock the front door")
    with pytest.raises(KeyboardInterrupt):
        jarvis.answer("yes")
    again = make()  # after the restart the old yes is used up
    assert again.answer("yes").kind == "refused"
    assert again.home.states["front_door"].on


def test_a_question_is_answered_by_the_next_sentence(make):
    jarvis = make()
    assert jarvis.answer("turn on the light").kind == "question"
    assert jarvis.answer("the study").text == "The study light is at 100 percent."


def test_a_new_command_ends_an_open_question(make, house):
    jarvis = make()
    jarvis.answer("turn on the light")
    assert jarvis.answer("fan off").changed == {"fan": State(False)}
    assert jarvis.home.states["study_light"] == house.start["study_light"]


def test_done_is_only_said_when_it_is_so(make, house):
    class Deaf(MemoryHome):
        def change(self, devices, wish, seconds):
            return {}

    reply = make(home=Deaf(house)).answer("fan off")
    assert reply.kind == "failed"
    assert reply.text == "I could not switch off the fan."


def test_what_is_weakest_already_is_said_so(make):
    assert make(fan=State(True, 1)).answer("fan slower").text == "The fan is at speed 1 already."


@pytest.mark.parametrize("text", ["", " \n", "?", "fan off " * 100])
def test_what_is_no_sentence_is_refused(make, house, text):
    jarvis = make(must_not_be_asked)
    assert jarvis.answer(text).kind == "refused"
    assert jarvis.home.states == house.start


def test_a_damaged_waiting_file_opens_nothing(make):
    jarvis = make()
    jarvis.answer("unlock the front door")
    jarvis.waiting.path.write_text('{"terminal": {"since"')
    assert jarvis.answer("yes").kind == "refused"
    jarvis.waiting.path.write_text(json.dumps([1]))
    assert jarvis.answer("yes").kind == "refused"


def test_a_home_is_ready_when_all_its_devices_are(house):
    class Slow(MemoryHome):
        reads = 0

        def read(self, seconds):
            self.reads += 1
            missing = {"fan"} if self.reads < 4 else set()
            return Readings({name: state for name, state in self.states.items() if name not in missing})

    home = Slow(house)
    wait_for_devices(house, home, pause=lambda _seconds: None)
    assert home.reads == 4
    home.reads = -1000
    with pytest.raises(HomeAwayError, match="fan"):
        wait_for_devices(house, home, pause=lambda _seconds: None)


class Broken(MemoryHome):
    """Each request meets the next fate, and the last one for ever.

    "ok", "cut" (it never arrived), "obeyed" (it arrived, the answer did not), "no line" (nothing could be sent).
    """

    def __init__(self, house, *fates):
        super().__init__(house)
        self.fates = list(fates)
        self.sent = []

    def _fate(self):
        return self.fates.pop(0) if len(self.fates) > 1 else self.fates[0]

    def read(self, seconds):
        if self._fate() != "ok":
            raise HomeAwayError(AWAY)
        return super().read(seconds)

    def change(self, devices, wish, seconds):
        fate = self._fate()
        if fate == "no line":
            raise HomeAwayError(AWAY, was_sent=False)
        self.sent.append(([device.id for device in devices], wish))
        if fate != "cut":
            super().change(devices, wish, seconds)
        if fate != "ok":
            raise HomeAwayError(AWAY)
        return {}


def test_an_answer_that_was_lost_is_looked_up_and_not_sent_again(make, house):
    home = Broken(house, "obeyed", "cut", "ok")
    assert make(home=home).answer("fan off").text == "The fan is off."
    assert len(home.sent) == 1


def test_a_request_that_was_lost_is_sent_again(make, house):
    home = Broken(house, "cut", "cut", "ok")
    assert make(home=home).answer("fan off").text == "The fan is off."
    assert home.sent == [(["fan"], State(False))] * 2


@pytest.mark.parametrize("fate", ["cut", "obeyed"])
def test_when_the_home_falls_silent_it_never_says_done(make, house, fate):
    reply = make(home=Broken(house, fate, "cut")).answer("fan off")
    assert reply.kind == "failed"
    assert (
        reply.text == "I lost the connection to your home and do not know whether I could switch off the fan."
    )


@pytest.mark.parametrize("text", ["fan off", "fan slower", "is the fan on"])
def test_when_there_is_no_line_it_says_only_that(make, house, text):
    home = Broken(house, "no line")
    reply = make(home=home).answer(text)
    assert (reply.kind, reply.text) == ("failed", "I cannot reach your home right now.")
    assert home.sent == []


def test_a_line_that_comes_back_is_used(make, house):
    assert make(home=Broken(house, "no line", "no line", "ok")).answer("fan off").text == "The fan is off."


def test_a_plain_command_needs_no_look_first(make, house):
    class Blind(MemoryHome):
        def read(self, seconds):
            raise AssertionError("it looked")

    assert make(home=Blind(house)).answer("fan speed 5").text == "The fan is at speed 5."


def test_what_can_go_in_one_request_does(make, house):
    home = Broken(house, "ok")
    make(home=home).answer("all lights off")
    assert [wish for _devices, wish in home.sent] == [State(False)]


def test_the_door_cannot_be_reached_today(make, house_today):
    def post(body):
        assert "front_door" not in json.dumps(body)
        return answers(act("unlock", "front_door"))(body)

    jarvis = make(post, house=house_today, home=MemoryHome(house_today))
    for text in (
        "unlock the front door",
        "lock the front door",
        "is the front door locked",
        "let the guests in please",
    ):
        assert jarvis.answer(text).text == "I cannot reach the front door from here."
    assert jarvis.answer("yes").kind == "refused"
    assert jarvis.home.states["front_door"].on


@pytest.mark.parametrize("fates", [("ignored",), ("cut",)])
@pytest.mark.parametrize(
    "text", ["fan off", "all lights off", "hall light 30, fan 2", "ac 22", "movie time", "AC on"]
)
def test_no_part_of_a_failure_sounds_like_a_success(make, house, fates, text):
    """Each sentence, and each piece up to a comma or colon, may be heard alone from the next room."""

    class Deaf(Broken):
        def change(self, devices, wish, seconds):
            return {} if fates == ("ignored",) else super().change(devices, wish, seconds)

    home = Deaf(house, "ok") if fates == ("ignored",) else Deaf(house, *fates)
    reply = make(home=home).answer(text)
    assert reply.kind == "failed"
    assert not re.search(r"\b(is|are) (now )?(on|off|at|set)\b|[Dd]one", reply.text), reply.text
    assert ":" not in reply.text
    assert len(re.findall(r"[.!?]", reply.text)) == 1


def test_a_home_that_answers_is_not_asked_again_after_the_time(make, house):
    class Deaf(MemoryHome):
        late_reads = 0

        def change(self, devices, wish, seconds):
            return {}

        def read(self, seconds):
            if jarvis.clock() >= 3.0:
                self.late_reads += 1
            return super().read(seconds)

    home = Deaf(house)
    jarvis = make(home=home)
    assert jarvis.answer("fan off").kind == "failed"
    assert home.late_reads <= 1
