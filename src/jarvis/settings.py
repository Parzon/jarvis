"""Where the home is and with which key. Read from settings.toml in the private folder; without it, the virtual home."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

VIRTUAL_HOME = "http://127.0.0.1:8123"


class BadSettingsError(ValueError):
    """The settings cannot be used. The message says why."""


@dataclass(frozen=True)
class Settings:
    """`token_file` is None for the virtual home, where Jarvis makes its own key."""

    hub: str = VIRTUAL_HOME
    token_file: Path | None = None


def read_settings(folder: Path) -> Settings:
    """Read settings.toml. A `token_file` without a folder in front lies beside it."""
    try:
        raw = tomllib.loads((folder / "settings.toml").read_text())
    except FileNotFoundError:
        return Settings()
    except tomllib.TOMLDecodeError as error:
        raise BadSettingsError(f"settings.toml cannot be read: {error}") from error
    if set(raw) != {"hub", "token_file"} or not all(isinstance(value, str) for value in raw.values()):
        raise BadSettingsError('settings.toml needs exactly hub = "http://NAME:8123" and token_file = "FILE"')
    if not raw["hub"].startswith(("http://", "https://")):
        raise BadSettingsError(
            f"the hub's address in settings.toml must begin with http://, not {raw['hub']!r}"
        )
    return Settings(raw["hub"].rstrip("/"), folder / Path(raw["token_file"]).expanduser())


def read_token(file: Path) -> str:
    """The hub's key. Refuses a file that others can read."""
    try:
        if file.stat().st_mode & 0o077:
            raise BadSettingsError(f"others can read the key. Run: chmod 600 {file}")
        token = file.read_text().strip()
    except OSError as error:
        raise BadSettingsError(f"the key of the home cannot be read: {error}") from error
    if not token or any(letter.isspace() for letter in token):
        raise BadSettingsError(f"there is no key in {file}")
    return token
