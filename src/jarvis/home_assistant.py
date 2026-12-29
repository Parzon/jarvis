"""A house run by Home Assistant, through its REST interface on this machine."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from jarvis.home import HomeAwayError, Readings
from jarvis.house import Device, House, State
from jarvis.virtual_home import entity
from jarvis.web import Line, WebError

AWAY = "I cannot reach your home right now."


class HomeAssistant:
    """Reads and changes only the enabled devices of the house file, whatever else Home Assistant has."""

    def __init__(self, house: House, address: str, token: Callable[[], str]) -> None:
        self.house = house
        self._line = Line(address)
        self._token = token
        self._devices = {entity(device): device for device in house.enabled()}

    def read(self, seconds: float) -> Readings:
        found = self._ask("GET", "/api/states", None, seconds)
        values = {}
        shown = {one["entity_id"]: one["state"] for one in found}
        for sensor in self.house.sensors.values():
            value = shown.get(f"sensor.{sensor.id}", "unknown")
            if value not in ("unknown", "unavailable"):
                values[sensor.id] = float(value)
        return Readings(self._states(found), values)

    def change(self, devices: Sequence[Device], wish: State, seconds: float) -> Mapping[str, State]:
        service, data = self._service(devices[0], wish)
        body = {"entity_id": [entity(device) for device in devices], **data}
        return self._states(self._ask("POST", f"/api/services/{service}", body, seconds))

    def say(self, text: str, seconds: float) -> tuple[bool, str]:
        """Give a sentence to Home Assistant's own sentences. Returns whether they knew it, and what they said."""
        body = {"text": text, "language": "en"}
        response = self._ask("POST", "/api/conversation/process", body, seconds)["response"]
        return response["response_type"] != "error", response["speech"]["plain"]["speech"]

    def _states(self, found: Sequence[Mapping[str, Any]]) -> dict[str, State]:
        """The states of our devices in an answer. Of several for one device the last one counts."""
        states = {}
        for one in found:
            device = self._devices.get(one["entity_id"])
            state = self._state(device, one) if device else None
            if device and state:
                states[device.id] = state
        return states

    def _state(self, device: Device, raw: Mapping[str, Any]) -> State | None:
        if raw["state"] in ("unknown", "unavailable"):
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

    def _ask(self, method: str, path: str, body: Any, seconds: float) -> Any:
        try:
            headers = {"Authorization": f"Bearer {self._token()}"}
            return self._line.request(method, path, body, headers, seconds) or []
        except WebError as error:
            raise HomeAwayError(AWAY) from error
