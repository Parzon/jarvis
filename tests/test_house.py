import pytest
from conftest import REPOSITORY

from jarvis.house import BadHouseError, load

TEXT = (REPOSITORY / "home/house.toml").read_text()


def test_the_virtual_home_has_what_was_asked_for(house):
    kinds = [device.kind for device in house.devices.values()]
    assert (kinds.count("light"), kinds.count("ac"), kinds.count("fan"), kinds.count("lock")) == (10, 1, 1, 1)
    assert len({light.room for light in house.lights()}) >= 5
    assert house.scenes
    assert house.sensors


@pytest.mark.parametrize(
    ("old", "new", "says"),
    [
        ('room = "balcony"', 'room = "garden"', "no room 'garden'"),
        ('names = ["desk lamp"', 'names = ["floor lamp"', "both floor_lamp and desk_lamp"),
        ("sensitive = true\n", "", "must be marked sensitive"),
        ("set = { study_light = 100,", 'set = { front_door = "off",', "it is sensitive"),
        ("set = { study_light = 100,", "set = { study_light = 400,", "outside 1 to 100"),
        ("set = { study_light = 100,", "set = { cellar = 100,", "no device 'cellar'"),
        ('kind = "fan"', 'kind = "rocket"', "unknown kind"),
        ('id = "counter_light"', 'id = "kitchen_light"', "same id"),
        ("fan = { on = true, level = 3 }", "", "differ"),
        ("main = true\n", "", "exactly one light"),
        ("[limits]", "[limits", "cannot be read"),
    ],
)
def test_a_wrong_house_is_refused_with_a_reason(old, new, says):
    assert old in TEXT
    with pytest.raises(BadHouseError, match=says):
        load(TEXT.replace(old, new, 1))
