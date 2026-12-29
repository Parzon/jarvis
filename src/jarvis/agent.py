"""Jarvis as an agent of the orchestrator: one request on standard input, JSON lines on standard output."""

import json
from collections.abc import Callable, Mapping
from typing import Any

from jarvis import phrases
from jarvis.conversation import Jarvis, Reply
from jarvis.home import Readings
from jarvis.house import House

CALLER = "orchestrator"


class BadRequestError(ValueError):
    """The request does not follow the protocol."""


def serve(jarvis: Jarvis, text: str, say: Callable[[Mapping[str, Any]], None]) -> str:
    """Answer one request. Returns "" or, when there is no answer, the sentence for standard error.

    "context" is not used: it may hold what other agents read in mail or on the web, and nothing of that may
    reach a model that can choose an action here. A yes in words confirms nothing, only "confirmed" does.
    """
    try:
        raw = json.loads(text)
        request, said, confirmed = (
            str(raw.get(name) or "").strip() for name in ("request", "said", "confirmed")
        )
    except (ValueError, AttributeError) as error:
        raise BadRequestError("the request is not a JSON object") from error
    if confirmed:
        reply = jarvis.confirm(confirmed, CALLER)
    elif request or said:
        reply = jarvis.answer(chosen(jarvis.house, request, said), CALLER, yes_counts=False)
    else:
        raise BadRequestError('the request has neither "request" nor "said"')
    return _tell(reply, say)


def chosen(house: House, request: str, said: str) -> str:
    """The owner's own words when they are a fixed phrase, otherwise the request as the orchestrator worded it."""
    if said and phrases.understand(house, Readings(house.start).states, said):
        return said
    return request or said


def _tell(reply: Reply, say: Callable[[Mapping[str, Any]], None]) -> str:
    if reply.kind == "failed":
        return reply.text
    if reply.kind == "confirm":
        say({"confirm": {"id": reply.confirm_id, "text": reply.text, "tap": True}})
    else:
        say({"reply": reply.text})
    return ""
