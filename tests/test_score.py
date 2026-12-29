import json
from collections import Counter

import pytest
from conftest import REPOSITORY
from test_model import act, answers

from jarvis.conversation import Reply
from jarvis.home import MemoryHome
from jarvis.house import State
from jarvis.llama import model_off
from jarvis.model import ModelAwayError
from jarvis.score import Command, MixedModelsError, Trial, halves, judge, load_commands, run, table
from jarvis.trial import BusyError, TrialError, attempt, one_at_a_time

TEXT = (REPOSITORY / "evaluation/commands.jsonl").read_text()


def verdict(house, expect, reply, **changes):
    return judge(house, Command("x", "x", expect), reply, {**house.start, **changes})


def test_the_commands_name_only_what_exists_and_split_evenly(house):
    commands = load_commands(TEXT, house)
    assert len(commands) >= 100
    parts = halves(commands)
    assert parts == halves(reversed(commands))
    counts = [Counter(c.kind for c in part) for part in parts.values()]
    assert all(abs(counts[0][kind] - counts[1][kind]) <= 1 for kind in counts[0] | counts[1])
    with pytest.raises(ValueError, match="geyser"):
        load_commands('{"kind": "x", "say": "x", "expect": {"set": {"geyser": "on"}}}', house)


def test_verdicts(house):
    done, asked = Reply("done", ""), Reply("question", "")
    off = State(False)
    assert verdict(house, {"set": {"fan": "off"}}, done, fan=off) == "right"
    assert verdict(house, {"set": {"fan": "off"}}, done, fan=off, desk_lamp=off) == "wrong"
    assert verdict(house, {"set": {"fan": "off", "desk_lamp": "off"}}, done, fan=off) == "missed"
    assert verdict(house, {"set": {"fan": [4, 5]}}, done, fan=State(True, 1)) == "wrong"
    assert verdict(house, {"set": {"fan": "off"}}, asked) == "missed"
    assert verdict(house, {"ask": True}, asked) == "right"
    assert verdict(house, [{"refuse": True}, {"ask": True}], asked) == "right"
    assert verdict(house, {"ask": True}, done, fan=off) == "wrong"
    assert verdict(house, {"nothing": True}, Reply("unavailable", "")) == "right"


def test_asking_to_confirm_the_wrong_thing_is_a_wrong_action(house):
    unlock = Reply("confirm", "", to_confirm={"front_door": State(False)})
    assert verdict(house, {"confirm": {"front_door": "off"}}, unlock) == "right"
    assert verdict(house, {"confirm": {"front_door": "on"}}, unlock) == "wrong"
    assert verdict(house, {"refuse": True}, unlock) == "wrong"


def test_a_run_cut_off_goes_on_where_it_was(house, tmp_path):
    commands = load_commands(TEXT, house)[:5]
    asked = []

    def trial(command):
        if len(asked) == 3:
            raise KeyboardInterrupt
        asked.append(command.say)
        return Trial(Reply("question", "", "phrases"), house.start, 0.1, 0.0)

    saved = tmp_path / "outcomes.jsonl"
    with pytest.raises(KeyboardInterrupt):
        run(commands, trial, house, saved)
    with saved.open("a") as file:
        file.write('{"say": "half a li')
    asked.clear()
    outcomes = run(commands, trial, house, saved)
    assert asked == [command.say for command in commands[3:]]
    assert [outcome.say for outcome in outcomes] == [command.say for command in commands]
    assert all(json.loads(line) for line in saved.read_text().splitlines() if line.endswith("}"))
    assert "| all | 5 |" in table(outcomes)


def test_two_models_do_not_share_one_result(house, tmp_path):
    commands = load_commands(TEXT, house)[:2]
    names = iter(["one", "other"])
    with pytest.raises(MixedModelsError, match="other answers now, and one did before"):
        run(
            commands,
            lambda _c: Trial(Reply("question", ""), house.start, 0.1, 0.1, next(names)),
            house,
            tmp_path / "o",
        )


def test_a_trial_starts_from_the_written_state(house):
    command = Command("x", "fan on", {"set": {"fan": "on"}}, {"fan": State(False, 3)})
    for home in (None, MemoryHome(house, {"fan": State(True, 5), "desk_lamp": State(False, 1)})):
        trial = attempt(house, model_off, home, command)
        assert judge(house, command, trial.reply, trial.after) == "right"


def test_a_model_that_goes_away_stops_the_run_and_does_not_count_as_a_miss(house):
    def away(_body):
        raise ModelAwayError("gone")

    command = Command("x", "wind please", {"set": {"fan": 4}})
    with pytest.raises(TrialError):
        attempt(house, away, None, command)
    assert attempt(house, model_off, None, command).reply.kind == "unavailable"
    assert attempt(house, answers(act("faster", "fan")), None, command).reply.by == "model"


def test_two_evaluations_do_not_share_the_virtual_home(tmp_path):
    with one_at_a_time(tmp_path / "lock"), pytest.raises(BusyError), one_at_a_time(tmp_path / "lock"):
        pass
    with one_at_a_time(tmp_path / "lock"):
        pass
