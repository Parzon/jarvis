"""The house as a configuration for Home Assistant, with switches and numbers in place of real devices."""

import json
from typing import Any

from jarvis.house import Device, House, State

PACKAGE = "!include packages/jarvis.yaml"
DOMAINS = {"light": "light", "fan": "fan", "ac": "climate", "lock": "lock"}


def entity(device: Device) -> str:
    """What Home Assistant calls the device."""
    return f"{DOMAINS[device.kind]}.{device.id}"


def configuration(house: House) -> str:
    """The whole configuration.yaml. It is written as JSON, which is also YAML."""
    devices = list(house.devices.values())
    switches = {d.id: {"name": f"{_title(d)} (inside)", "initial": house.start[d.id].on} for d in devices}
    numbers = {d.id: _number(house, d) for d in devices if d.kind in ("light", "fan")}
    numbers |= {
        s.id: {"name": f"{s.id} (inside)", "min": -20, "max": 100, "step": 0.5, "initial": s.value}
        for s in house.sensors.values()
    }
    template: list[dict[str, Any]] = [
        {"light": [_light(d) for d in devices if d.kind == "light"]},
        {"fan": [_fan(house, d) for d in devices if d.kind == "fan"]},
        {"lock": [_lock(d) for d in devices if d.kind == "lock"]},
        {"switch": [_switch(d) for d in devices if d.kind == "ac"]},
        {"sensor": [_sensor(house, s.id) for s in house.sensors.values()]},
    ]
    whole = {
        "homeassistant": {
            "name": "Jarvis test home",
            "unit_system": "metric",
            "time_zone": "Asia/Kolkata",
            "packages": {"jarvis": PACKAGE},  # scenes and sentences, the same file as for the hub at home
        },
        "api": None,
        "conversation": None,
        "frontend": None,
        "input_boolean": switches,
        "input_number": numbers,
        "template": template,
        "climate": [_ac(house, d) for d in devices if d.kind == "ac"],
    }
    return (
        "# Made by jarvis from home/house.toml. Change that file, not this one.\n"
        + json.dumps(whole, indent=1).replace(f'"{PACKAGE}"', PACKAGE)
        + "\n"
    )


def _title(device: Device) -> str:
    return device.names[0].capitalize()


def _number(house: House, device: Device) -> dict[str, Any]:
    low, high = house.limits[device.kind]
    return {
        "name": f"{_title(device)} level (inside)",
        "min": low,
        "max": high,
        "step": 1,
        "initial": house.start[device.id].level,
    }


def _switched(device: Device, on: bool) -> dict[str, Any]:
    return {
        "action": f"input_boolean.turn_{'on' if on else 'off'}",
        "target": {"entity_id": f"input_boolean.{device.id}"},
    }


def _numbered(device: Device, value: str) -> dict[str, Any]:
    return {
        "action": "input_number.set_value",
        "target": {"entity_id": f"input_number.{device.id}"},
        "data": {"value": value},
    }


def _named(device: Device) -> dict[str, Any]:
    return {"name": _title(device), "unique_id": device.id, "default_entity_id": entity(device)}


def _is_on(device: Device) -> str:
    return f"{{{{ is_state('input_boolean.{device.id}', 'on') }}}}"


def _light(device: Device) -> dict[str, Any]:
    return _named(device) | {
        "state": _is_on(device),
        "level": f"{{{{ (states('input_number.{device.id}') | float(100) * 2.55) | round }}}}",
        "turn_on": [_switched(device, True)],
        "turn_off": [_switched(device, False)],
        "set_level": [
            _numbered(device, "{{ [(brightness / 2.55) | round, 1] | max }}"),
            _switched(device, True),
        ],
    }


def _fan(house: House, device: Device) -> dict[str, Any]:
    speeds = house.limits["fan"][1]
    return _named(device) | {
        "state": _is_on(device),
        "percentage": f"{{{{ states('input_number.{device.id}') | float(1) * 100 / {speeds} }}}}",
        "speed_count": speeds,
        "turn_on": [_switched(device, True)],
        "turn_off": [_switched(device, False)],
        "set_percentage": [_numbered(device, f"{{{{ [(percentage * {speeds} / 100) | round, 1] | max }}}}")],
    }


def _lock(device: Device) -> dict[str, Any]:
    return _named(device) | {
        "state": _is_on(device),
        "lock": [_switched(device, True)],
        "unlock": [_switched(device, False)],
    }


def _switch(device: Device) -> dict[str, Any]:
    return {
        "name": f"{_title(device)} compressor (inside)",
        "unique_id": f"{device.id}_compressor",
        "default_entity_id": f"switch.{device.id}_compressor",
        "state": _is_on(device),
        "turn_on": [_switched(device, True)],
        "turn_off": [_switched(device, False)],
    }


def _sensor(house: House, sensor_id: str) -> dict[str, Any]:
    sensor = house.sensors[sensor_id]
    return {
        "name": f"{house.rooms[sensor.room][0].capitalize()} {sensor.measures}",
        "unique_id": sensor.id,
        "default_entity_id": f"sensor.{sensor.id}",
        "state": f"{{{{ states('input_number.{sensor.id}') }}}}",
        "unit_of_measurement": sensor.unit,
        "device_class": sensor.measures,
    }


def _ac(house: House, device: Device) -> dict[str, Any]:
    """A thermostat that cools. It needs a sensor: the temperature of its own room."""
    low, high = house.limits["ac"]
    start = house.start[device.id]
    here = [s.id for s in house.sensors.values() if s.measures == "temperature" and s.room == device.room]
    return {
        "platform": "generic_thermostat",
        "name": device.id,  # becomes climate.<id>; this platform takes no entity id
        "unique_id": device.id,
        "heater": f"switch.{device.id}_compressor",
        "target_sensor": f"sensor.{here[0]}" if here else "sensor.none",
        "ac_mode": True,
        "min_temp": low,
        "max_temp": high,
        "target_temp": start.level,
        "target_temp_step": 1,
        "precision": 1.0,
        "initial_hvac_mode": "cool" if start.on else "off",
    }


def scene_configuration(house: House, scene_id: str) -> dict[str, Any]:
    scene = house.scenes[scene_id]
    entities = {
        entity(house.devices[name]): _scene_state(house, name, wish) for name, wish in scene.wishes.items()
    }
    return {"id": scene.id, "name": scene.names[0].capitalize(), "entities": entities}


def _scene_state(house: House, name: str, wish: State) -> dict[str, Any]:
    kind = house.devices[name].kind
    if kind == "ac":
        return {"state": "cool", "temperature": wish.level} if wish.on else {"state": "off"}
    level = {} if wish.level is None else {"brightness": round(wish.level * 2.55)}
    if kind == "fan" and wish.level is not None:
        level = {"percentage": wish.level * 100 // house.limits["fan"][1]}
    return {"state": "on" if wish.on else "off"} | level
