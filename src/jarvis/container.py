"""Home Assistant in Docker: one pinned version, on a port of this machine only, as an ordinary user."""

import os
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path

from jarvis.home import HomeAwayError
from jarvis.web import WebError, request

IMAGE = (
    "ghcr.io/home-assistant/home-assistant:2026.12.3"
    "@sha256:fa89e5dd48140095bf5294949a4c8fdf5fd1bcf25bd2ef5b94638a68a140bbae"
)
NAME = "jarvis-home"
PORT = 8123
PLACE = f"127.0.0.1:{PORT}"
START_SECONDS = 180


def _docker(*arguments: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *arguments], text=True, capture_output=True, timeout=600, check=False
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as error:
        raise HomeAwayError(f"Docker does not work here: {error}") from error


def _limits(folder: Path) -> Sequence[str]:
    user = f"{os.getuid()}:{os.getgid()}"
    locked = [
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "2g",
        "--cpus",
        "2",
        "--pids-limit",
        "512",
    ]
    return ["--user", user, *locked, "-v", f"{folder}:/config", "--entrypoint", "python3"]


def check_configuration(folder: Path) -> str:
    """Home Assistant's own opinion of the configuration. An empty text means it is fine."""
    script = ["-m", "homeassistant", "--script", "check_config", "--config", "/config"]
    result = _docker("run", "--rm", "--network", "none", *_limits(folder), IMAGE, *script)
    said = (result.stdout + result.stderr).strip()
    is_fine = result.returncode == 0 and "Failed config" not in said and "Invalid config" not in said
    return "" if is_fine else said or "check_config failed"


def start(folder: Path) -> None:
    """Start the container unless it runs, and wait until it answers. Raises HomeAwayError."""
    if not is_running():
        _docker("rm", "-f", NAME)  # one that has ended; its data are in the folder
        made = _docker(
            "run",
            "-d",
            "--name",
            NAME,
            "-p",
            f"{PLACE}:8123",
            *_limits(folder),
            IMAGE,
            "-m",
            "homeassistant",
            "--config",
            "/config",
        )
        if made.returncode:
            raise HomeAwayError(f"Home Assistant did not start: {made.stderr.strip()[-300:]}")
    until = time.monotonic() + START_SECONDS
    while time.monotonic() < until:
        try:
            request(f"http://{PLACE}", "GET", "/api/onboarding")
            return
        except WebError as error:
            if (
                error.status is not None
            ):  # it answers; this page is gone once somebody has finished the first visit
                return
            time.sleep(0.5)
    raise HomeAwayError(
        f"Home Assistant does not answer after {START_SECONDS} seconds. See: docker logs {NAME}"
    )


def stop() -> None:
    """Stop and remove the container. The folder stays."""
    _docker("stop", "--time", "30", NAME)
    _docker("rm", "-f", NAME)


def is_running() -> bool:
    return _docker("inspect", "-f", "{{.State.Running}}", NAME).stdout.strip() == "true"
