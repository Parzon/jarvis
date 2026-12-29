"""What there is in the house. Read from home/house.toml and checked before anything uses it."""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

KINDS = ("light", "fan", "ac", "lock")
LEVEL_NAME = {"light": "percent", "fan": "speed", "ac": "degrees"}


class BadHouseError(ValueError):
    """The house file is wrong. The message says where."""


@dataclass(frozen=True)
class State:
    """How a device is, or should be. For a lock, `on` is locked. As a wish, `level` None means: as it was."""

    on: bool
    level: int | None = None


@dataclass(frozen=True)
class Device:
    id: str
    kind: str
    room: str
    names: tuple[str, ...]
    is_main: bool = False
    is_sensitive: bool = False
    is_enabled: bool = True  # false: known by name, but never read, changed or offered to the model


@dataclass(frozen=True)
class Sensor:
    id: str
    room: str
    measures: str
    unit: str
    value: float


@dataclass(frozen=True)
class Scene:
    id: str
    names: tuple[str, ...]
    wishes: Mapping[str, State]


@dataclass(frozen=True)
class House:
    rooms: Mapping[str, tuple[str, ...]]
    devices: Mapping[str, Device]
    sensors: Mapping[str, Sensor]
    scenes: Mapping[str, Scene]
    limits: Mapping[str, tuple[int, int]]
    start: Mapping[str, State]

    def enabled(self) -> list[Device]:
        """The devices that can be reached at all."""
        return [device for device in self.devices.values() if device.is_enabled]

    def lights(self, room: str | None = None) -> list[Device]:
        """The lights of one room, or of the whole house."""
        return [d for d in self.enabled() if d.kind == "light" and room in (None, d.room)]


def load(text: str) -> House:
    """Read the house file. Raises BadHouseError for anything that does not fit together."""
    try:
        raw = tomllib.loads(text)
        rooms = {room: tuple(names) for room, names in raw["rooms"].items()}
        limits = {kind: (int(low), int(high)) for kind, (low, high) in raw["limits"].items()}
        devices = {d["id"]: _device(d) for d in raw["device"]}
        sensors = {s["id"]: Sensor(**s) for s in raw["sensor"]}
        scenes = {s["id"]: Scene(s["id"], tuple(s["names"]), _wishes(s["set"])) for s in raw["scene"]}
        start = {name: State(s["on"], s.get("level")) for name, s in raw["start"].items()}
    except (tomllib.TOMLDecodeError, KeyError, TypeError, ValueError, AttributeError) as error:
        raise BadHouseError(f"the house file cannot be read: {error!r}") from error
    if len(devices) + len(sensors) + len(scenes) < len(raw["device"]) + len(raw["sensor"]) + len(
        raw["scene"]
    ):
        raise BadHouseError("two things have the same id")
    house = House(rooms, devices, sensors, scenes, limits, start)
    _check_places(house)
    _check_names(house)
    _check_scenes(house)
    if set(start) != set(devices):
        raise BadHouseError(f"[start] and the devices differ: {sorted(set(start) ^ set(devices))}")
    return house


def with_everything_enabled(house: House) -> House:
    """The same house with nothing held back: for tests and the evaluation, never for a real home."""
    return replace(house, devices={name: replace(d, is_enabled=True) for name, d in house.devices.items()})


def _device(raw: Mapping[str, Any]) -> Device:
    unknown = set(raw) - {"id", "kind", "room", "names", "main", "sensitive", "enabled"}
    if unknown:
        raise BadHouseError(f"{raw['id']}: unknown field {sorted(unknown)}")
    is_sensitive = raw.get("sensitive", False)
    if raw["kind"] == "lock" and not is_sensitive:
        raise BadHouseError(f"{raw['id']}: a lock must be marked sensitive")
    names, is_main, is_enabled = tuple(raw["names"]), raw.get("main", False), raw.get("enabled", True)
    return Device(raw["id"], raw["kind"], raw["room"], names, is_main, is_sensitive, is_enabled)


def _wishes(raw: Mapping[str, Any]) -> dict[str, State]:
    wishes = {}
    for name, wish in raw.items():
        if wish not in ("on", "off") and not isinstance(wish, int):
            raise ValueError(f"{name} = {wish!r} must be on, off or a whole number")
        wishes[name] = State(wish != "off", wish if isinstance(wish, int) else None)
    return wishes


def _check_places(house: House) -> None:
    things: list[Device | Sensor] = [*house.devices.values(), *house.sensors.values()]
    for thing in things:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", thing.id):
            raise BadHouseError(f"{thing.id!r}: an id is lower-case letters, digits and _")
        if thing.room not in house.rooms:
            raise BadHouseError(f"{thing.id}: there is no room {thing.room!r}")
    for device in house.devices.values():
        if device.kind not in KINDS:
            raise BadHouseError(f"{device.id}: unknown kind {device.kind!r}")
        if device.kind != "lock" and device.kind not in house.limits:
            raise BadHouseError(f"[limits] says nothing about {device.kind}")
    for room in house.rooms:
        lights = house.lights(room)
        if lights and sum(light.is_main for light in lights) != 1:
            raise BadHouseError(f"{room}: exactly one light must be the main one")


def _check_names(house: House) -> None:
    owner: dict[str, str] = {}
    named = [(room, names) for room, names in house.rooms.items()]
    named += [(device.id, device.names) for device in house.devices.values()]
    named += [(scene.id, scene.names) for scene in house.scenes.values()]
    for thing_id, names in named:
        if not names:
            raise BadHouseError(f"{thing_id} has no name")
        for name in names:
            if owner.setdefault(name, thing_id) != thing_id:
                raise BadHouseError(f"both {owner[name]} and {thing_id} are called {name!r}")


def _check_scenes(house: House) -> None:
    wishes = [
        (scene.id, name, wish) for scene in house.scenes.values() for name, wish in scene.wishes.items()
    ]
    wishes += [("[start]", name, state) for name, state in house.start.items()]
    for where, name, wish in wishes:
        if name not in house.devices:
            raise BadHouseError(f"{where}: there is no device {name!r}")
        device = house.devices[name]
        if where != "[start]" and (device.is_sensitive or not device.is_enabled):
            raise BadHouseError(f"{where}: a scene may not touch {name}, it is sensitive or not enabled")
        if wish.level is not None and device.kind != "lock":
            low, high = house.limits[device.kind]
            if not low <= wish.level <= high:
                raise BadHouseError(f"{where}: {name} = {wish.level} is outside {low} to {high}")
