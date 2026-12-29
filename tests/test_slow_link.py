"""Jarvis, the proxy and a small home together, over real sockets."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from jarvis import slow_link as module
from jarvis.home_assistant import HomeAssistant
from jarvis.settings import BadSettingsError, Settings, read_settings, read_token
from jarvis.slow_link import FATES, Road, slow_link
from jarvis.web import Line, WebError


class Fan:
    """A home with one fan, which counts what reaches it."""

    is_on = True
    changes = 0
    connections = 0


@pytest.fixture
def hub():
    fan = Fan()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            fan.connections += 1
            super().setup()

        def do_GET(self):
            self.do_POST()

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if "/turn_" in self.path:
                fan.is_on, fan.changes = self.path.endswith("on"), fan.changes + 1
            state = {
                "entity_id": "fan.fan",
                "state": "on" if fan.is_on else "off",
                "attributes": {"percentage": 60},
            }
            content = json.dumps([state]).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.block_on_close = False
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    fan.address = f"http://127.0.0.1:{server.server_port}"
    yield fan
    server.shutdown()
    server.server_close()


def test_one_connection_serves_several_requests(hub):
    line = Line(hub.address)
    for _ in range(3):
        line.request("GET", "/api/states")
    assert hub.connections == 1
    line.close()


def test_the_delay_is_what_was_asked_for(hub):
    with slow_link(hub.address, Road(round_trip_ms=60)) as address:
        started = time.monotonic()
        Line(address).request("GET", "/api/states")
        assert 0.12 <= time.monotonic() - started < 1  # one round trip to connect, one to ask


@pytest.mark.parametrize("fate", FATES)
def test_after_any_kind_of_loss_the_fan_is_off_and_jarvis_knows_it(make, house, hub, monkeypatch, fate):
    monkeypatch.setattr(module, "FATES", (fate,))
    monkeypatch.setattr(module, "SILENCE_SECONDS", 0.1)

    class Luck:
        """Only the second request, the change, is lost."""

        count = 0

        def random(self):
            self.count += 1
            return 0.0 if self.count == 2 else 1.0

        def choice(self, fates):
            return fates[0]

    monkeypatch.setattr(module.random, "Random", lambda _seed: Luck())
    with slow_link(hub.address, Road(lost_share=0.5)) as address:
        reply = make(home=HomeAssistant(house, address, lambda: "key")).answer("fan off")
    assert (reply.text, hub.is_on) == ("The fan is off.", False)
    assert hub.changes == 1


def test_an_answer_that_does_not_come_ends_in_time(hub, monkeypatch):
    monkeypatch.setattr(module, "FATES", ("silence after",))
    with slow_link(hub.address, Road(lost_share=1.0)) as address:
        started = time.monotonic()
        with pytest.raises(WebError):
            Line(address).request("GET", "/api/states", timeout=0.2)
        assert time.monotonic() - started < 1


def test_settings_say_where_the_home_is(tmp_path):
    assert read_settings(tmp_path) == Settings()
    (tmp_path / "settings.toml").write_text('hub = "http://home-hub:8123/"\ntoken_file = "hub.key"\n')
    assert read_settings(tmp_path) == Settings("http://home-hub:8123", tmp_path / "hub.key")
    for wrong in (
        "hub = ",
        'hub = "http://x"',
        'hub = "http://x"\ntoken_file = 3',
        'token = "secret"',
        'hub = "home"\ntoken_file = "x"',
    ):
        (tmp_path / "settings.toml").write_text(wrong)
        with pytest.raises(BadSettingsError, match=r"settings\.toml"):
            read_settings(tmp_path)


def test_a_key_that_others_can_read_is_not_used(tmp_path):
    file = tmp_path / "hub.key"
    file.write_text("abc\n")
    file.chmod(0o644)
    with pytest.raises(BadSettingsError, match="chmod 600"):
        read_token(file)
    file.chmod(0o600)
    assert read_token(file) == "abc"
    file.write_text(" \n")
    with pytest.raises(BadSettingsError, match="no key"):
        read_token(file)


@pytest.mark.parametrize("address", ["home-hub:8123", "ftp://home-hub", "http://"])
def test_a_wrong_address_is_said(address):
    with pytest.raises(WebError, match="not an address"):
        Line(address).request("GET", "/")
