"""A house run by Home Assistant, through its REST interface on this machine."""

from collections.abc import Callable
from typing import Any

from jarvis.home import HomeAwayError, Readings
from jarvis.house import Device, House, State
from jarvis.virtual_home import entity
from jarvis.web import WebError, request

AWAY = "The house is not answering. Is Home Assistant running?"


class HomeAssistant:
    """Reads and changes only the devices of the house file, whatever else Home Assistant has."""

    def __init__(self, house: House, place: str, token: Callable[[], str]) -> None:
        self.house = house
        self.place = place
        self._token = token

    def read(self) -> Readings:
        found = {one["entity_id"]: one for one in self._ask("GET", "/api/states")}
        states = {}
        for device in self.house.devices.values():
            state = self._state(device, found.get(entity(device)))
            if state:
                states[device.id] = state
        values = {}
        for sensor in self.house.sensors.values():
            shown = found.get(f"sensor.{sensor.id}", {}).get("state", "unknown")
            if shown not in ("unknown", "unavailable"):
                values[sensor.id] = float(shown)
        return Readings(states, values)

    def change(self, device: Device, wish: State) -> None:
        service, data = self._service(device, wish)
        self._ask("POST", f"/api/services/{service}", {"entity_id": entity(device), **data})

    def _state(self, device: Device, raw: Any) -> State | None:
        if raw is None or raw["state"] in ("unknown", "unavailable"):
            return None
        if device.kind == "lock":
            return State(raw["state"] == "locked")
        level = raw["attributes"].get(
            {"light": "brightness", "fan": "percentage", "ac": "temperature"}[device.kind]
        )
        if level is not None and device.kind == "light":
            level = level / 2.55
        if level is not None and device.kind == "fan":
            level = level * self.house.limits["fan"][1] / 100
        return State(raw["state"] != "off", None if level is None else round(level))

    def _service(self, device: Device, wish: State) -> tuple[str, dict[str, Any]]:
        """The service that makes the wish true, and what it is told."""
        domain = entity(device).split(".")[0]
        if device.kind == "lock":
            return f"{domain}/{'lock' if wish.on else 'unlock'}", {}
        if not wish.on:
            return f"{domain}/turn_off", {}
        if device.kind == "ac":
            cool = {"hvac_mode": "cool"}
            if wish.level is None:
                return "climate/set_hvac_mode", cool
            return "climate/set_temperature", {"temperature": wish.level, **cool}
        level = {}
        if wish.level is not None and device.kind == "light":
            level = {"brightness_pct": wish.level}
        elif wish.level is not None:
            level = {"percentage": wish.level * 100 // self.house.limits["fan"][1]}
        return f"{domain}/turn_on", level

    def _ask(self, method: str, path: str, body: Any = None) -> Any:
        try:
            return request(self.place, method, path, body, {"Authorization": f"Bearer {self._token()}"})
        except WebError as error:
            raise HomeAwayError(AWAY) from error
