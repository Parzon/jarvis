from pathlib import Path

import pytest

from jarvis.conversation import Jarvis
from jarvis.home import MemoryHome
from jarvis.house import House, load, with_everything_enabled
from jarvis.llama import model_off
from jarvis.waiting import WaitingRoom

REPOSITORY = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def house() -> House:
    """With the lock enabled: its path is kept in order although the real file closes it."""
    return with_everything_enabled(load((REPOSITORY / "home/house.toml").read_text()))


@pytest.fixture(scope="session")
def house_today() -> House:
    """As the file says."""
    return load((REPOSITORY / "home/house.toml").read_text())


@pytest.fixture
def clock() -> list[float]:
    """The time, as a list of one, so that a test can move it."""
    return [1_000_000.0]


@pytest.fixture
def make(house, tmp_path, clock):
    """Builds a Jarvis with a home in memory. The model is off unless a test hands one in."""

    ticks = [0.0]

    def pause(seconds: float) -> None:
        ticks[0] += seconds

    def build(post=model_off, home=None, house=house, **start) -> Jarvis:
        return Jarvis(
            house,
            home or MemoryHome(house, start),
            WaitingRoom(tmp_path / "waiting.json"),
            post,
            now=lambda: clock[0],
            clock=lambda: ticks[0],
            pause=pause,
        )

    return build
