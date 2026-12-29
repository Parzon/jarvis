"""HTTP with nothing but the standard library: to a port on this machine, or to a UNIX socket."""

import http.client
import json
import socket
from collections.abc import Mapping
from pathlib import Path
from typing import Any


class WebError(Exception):
    """The other side did not answer, or answered with an error. The message says which."""


class _SocketConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


def request(
    place: str | Path,
    method: str,
    path: str,
    body: Any = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = 5,
) -> Any:
    """Send one request, return the JSON that comes back. `place` is "host:port" or the path of a socket."""
    connection = (
        _SocketConnection(str(place), timeout)
        if isinstance(place, Path)
        else http.client.HTTPConnection(place, timeout=timeout)
    )
    sent = dict(headers or {})
    if isinstance(body, str):
        sent.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif body is not None:
        body = json.dumps(body)
        sent["Content-Type"] = "application/json"
    try:
        connection.request(method, path, body, sent)
        response = connection.getresponse()
        content = response.read()
        if response.status >= 400:
            raise WebError(f"{method} {path}: status {response.status}")
        return json.loads(content) if content else None
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise WebError(f"{method} {path}: {error or type(error).__name__}") from error
    finally:
        connection.close()
