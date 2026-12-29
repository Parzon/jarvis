"""What waits for an answer: a confirmation, or a question. One per caller, kept in a small file.

Taking it out removes it from the disk first, so a yes counts once, even when the power goes right after it.
"""

import fcntl
import json
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jarvis.house import State

GOOD_FOR_SECONDS = 60


@dataclass(frozen=True)
class Waiting:
    """`wishes` waits for a yes to `id`. `text` is a sentence that was unclear and waits for the rest."""

    since: float
    id: str = ""
    wishes: Mapping[str, State] = field(default_factory=dict)
    text: str = ""


class WaitingRoom:
    """The only writer of the file. Safe with several programs at once."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def put(self, caller: str, waiting: Waiting) -> None:
        """Remember this for the caller's next message, in place of anything older."""
        with self._opened() as everything:
            everything[caller] = asdict(waiting)

    def take(self, caller: str, now: float) -> Waiting | None:
        """Remove and return what waits for this caller. None when nothing does, or when it is too old."""
        with self._opened() as everything:
            raw = everything.pop(caller, None)
        if raw is None or not 0 <= now - raw["since"] <= GOOD_FOR_SECONDS:
            return None
        return Waiting(
            raw["since"],
            raw["id"],
            {name: State(**state) for name, state in raw["wishes"].items()},
            raw["text"],
        )

    @contextmanager
    def _opened(self) -> Iterator[dict[str, Any]]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            before = self._read()
            after = dict(before)
            yield after
            if after != before:
                write_whole(self.path, json.dumps(after))

    def _read(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.path.read_text())
        except (FileNotFoundError, ValueError):  # a damaged file loses one question, and never opens a door
            return {}
        return raw if isinstance(raw, dict) else {}


def write_whole(path: Path, text: str) -> None:
    """Write a private file so that it is either the old one or the new one, never half."""
    partial = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    os.replace(partial, path)
