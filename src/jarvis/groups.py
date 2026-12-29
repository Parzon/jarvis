"""Names for several devices at once: the lights of a room, all lights, everything."""

from collections.abc import Mapping

from jarvis.house import House, State

ALL_LIGHTS = "all_lights"
EVERYTHING = "everything"
RELATIVE = ("brighter", "dimmer")


def light_groups(house: House) -> dict[str, str | None]:
    """The name of each group of lights and its room. None is the whole house."""
    return {f"{room}_lights": room for room in house.rooms if house.lights(room)} | {ALL_LIGHTS: None}


def members(house: House, states: Mapping[str, State], group: str, do: str) -> list[str]:
    """The devices a group means for this verb. Raises KeyError for a name that is no group.

    Everything never holds a sensitive device. Making a group brighter or darker concerns the lights that are
    on; when none is, the main ones.
    """
    if group == EVERYTHING:
        return [device.id for device in house.devices.values() if not device.is_sensitive]
    lights = house.lights(light_groups(house)[group])
    if do in RELATIVE:
        burning = [light for light in lights if light.id in states and states[light.id].on]
        lights = burning or [light for light in lights if light.is_main]
    return [light.id for light in lights]
