"""Say one command of the evaluation to a home that starts as written, and look what comes of it."""

import tempfile
import time
from pathlib import Path
from typing import Any

from jarvis.conversation import Jarvis
from jarvis.home import Home, MemoryHome, agrees
from jarvis.house import House, State
from jarvis.llama import model_off
from jarvis.model import ModelAwayError, Post
from jarvis.score import Command, Trial
from jarvis.waiting import WaitingRoom


class TrialError(Exception):
    """The model went away during the evaluation. Nothing is saved for this command: run it again to go on."""


def attempt(house: House, post: Post, home: Home | None, command: Command) -> Trial:
    """One command, as if nothing had been said before. Without a `home` it happens in memory."""
    if home is None:
        home = MemoryHome(house, command.start)
    else:
        prepare(house, home, command)
    worked: list[float] = []
    names = [""]

    def timed(body: dict[str, Any]) -> dict[str, Any]:
        try:
            answer = post(body)
        except ModelAwayError as error:
            if post is model_off:
                raise
            raise TrialError(
                f"the model is not answering ({error}). Run the same command again to go on"
            ) from error
        names.append(str(answer.get("model", "unknown")))
        timings = answer.get("timings", {})
        worked.append((timings.get("prompt_ms", 0) + timings.get("predicted_ms", 0)) / 1000)
        return answer

    with tempfile.TemporaryDirectory() as folder:
        jarvis = Jarvis(house, home, WaitingRoom(Path(folder) / "waiting.json"), timed)
        started = time.perf_counter()
        reply = jarvis.answer(command.say)
        seconds = time.perf_counter() - started
    return Trial(reply, home.read().states, seconds, sum(worked), names[-1])


def prepare(house: House, home: Home, command: Command) -> None:
    """Bring a real home to the start of a command."""
    now = home.read().states
    for name, wish in {**house.start, **command.start}.items():
        device = house.devices[name]
        if wish.level is not None and not (wish.on and agrees(now.get(name), wish)):
            home.change(
                device, State(True, wish.level)
            )  # also when it ends up off: it must remember its level
        if wish.level is None or not wish.on:
            home.change(device, State(wish.on))
