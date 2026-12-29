"""The way to the language model of this machine: its UNIX socket."""

from pathlib import Path
from typing import Any

from jarvis.model import ModelAwayError, Post
from jarvis.web import WebError, request

HEALTH_SECONDS = 1.0
ANSWER_SECONDS = 45.0  # longer than this and the person has walked to the switch


def llama_post(socket: Path, answer_seconds: float = ANSWER_SECONDS) -> Post:
    """A function that sends a request to the model. Looks first whether the model is there at all."""

    def post(body: dict[str, Any]) -> dict[str, Any]:
        try:
            request(socket, "GET", "/health", timeout=HEALTH_SECONDS)
            answer = request(socket, "POST", "/v1/chat/completions", body, timeout=answer_seconds)
        except WebError as error:
            raise ModelAwayError(str(error)) from error
        if not isinstance(answer, dict):
            raise ModelAwayError("the model answered with something else")
        return answer

    return post


def model_off(_body: dict[str, Any]) -> dict[str, Any]:
    """In place of the model, to see what works without it."""
    raise ModelAwayError("the model is switched off for this")
