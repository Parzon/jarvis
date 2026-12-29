"""Say one command of the evaluation to a home that starts as written, and look what comes of it."""

import fcntl
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from jarvis.conversation import Jarvis, Reply
from jarvis.home import Home, MemoryHome, agrees
from jarvis.home_assistant import HomeAssistant
from jarvis.house import House, State
from jarvis.llama import model_off
from jarvis.model import ModelAwayError, Post
from jarvis.score import Command, Trial
from jarvis.waiting import WaitingRoom


class TrialError(Exception):
    """The model went away during the evaluation. Nothing is saved for this command: run it again to go on."""


class BusyError(Exception):
    """Another evaluation uses the virtual home. Two at once would see each other's changes."""


@contextmanager
def one_at_a_time(path: Path) -> Iterator[None]:
    """Hold the virtual home alone. Raises BusyError. The lock ends with the program, also when it is killed."""
    with path.open("w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise BusyError("another evaluation uses the virtual home; wait for it") from error
        yield


def attempt(house: House, post: Post, home: Home | None, command: Command, link: Home | None = None) -> Trial:
    """One command, as if nothing had been said before. Without a `home` it happens in memory.

    `link` is another, worse way to the same home: Jarvis takes it, preparing and looking afterwards do not.
    """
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
        jarvis = Jarvis(house, link or home, WaitingRoom(Path(folder) / "waiting.json"), timed)
        started = time.perf_counter()
        reply = jarvis.answer(command.say)
        seconds = time.perf_counter() - started
    return Trial(reply, home.read(5).states, seconds, sum(worked), names[-1])


def attempt_on_hub(house: House, home: HomeAssistant, command: Command) -> Trial:
    """The same with Home Assistant's own sentences: no Jarvis, no model, no server."""
    prepare(house, home, command)
    started = time.perf_counter()
    is_known, said = home.say(command.say, 10)
    seconds = time.perf_counter() - started
    return Trial(
        Reply("done" if is_known else "unavailable", said, "hub" if is_known else "nobody"),
        home.read(5).states,
        seconds,
        0.0,
    )


def prepare(house: House, home: Home, command: Command) -> None:
    """Bring a real home to the start of a command."""
    now = home.read(5).states
    for name, wish in {**house.start, **command.start}.items():
        device = [house.devices[name]]
        if wish.level is not None and not (wish.on and agrees(now.get(name), wish)):
            home.change(
                device, State(True, wish.level), 5
            )  # also when it ends up off: it must keep its level
        if wish.level is None or not wish.on:
            home.change(device, State(wish.on), 5)
