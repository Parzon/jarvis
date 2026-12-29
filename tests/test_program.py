import json
import os
import subprocess
import sys

import pytest
from conftest import REPOSITORY


def jarvis(tmp_path, *arguments, given=""):
    environment = {
        **os.environ,
        "JARVIS_FOLDER": str(tmp_path),
        "JARVIS_MODEL_SOCKET": str(tmp_path / "no.sock"),
    }
    environment["PYTHONPATH"] = str(REPOSITORY / "src")
    command = [sys.executable, "-m", "jarvis", *arguments]
    return subprocess.run(
        command, input=given, text=True, capture_output=True, env=environment, timeout=30, check=False
    )


def test_without_a_house_there_is_one_sentence_and_no_trace(tmp_path):
    for arguments, given in [(["say", "fan", "off"], ""), (["say"], "fan off")]:
        result = jarvis(tmp_path, *arguments, given=given)
        assert (result.returncode, result.stdout) == (1, "")
        assert result.stderr == "Jarvis has no key to the house yet. Run: jarvis home start\n"


def test_the_agent_refuses_what_is_no_request(tmp_path):
    result = jarvis(tmp_path, "agent", given="fan off")
    assert (result.returncode, result.stderr) == (1, "the request is not a JSON object\n")


def test_say_as_json(tmp_path):
    result = jarvis(tmp_path, "say", "--json", "yes")
    assert json.loads(result.stdout)["kind"] == "refused"


def test_scoring_without_the_model_does_nothing_wrong(tmp_path):
    result = jarvis(tmp_path, "score", "tune", "--no-model", "--save", str(tmp_path / "outcomes"))
    everything = next(line for line in result.stdout.splitlines() if line.startswith("| all"))
    assert everything.split("|")[4].strip() == "0 (0%)"


@pytest.mark.parametrize("arguments", [[], ["dance"], ["home", "burn"]])
def test_wrong_usage(tmp_path, arguments):
    assert jarvis(tmp_path, *arguments).returncode == 2


def test_what_the_agent_says_without_a_key_can_be_read_aloud(tmp_path):
    result = jarvis(tmp_path, "agent", given='{"said": "fan off"}')
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr == "The way to your home is not set up yet.\n"
