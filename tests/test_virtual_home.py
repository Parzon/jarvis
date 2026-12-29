import json
import shutil
import subprocess

import pytest

from jarvis import container
from jarvis.hub_sentences import files, package
from jarvis.virtual_home import PACKAGE, configuration, entity


def read(house):
    """Both files as one, as Home Assistant puts them together."""
    text = configuration(house).split("\n", 1)[1].replace(PACKAGE, "null")
    return json.loads(text) | json.loads(package(house).split("\n", 1)[1])


def test_every_device_scene_and_sensor_is_there(house):
    made = read(house)
    entities = {
        one["default_entity_id"] for part in made["template"] for ones in part.values() for one in ones
    }
    entities |= {f"climate.{one['name']}" for one in made["climate"]}
    assert {entity(device) for device in house.devices.values()} <= entities
    assert {f"sensor.{name}" for name in house.sensors} <= entities
    assert [scene["id"] for scene in made["scene"]] == list(house.scenes)
    assert "lock.front_door" not in {name for scene in made["scene"] for name in scene["entities"]}


def test_it_starts_as_the_house_file_says(house):
    made = read(house)
    assert {name: one["initial"] for name, one in made["input_boolean"].items()} == {
        n: s.on for n, s in house.start.items()
    }


def has_image():
    found = shutil.which("docker") and subprocess.run(
        ["docker", "image", "inspect", container.IMAGE], capture_output=True, check=False
    )
    return bool(found) and found.returncode == 0


@pytest.mark.skipif(not has_image(), reason="needs Docker and the Home Assistant image")
@pytest.mark.parametrize("is_broken", [False, True])
def test_home_assistant_itself_accepts_it(house, tmp_path, is_broken):
    for place, text in files(house).items():
        (tmp_path / place).parent.mkdir(parents=True)
        (tmp_path / place).write_text(text)
    text = configuration(house)
    (tmp_path / "configuration.yaml").write_text(
        text.replace('"speed_count"', '"speed_cuont"') if is_broken else text
    )
    assert bool(container.check_configuration(tmp_path)) == is_broken
