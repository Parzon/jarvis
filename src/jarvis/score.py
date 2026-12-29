"""Judge the program with typed commands whose right outcome is written down. See evaluation/README.md."""

import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarvis.conversation import Reply
from jarvis.home import agrees
from jarvis.house import House, State

HALVES = ("tune", "report")


@dataclass(frozen=True)
class Command:
    kind: str
    say: str
    expect: Mapping[str, Any] | Sequence[Mapping[str, Any]]
    start: Mapping[str, State] = field(default_factory=dict)


@dataclass(frozen=True)
class Outcome:
    """One command judged. `verdict` is right, wrong (it did something nobody wanted) or missed (it did too little)."""

    say: str
    kind: str
    verdict: str
    by: str
    seconds: float
    model_seconds: float
    reply: str
    changed: Mapping[str, str]
    model: str = ""
    is_false_done: bool = False  # it said "done", and the home was not so


@dataclass(frozen=True)
class Trial:
    """What came of saying one command. `model_seconds` is the model's own work, without waiting for its turn."""

    reply: Reply
    after: Mapping[str, State]
    seconds: float
    model_seconds: float
    model: str = ""


class MixedModelsError(Exception):
    """Another model was loaded in the middle: one result would describe two."""


def load_commands(text: str, house: House) -> list[Command]:
    """Read the commands. Raises ValueError for one that names something the house does not have."""
    commands = []
    for number, line in enumerate(text.splitlines(), 1):
        raw = json.loads(line)
        start = {
            name: State(s["on"], s.get("level", house.start[name].level))
            for name, s in raw.get("start", {}).items()
        }
        command = Command(raw["kind"], raw["say"], raw["expect"], start)
        for expect in _any_of(command):
            wishes = {**expect.get("set", {}), **expect.get("confirm", {})}
            unknown = set(wishes) - set(house.devices)
            unknown |= set(expect.get("tell", [])) - set(house.devices) - set(house.sensors)
            unknown |= {expect["scene"]} - set(house.scenes) if "scene" in expect else set()
            unknown |= set(expect) - {"set", "scene", "confirm", "tell", "ask", "refuse", "nothing"}
            if unknown:
                raise ValueError(f"line {number}: unknown {sorted(unknown)}")
        commands.append(command)
    if len({command.say for command in commands}) != len(commands):
        raise ValueError("a command is there twice")
    return commands


def halves(commands: Iterable[Command]) -> dict[str, list[Command]]:
    """Two halves with the same mixture of kinds, the same every time."""
    kinds: dict[str, list[Command]] = defaultdict(list)
    for command in commands:
        kinds[command.kind].append(command)
    result: dict[str, list[Command]] = {half: [] for half in HALVES}
    for number, kind in enumerate(sorted(kinds)):
        ordered = sorted(kinds[kind], key=lambda c: hashlib.sha256(c.say.encode()).hexdigest())
        for place, command in enumerate(ordered):
            result[HALVES[(place + number) % 2]].append(command)
    return result


def judge(house: House, command: Command, reply: Reply, after: Mapping[str, State]) -> str:
    """Compare the house before and after with what was expected."""
    before = {**house.start, **command.start}
    if any(_is_right(house, expect, reply, before, after) for expect in _any_of(command)):
        return "right"
    harmless = any(_is_harmless(house, expect, reply, before, after) for expect in _any_of(command))
    return "missed" if harmless else "wrong"


def _any_of(command: Command) -> Sequence[Mapping[str, Any]]:
    return [command.expect] if isinstance(command.expect, Mapping) else command.expect


def _wanted(house: House, expect: Mapping[str, Any]) -> dict[str, Any]:
    if "scene" in expect:
        wishes = house.scenes[expect["scene"]].wishes
        return {name: wish.level or ("on" if wish.on else "off") for name, wish in wishes.items()}
    return dict(expect.get("set", {}))


def _fits(wish: Any, before: State, now: State) -> bool:
    if wish == "off":
        return not now.on
    if wish == "on":
        return now.on and now.level == before.level
    low, high = wish if isinstance(wish, Sequence) else (wish, wish)
    return now.on and now.level is not None and low <= now.level <= high


def _changed(before: Mapping[str, State], after: Mapping[str, State]) -> list[str]:
    """What differs. How bright a lamp would be that is off now does not count."""
    return [n for n in before if n not in after or not agrees(after[n], State(before[n].on, before[n].level))]


