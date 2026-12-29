"""What every home can do, and a home that exists only in memory, for tests and the evaluation."""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from jarvis.house import Device, House, State

AWAY = "I cannot reach your home right now."


class HomeAwayError(Exception):
    """The house cannot be reached. The message is for a person. `was_sent` false: it certainly got nothing."""

    def __init__(self, message: str, was_sent: bool = True) -> None:
        super().__init__(message)
        self.was_sent = was_sent


@dataclass(frozen=True)
class Readings:
    """How everything is now. What does not answer is missing."""

    states: Mapping[str, State]
    values: Mapping[str, float] = field(default_factory=dict)


class Home(Protocol):
    def read(self, seconds: float) -> Readings:
        """Read every device and sensor within this time. Raises HomeAwayError."""

    def change(self, devices: Sequence[Device], wish: State, seconds: float) -> Mapping[str, State]:
        """Ask for this state, for devices of one kind. Returns the states the home reports in its answer, which
        may be none of them. Raises HomeAwayError: then it may have happened or not, and only `read` can tell."""


class MemoryHome:
    """Obeys at once and remembers nothing afterwards."""

    def __init__(self, house: House, different: Mapping[str, State] | None = None) -> None:
        self.states = {**house.start, **(different or {})}
        self.values = {sensor.id: sensor.value for sensor in house.sensors.values()}

    def read(self, seconds: float) -> Readings:
        return Readings(dict(self.states), self.values)

    def change(self, devices: Sequence[Device], wish: State, seconds: float) -> Mapping[str, State]:
        for device in devices:
            level = self.states[device.id].level if wish.level is None else wish.level
            self.states[device.id] = State(wish.on, level)
        return {device.id: self.states[device.id] for device in devices}


def wait_for_devices(house: House, home: Home, pause: Callable[[float], None] = time.sleep) -> None:
    """A home answers before its devices do. Wait up to a minute for all of them. Raises HomeAwayError."""
    missing: list[str] = []
    for _ in range(240):
        states = home.read(5).states
        missing = [name for name in (d.id for d in house.enabled()) if name not in states]
        if not missing:
            return
        pause(0.25)
    raise HomeAwayError(f"The home runs, but these do not answer: {', '.join(missing)}")


def agrees(now: State | None, wish: State) -> bool:
    """Is the wish true? A level counts only when one was wished for."""
    return now is not None and now.on == wish.on and (not wish.on or wish.level in (None, now.level))
