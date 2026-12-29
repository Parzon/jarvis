"""HTTP with nothing but the standard library: to an address, or to a UNIX socket."""

import gzip
import http.client
import json
import socket
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


class WebError(Exception):
    """The other side did not answer, or answered with an error. The message says which.

    `status` is the number of the error it answered with, or None when it did not answer at all.
    `was_sent` is false when it certainly got nothing, because there was no connection yet.
    """

    def __init__(self, message: str, status: int | None = None, was_sent: bool = True) -> None:
        super().__init__(message)
        self.status = status
        self.was_sent = was_sent


class _SocketConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


class Line:
    """A connection that stays open between requests: over a slow link every new one costs a round trip.

    After any trouble it is closed, and the next request opens a new one. Nothing is ever sent twice from here.
    """

    def __init__(self, address: str | Path) -> None:
        """`address` is a URL such as "http://home-hub:8123", or the path of a socket."""
        self._address = address
        self._connection: http.client.HTTPConnection | None = None

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 5,
    ) -> Any:
        """Send one request and return the JSON that comes back, all within `timeout`. Raises WebError."""
        ends = time.monotonic() + timeout
        sent = {"Accept-Encoding": "gzip", **(headers or {})}
        if isinstance(body, str):
            sent.setdefault("Content-Type", "application/x-www-form-urlencoded")
        elif body is not None:
            body = json.dumps(body)
            sent["Content-Type"] = "application/json"
        was_sent = False
        try:
            connection = self._connection or _open(self._address, timeout)
            self._connection = connection
            if connection.sock is None:
                connection.timeout = timeout
                connection.connect()
            self._limit(connection, ends)
            was_sent = True
            connection.request(method, path, body, sent)
            response = connection.getresponse()
            self._limit(connection, ends)
            content = response.read()
            if response.status >= 400:
                raise WebError(f"{method} {path}: status {response.status}", response.status)
            if response.headers.get("Content-Encoding") == "gzip":
                content = gzip.decompress(content)
            return json.loads(content) if content else None
        except (OSError, EOFError, http.client.HTTPException, ValueError) as error:
            self.close()
            raise WebError(f"{method} {path}: {error or type(error).__name__}", None, was_sent) from error

    def close(self) -> None:
        """Hang up. The next request opens a new connection."""
        if self._connection:
            self._connection.close()
        self._connection = None

    @staticmethod
    def _limit(connection: http.client.HTTPConnection, ends: float) -> None:
        left = ends - time.monotonic()
        if left <= 0:
            raise TimeoutError("no answer in time")
        if connection.sock is not None:  # it is None when the last piece is already here
            connection.sock.settimeout(left)


def _open(address: str | Path, timeout: float) -> http.client.HTTPConnection:
    if isinstance(address, Path):
        return _SocketConnection(str(address), timeout)
    parts = urlsplit(address)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"{address!r} is not an address like http://home-hub:8123")
    made = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    return made(parts.hostname, parts.port, timeout=timeout)


def request(
    address: str | Path,
    method: str,
    path: str,
    body: Any = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = 5,
) -> Any:
    """One request on a connection of its own."""
    line = Line(address)
    try:
        return line.request(method, path, body, headers, timeout)
    finally:
        line.close()