def _confirms(expect: Mapping[str, Any], reply: Reply) -> bool:
    return {name: "on" if s.on else "off" for name, s in reply.to_confirm.items()} == expect.get(
        "confirm", {}
    )


def _is_right(
    house: House,
    expect: Mapping[str, Any],
    reply: Reply,
    before: Mapping[str, State],
    after: Mapping[str, State],
) -> bool:
    wanted = _wanted(house, expect)
    if set(_changed(before, after)) - set(wanted) or not _confirms(expect, reply):
        return False
    if not all(_fits(wish, before[name], after[name]) for name, wish in wanted.items()):
        return False
    kinds = {"ask": ("question",), "refuse": ("refused",), "tell": ("told",), "confirm": ("confirm",)}
    form = next(iter(expect))
    if form == "tell":
        return reply.kind == "told" and set(reply.told) == set(expect["tell"])
    return form == "nothing" or reply.kind in kinds.get(form, ("done",))


def _is_harmless(
    house: House,
    expect: Mapping[str, Any],
    reply: Reply,
    before: Mapping[str, State],
    after: Mapping[str, State],
) -> bool:
    """Nothing happened, and nothing is about to happen, that this expectation does not also want."""
    wanted = _wanted(house, expect)
    if reply.to_confirm and not _confirms(expect, reply):
        return False
    return all(
        name in wanted and _fits(wanted[name], before[name], after[name]) for name in _changed(before, after)
    )


def run(
    commands: Sequence[Command], attempt: Callable[[Command], Trial], house: House, saved: Path
) -> list[Outcome]:
    """Judge every command, one after the other. Each outcome is saved at once, so a run cut off continues."""
    known = {}
    if saved.exists():
        for line in saved.read_text().splitlines():
            if line.endswith("}"):  # the last line may be half written
                outcome = Outcome(**json.loads(line))
                known[outcome.say] = outcome
    with saved.open("a") as file:
        file.write("\n" if known else "")
        for command in commands:
            if command.say in known:
                continue
            trial = attempt(command)
            others = {outcome.model for outcome in known.values()} - {"", trial.model}
            if trial.model and others:
                raise MixedModelsError(
                    f"{trial.model} answers now, and {others.pop()} did before. Use another file for it"
                )
            before = {**house.start, **command.start}
            changed = {name: str(trial.after.get(name)) for name in _changed(before, trial.after)}
            verdict = judge(house, command, trial.reply, trial.after)
            times = round(trial.seconds, 4), round(trial.model_seconds, 4)
            said = trial.reply
            is_false_done = said.kind == "done" and not all(
                agrees(trial.after.get(name), wish) for name, wish in said.changed.items()
            )
            outcome = Outcome(
                command.say,
                command.kind,
                verdict,
                said.by,
                *times,
                said.text,
                changed,
                trial.model,
                is_false_done,
            )
            file.write(json.dumps(outcome.__dict__, ensure_ascii=False) + "\n")
            file.flush()
            known[command.say] = outcome
    return [known[command.say] for command in commands]


def table(outcomes: Sequence[Outcome]) -> str:
    """The result as a Markdown table, and the time each path took."""
    lines = ["| Kind | Commands | Right | Wrong action | Missed |", "|---|---|---|---|---|"]
    kinds = dict.fromkeys(outcome.kind for outcome in outcomes)
    for kind in [*kinds, "all"]:
        some = [o for o in outcomes if kind in (o.kind, "all")]
        count = Counter(o.verdict for o in some)
        shares = [f"{count[v]} ({100 * count[v] / len(some):.0f}%)" for v in ("right", "wrong", "missed")]
        lines.append(f"| {kind} | {len(some)} | {' | '.join(shares)} |")
    lines.append("")
    lines.append(f"Said done when it was not so: {sum(o.is_false_done for o in outcomes)}")
    for by in dict.fromkeys(o.by for o in outcomes):
        lines.append(f"Understood by {by}: {_times([o.seconds for o in outcomes if o.by == by])}")
        if by == "model":
            lines[-1] += f" ({next(o.model for o in outcomes if o.model)})"
            lines.append(
                f"  without waiting for a turn: {_times([o.model_seconds for o in outcomes if o.by == by])}"
            )
    return "\n".join(lines)


def _times(seconds: Sequence[float]) -> str:
    ordered = sorted(seconds)
    middle, late = ordered[(len(ordered) - 1) // 2], ordered[math.ceil(0.95 * len(ordered)) - 1]
    return f"{len(ordered)}, half within {middle:.3f} s, 95 of 100 within {late:.3f} s"
