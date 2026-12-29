from pathlib import Path

import pytest

from jarvis.conversation import Jarvis
from jarvis.home import MemoryHome
from jarvis.house import House, load
from jarvis.llama import model_off
from jarvis.waiting import WaitingRoom

REPOSITORY = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def house() -> House:
    return load((REPOSITORY / "home/house.toml").read_text())


@pytest.fixture
def clock() -> list[float]:
    """The time, as a list of one, so that a test can move it."""
    return [1_000_000.0]


@pytest.fixture
def make(house, tmp_path, clock):
    """Builds a Jarvis with a home in memory. The model is off unless a test hands one in."""

    def build(post=model_off, home=None, **start) -> Jarvis:
        return Jarvis(
            house,
            home or MemoryHome(house, start),
            WaitingRoom(tmp_path / "waiting.json"),
            post,
            now=lambda: clock[0],
            pause=lambda _seconds: None,
        )

    return build
