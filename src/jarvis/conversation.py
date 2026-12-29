"""From a sentence to an action and a reply. The one path every caller takes."""

import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from jarvis import phrases, replies
from jarvis.actions import Act, Ask, Meaning, NotAllowedError, Plan, Refuse, plan
from jarvis.home import Home, HomeAwayError, Readings, agrees
from jarvis.house import House, State
from jarvis.model import ModelAwayError, Post, interpret
from jarvis.waiting import Waiting, WaitingRoom
from jarvis.words import plain

LONGEST = 300  # characters; a command is a sentence, not a document
YES = {"yes", "yes please", "yes do it", "confirm", "haan", "haan ji", "ji haan"}
NO = {"no", "no thanks", "cancel", "stop", "nahi", "never mind"}
SETTLE_SECONDS = 3.0


@dataclass(frozen=True)
class Reply:
    """`kind` is done, told, question, confirm, refused, unavailable or failed. `by` says who understood it."""

    kind: str
    text: str
    by: str = "phrases"
    changed: Mapping[str, State] = field(default_factory=dict)
    to_confirm: Mapping[str, State] = field(default_factory=dict)
    confirm_id: str = ""
    told: tuple[str, ...] = ()


@dataclass(frozen=True)
class Jarvis:
    """The house, the way into it, and what else is needed, all handed in from outside."""

    house: House
    home: Home
    waiting: WaitingRoom
    post: Post
    now: Callable[[], float] = time.time
    pause: Callable[[float], None] = time.sleep
    new_id: Callable[[], str] = secrets.token_hex

    def confirm(self, confirm_id: str, caller: str) -> Reply:
        """Do what waits under this id, once. The caller vouches that a person has agreed."""
        waiting = self.waiting.take(caller, self.now())
        try:
            if not waiting or not waiting.wishes or waiting.id != confirm_id:
                return Reply("refused", replies.TOO_LATE, "confirmation")
            return self._confirmed(waiting)
        except HomeAwayError as error:
            return Reply("failed", str(error), "nobody")

    def answer(self, text: str, caller: str = "terminal", yes_counts: bool = True) -> Reply:
        """Do what the sentence asks, or say why not. `text` must be a person's own words, never a page or a mail.

        With `yes_counts` false a yes in words confirms nothing: only `confirm` does. For callers with a microphone.
        """
        words = " ".join(plain(text))
        waiting = self.waiting.take(caller, self.now())  # whatever is said next, an old question is over
        if not words or len(text) > LONGEST:
            return Reply("refused", replies.TOO_LONG)
        try:
            if words in YES | NO:
                return self._yes_or_no(words in YES, waiting, caller, yes_counts)
            reading = self.home.read()
            meaning, by, full = self._understand(reading, text, waiting.text if waiting else "")
            return self._carry_out(meaning, by, full, reading, caller)
        except ModelAwayError:
            return Reply("unavailable", replies.MODEL_AWAY, "nobody")
        except HomeAwayError as error:
            return Reply("failed", str(error), "nobody")

    def _yes_or_no(self, is_yes: bool, waiting: Waiting | None, caller: str, yes_counts: bool) -> Reply:
        if not waiting or not waiting.wishes:
            return Reply("refused", replies.CANCELLED if waiting else replies.NOTHING_WAITS)
        if not is_yes:
            return Reply("refused", replies.CANCELLED, "confirmation")
        if yes_counts:
            return self._confirmed(waiting)
        self.waiting.put(caller, waiting)  # the button stays good
        return Reply("refused", replies.ONLY_A_TAP, "confirmation")

    def _understand(self, reading: Readings, text: str, asked: str) -> tuple[Meaning, str, str]:
        """Fixed phrases first; then as the answer to the last question; then the model."""
        meaning = phrases.understand(self.house, reading.states, text)
        if asked and not isinstance(meaning, Act):
            text = phrases.completed(self.house, asked, text)
            meaning = phrases.understand(self.house, reading.states, text)
        if meaning:
            return meaning, "phrases", text
        return interpret(self.post, self.house, reading.states, text), "model", text

    def _carry_out(self, meaning: Meaning, by: str, text: str, reading: Readings, caller: str) -> Reply:
        if isinstance(meaning, Refuse):
            return Reply("refused", replies.REFUSALS[meaning.why], by)
        if isinstance(meaning, Ask):
            self.waiting.put(caller, Waiting(self.now(), text=text))
            return Reply("question", replies.question(self.house, meaning.about), by)
        try:
            planned = plan(self.house, reading.states, meaning.actions)
        except NotAllowedError as refusal:
            return Reply("refused", str(refusal), by)
        if planned.to_confirm:
            confirm_id = self.new_id()
            self.waiting.put(caller, Waiting(self.now(), confirm_id, planned.to_confirm))
            text = replies.confirmation(self.house, planned.to_confirm)
            return Reply("confirm", text, by, to_confirm=planned.to_confirm, confirm_id=confirm_id)
        return self._act(planned, by, reading)

    def _confirmed(self, waiting: Waiting) -> Reply:
        known = {name: wish for name, wish in waiting.wishes.items() if name in self.house.devices}
        return self._act(Plan(changes=known), "confirmation", self.home.read())

    def _act(self, planned: Plan, by: str, reading: Readings) -> Reply:
        """Change what is not yet as wished, and look whether it came true."""
        changed = {n: wish for n, wish in planned.changes.items() if not agrees(reading.states.get(n), wish)}
        already = {n: reading.states[n] for n in planned.changes if n not in changed}
        for name, wish in changed.items():
            self.home.change(self.house.devices[name], wish)
        after = self._settled(changed) if changed else reading
        missing = {name: wish for name, wish in changed.items() if not agrees(after.states.get(name), wish)}
        if missing:
            return Reply("failed", replies.not_changed(self.house, missing), by, changed)
        said = []
        if planned.changes:
            said.append(replies.done(self.house, {name: after.states[name] for name in changed}, already))
        if planned.tell or not planned.changes:
            said.append(replies.told(self.house, after.states, after.values, planned.tell))
        return Reply(
            "done" if planned.changes else "told", " ".join(said), by, changed, told=tuple(planned.tell)
        )

    def _settled(self, wishes: Mapping[str, State]) -> Readings:
        waited = 0.0
        reading = self.home.read()
        while waited < SETTLE_SECONDS and not all(
            agrees(reading.states.get(n), w) for n, w in wishes.items()
        ):
            self.pause(0.05)
            waited += 0.05
            reading = self.home.read()
        return reading
