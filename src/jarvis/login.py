"""Jarvis's own user in Home Assistant, made without a person at the screen.

The password is written down before the user is made, so a start that was cut off can be done again.
"""

import json
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from jarvis.home import AWAY, HomeAwayError
from jarvis.settings import BadSettingsError
from jarvis.waiting import write_whole
from jarvis.web import WebError, request

USER = "jarvis"
EARLY_SECONDS = 60  # take a new token this long before the old one ends


class Login:
    """The only reader and writer of login.json: the password, the long key, and the short key in use."""

    def __init__(self, path: Path, address: str, now: Callable[[], float] = time.time) -> None:
        self.path = path
        self.address = address
        self._client = f"{address}/"
        self._now = now

    def prepare(self) -> None:
        """Make the user if there is none, and log in. Safe to repeat. Raises HomeAwayError."""
        known = self._known()
        if "password" not in known:
            known = {"user": USER, "password": secrets.token_urlsafe(18)}
            self._save(known)
        try:
            if self._is_new():
                user = {
                    "client_id": self._client,
                    "name": "Jarvis",
                    "username": USER,
                    "password": known["password"],
                    "language": "en",
                }
                request(self.address, "POST", "/api/onboarding/users", user, timeout=30)
            flow = {
                "client_id": self._client,
                "handler": ["homeassistant", None],
                "redirect_uri": self._client,
            }
            started = request(self.address, "POST", "/auth/login_flow", flow, timeout=30)
            answer = {"client_id": self._client, "username": USER, "password": known["password"]}
            code = request(
                self.address, "POST", f"/auth/login_flow/{started['flow_id']}", answer, timeout=30
            )["result"]
            self._keep(known, self._keys(grant_type="authorization_code", code=code))
        except (WebError, KeyError, TypeError, StopIteration) as error:
            raise HomeAwayError(f"Home Assistant did not let Jarvis in: {error}") from error

    def _is_new(self) -> bool:
        """Is there no user yet? Home Assistant removes this page after the first visit is finished."""
        try:
            steps = request(self.address, "GET", "/api/onboarding")
        except WebError as error:
            if error.status == 404:
                return False
            raise
        return not next(step["done"] for step in steps if step["step"] == "user")

    def token(self) -> str:
        """A key that is good now. Raises HomeAwayError, or BadSettingsError when there never was one."""
        known = self._known()
        if known.get("access_token") and known["good_until"] - EARLY_SECONDS > self._now():
            return str(known["access_token"])
        if "refresh_token" not in known:
            raise BadSettingsError("Jarvis has no key to the house yet. Run: jarvis home start")
        try:
            return self._keep(
                known, self._keys(grant_type="refresh_token", refresh_token=known["refresh_token"])
            )
        except WebError as error:
            raise HomeAwayError(AWAY) from error

    def _keys(self, **fields: str) -> dict[str, Any]:
        keys = request(self.address, "POST", "/auth/token", urlencode({"client_id": self._client, **fields}))
        if not isinstance(keys, dict):
            raise WebError("no keys came back")
        return keys

    def _keep(self, known: dict[str, Any], keys: dict[str, Any]) -> str:
        fresh = {"access_token": keys["access_token"], "good_until": self._now() + keys["expires_in"]}
        self._save(known | {k: v for k, v in keys.items() if k == "refresh_token"} | fresh)
        return str(keys["access_token"])

    def _known(self) -> dict[str, Any]:
        try:
            return dict(json.loads(self.path.read_text()))
        except (FileNotFoundError, ValueError):
            return {}

    def _save(self, known: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_whole(self.path, json.dumps(known))
