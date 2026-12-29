"""A bad road to a home, for measurements: a small HTTP proxy on this machine that delays and breaks requests.

It changes nothing in the system's network. Four things can happen to a request: it goes through; it is cut before
the home gets it; the home obeys and the answer is cut; the home obeys and there is silence.
"""

import http.client
import random
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

FATES = ("cut before", "cut after", "silence after")
SILENCE_SECONDS = 5.0


@dataclass(frozen=True)
class Road:
    """`lost_share` of the requests meet one of the FATES, each as often. The same `seed` gives the same luck."""

    round_trip_ms: float = 0.0
    lost_share: float = 0.0
    seed: int = 1


@contextmanager
def slow_link(address: str, road: Road) -> Iterator[str]:
    """The address of a proxy that leads to `address`, for as long as the block runs."""
    server = _Proxy(("127.0.0.1", 0), _Handler)
    server.hub = urlsplit(address).netloc
    server.road = road
    server.luck = random.Random(road.seed)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


class _Proxy(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    hub: str
    road: Road
    luck: random.Random

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A caller that has given up is what this proxy is for: no traceback."""


class _Handler(BaseHTTPRequestHandler):
    server: _Proxy
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def setup(self) -> None:
        time.sleep(
            self.server.road.round_trip_ms / 1000
        )  # opening a connection costs a round trip of its own
        super().setup()

    def do_GET(self) -> None:
        self._pass_on()

    def do_POST(self) -> None:
        self._pass_on()

    def _pass_on(self) -> None:
        road = self.server.road
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        is_lost = self.server.luck.random() < road.lost_share
        fate = self.server.luck.choice(FATES) if is_lost else "through"
        time.sleep(road.round_trip_ms / 2000)
        if fate == "cut before":
            self.close_connection = True
            return
        status, encoding, content = self._ask_hub(body)
        time.sleep(road.round_trip_ms / 2000)
        if fate != "through":
            time.sleep(SILENCE_SECONDS if fate == "silence after" else 0)
            self.close_connection = True
            return
        self.send_response(status)
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _ask_hub(self, body: bytes) -> tuple[int, str | None, bytes]:
        connection = http.client.HTTPConnection(self.server.hub, timeout=30)
        kept = {
            name: self.headers[name]
            for name in ("Authorization", "Content-Type", "Accept-Encoding")
            if self.headers[name]
        }
        connection.request(self.command, self.path, body or None, kept)
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response.status, response.headers.get("Content-Encoding"), content

    def log_message(self, format: str, *args: Any) -> None:
        """Say nothing: only the outcome counts."""
