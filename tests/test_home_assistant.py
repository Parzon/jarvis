"""Against a small server that answers like Home Assistant. The real one is tried with `jarvis score --real`."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from jarvis.home import HomeAwayError
from jarvis.home_assistant import HomeAssistant
from jarvis.house import State
from jarvis.login import Login
from jarvis.settings import BadSettingsError


class Pretend:
    """Users, keys and states of a pretended Home Assistant."""

    def __init__(self):
        self.states = {}
        self.calls = []
        self.password = None
        self.keys_given = 0
        self.is_first_visit_over = False

    def answer(self, path, body):
        if path == "/api/states":
            return [{"entity_id": name, "state": s, "attributes": a} for name, (s, a) in self.states.items()]
        if path == "/api/onboarding" and self.is_first_visit_over:
            return None
        if path == "/api/onboarding":
            return [{"step": "user", "done": self.password is not None}]
        if path == "/api/onboarding/users":
            self.password = json.loads(body)["password"]
        elif path == "/auth/login_flow":
            return {"flow_id": "f1"}
        elif path == "/auth/login_flow/f1":
            return {"result": "code"} if json.loads(body)["password"] == self.password else {}
        elif path == "/auth/token":
            self.keys_given += 1
            keys = {"access_token": f"key{self.keys_given}", "expires_in": 1800}
            return keys | ({"refresh_token": "long"} if b"authorization_code" in body else {})
        elif path.startswith("/api/services/"):
            self.calls.append((path.removeprefix("/api/services/"), json.loads(body)))
        return {}


@pytest.fixture
def server():
    pretend = Pretend()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.do_POST()

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            answer = pretend.answer(self.path, body)
            content = json.dumps(answer).encode()
            self.send_response(404 if answer is None else 200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_):
            pass

    listening = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=listening.serve_forever, args=(0.01,), daemon=True).start()
    pretend.address = f"http://127.0.0.1:{listening.server_port}"
    yield pretend
    listening.shutdown()
    listening.server_close()


def test_states_are_read_in_the_units_of_the_house(house, server):
    server.states = {
        "light.desk_lamp": ("on", {"brightness": 178}),
        "light.study_light": ("off", {"brightness": None}),
        "light.kitchen_light": ("unavailable", {}),
        "fan.fan": ("on", {"percentage": 60}),
        "climate.ac": ("cool", {"temperature": 24.0}),
        "lock.front_door": ("locked", {}),
        "light.somebody_elses": ("on", {"brightness": 1}),
        "sensor.bedroom_temperature": ("29.5", {}),
        "sensor.bedroom_humidity": ("unknown", {}),
    }
    reading = HomeAssistant(house, server.address, lambda: "key").read(5)
    assert reading.states == {
        "desk_lamp": State(True, 70),
        "study_light": State(False),
        "fan": State(True, 3),
        "ac": State(True, 24),
        "front_door": State(True),
    }
    assert reading.values == {"bedroom_temperature": 29.5}


@pytest.mark.parametrize(
    ("name", "wish", "service", "data"),
    [
        ("desk_lamp", State(True, 30), "light/turn_on", {"brightness_pct": 30}),
        ("desk_lamp", State(True), "light/turn_on", {}),
        ("desk_lamp", State(False), "light/turn_off", {}),
        ("fan", State(True, 4), "fan/turn_on", {"percentage": 80}),
        ("ac", State(True, 22), "climate/set_temperature", {"temperature": 22, "hvac_mode": "cool"}),
        ("ac", State(True), "climate/set_hvac_mode", {"hvac_mode": "cool"}),
        ("ac", State(False), "climate/turn_off", {}),
        ("front_door", State(False), "lock/unlock", {}),
        ("front_door", State(True), "lock/lock", {}),
    ],
)
def test_each_wish_has_its_service(house, server, name, wish, service, data):
    HomeAssistant(house, server.address, lambda: "key").change([house.devices[name]], wish, 5)
    [(called, body)] = server.calls
    assert called == service
    assert {key: value for key, value in body.items() if key != "entity_id"} == data
    assert [one.split(".")[1] for one in body["entity_id"]] == [name]


def test_logging_in_can_be_cut_off_and_done_again(server, tmp_path):
    path = tmp_path / "login.json"
    Login(path, server.address).prepare()
    path.write_text(
        json.dumps({"password": server.password})
    )  # cut off after the user was made, before the keys came
    server.is_first_visit_over = True  # and somebody has clicked through it
    login = Login(path, server.address)
    login.prepare()
    assert login.token() == "key2"
    assert path.stat().st_mode & 0o777 == 0o600


def test_a_key_is_used_until_it_is_old(server, tmp_path):
    now = [0.0]
    login = Login(tmp_path / "login.json", server.address, lambda: now[0])
    login.prepare()
    assert (login.token(), login.token()) == ("key1", "key1")
    now[0] = 1790
    assert login.token() == "key2"


def test_without_a_house_there_is_a_sentence(house, tmp_path):
    with pytest.raises(BadSettingsError, match="jarvis home start"):
        Login(tmp_path / "login.json", "http://127.0.0.1:1").token()
    with pytest.raises(HomeAwayError, match="cannot reach") as caught:
        HomeAssistant(house, "http://127.0.0.1:1", lambda: "key").read(5)
    assert not caught.value.was_sent
