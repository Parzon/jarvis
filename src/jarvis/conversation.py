"""From a sentence to an action and a reply. The one path every caller takes."""

import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from jarvis import phrases, replies
from jarvis.actions import Act, Ask, Meaning, NotAllowedError, Plan, Refuse, plan
from jarvis.home import AWAY, Home, HomeAwayError, Readings, agrees
from jarvis.house import Device, House, State
from jarvis.model import ModelAwayError, Post, interpret
from jarvis.waiting import Waiting, WaitingRoom
from jarvis.words import plain

LONGEST = 300  # characters; a command is a sentence, not a document
YES = {"yes", "yes please", "yes do it", "confirm", "haan", "haan ji", "ji haan"}
NO = {"no", "no thanks", "cancel", "stop", "nahi", "never mind"}
ABSOLUTE = ("on", "off", "set", "scene")
LIMIT_SECONDS = 3.0  # by then a change is reported, or it is not called done
TRY_SECONDS = 1.2  # one request; a broken connection must leave time for another
PAUSE_SECONDS = 0.05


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
    clock: Callable[[], float] = time.monotonic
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
            planned = self._plan_without_looking(text)
            if planned:
                return self._act(planned, "phrases", Readings({}))
            reading = self._read()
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

    def _plan_without_looking(self, text: str) -> Plan | None:
        """The plan for a fixed phrase that does not depend on how things are now, such as "fan off".

        Over a slow link this saves a round trip. The hub's answer to the change shows how things are.
        """
        meaning = phrases.understand(self.house, {}, text)
        if not isinstance(meaning, Act) or any(action.do not in ABSOLUTE for action in meaning.actions):
            return None
        try:
            return plan(self.house, dict.fromkeys(self.house.devices, State(False)), meaning.actions)
        except NotAllowedError:
            return None  # said again, with the reason, on the way that looks first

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
        return self._act(Plan(changes=known), "confirmation", self._read())

    def _act(self, planned: Plan, by: str, reading: Readings) -> Reply:
        """Change what is not yet as wished. It is done when the home reports it so, not when it was sent."""
        changed = {n: wish for n, wish in planned.changes.items() if not agrees(reading.states.get(n), wish)}
        already = {n: reading.states[n] for n in planned.changes if n not in changed}
        states = self._make_true(changed, reading.states)
        if states is None:
            return Reply("failed", replies.not_known(self.house, changed), by, changed)
        missing = {name: wish for name, wish in changed.items() if not agrees(states.get(name), wish)}
        if missing:
            return Reply("failed", replies.not_changed(self.house, missing), by, changed)
        said = []
        if planned.changes:
            said.append(replies.done(self.house, {name: states[name] for name in changed}, already))
        if planned.tell or not planned.changes:
            said.append(replies.told(self.house, states, reading.values, planned.tell))
        return Reply(
            "done" if planned.changes else "told", " ".join(said), by, changed, told=tuple(planned.tell)
        )

    def _make_true(
        self, wishes: Mapping[str, State], before: Mapping[str, State]
    ) -> Mapping[str, State] | None:
        """Ask for the wishes until the home reports them. Returns its last report, or None when it is silent.

        After a broken connection it looks first and sends again only what is not so. That is safe because
        a wish is a state ("off", "40 percent") and never "the other way round".
        """
        states = dict(before)
        ends = self.clock() + LIMIT_SECONDS
        must_send, was_sent, is_silent, has_looked = True, False, False, False
        while not _all_true(wishes, states) and self.clock() < ends:
            is_sending, has_looked = must_send, False
            try:
                if is_sending:
                    must_send = False
                    for devices, wish in self._together(wishes, states):
                        states |= self.home.change(devices, wish, self._try_for(ends))
                        was_sent = True
                else:
                    self.pause(PAUSE_SECONDS)
                    states = dict(self.home.read(self._try_for(ends)).states)
                    must_send, is_silent, has_looked = is_silent, False, True
            except HomeAwayError as error:
                was_sent = was_sent or (is_sending and error.was_sent)
                must_send, is_silent = not was_sent, True  # what certainly never arrived may be sent at once
                self.pause(PAUSE_SECONDS)
        if _all_true(wishes, states):
            return states
        if not was_sent:
            raise HomeAwayError(AWAY, was_sent=False)
        if has_looked:
            return states
        try:
            return self.home.read(TRY_SECONDS).states  # the time is over: how is it now?
        except HomeAwayError:
            return None

    def _try_for(self, ends: float) -> float:
        return min(TRY_SECONDS, max(0.1, ends - self.clock()))

    def _together(
        self, wishes: Mapping[str, State], states: Mapping[str, State]
    ) -> list[tuple[list[Device], State]]:
        """What is not yet so, with everything that one request can do in one."""
        groups: dict[tuple[str, State], list[Device]] = {}
        for name, wish in wishes.items():
            if not agrees(states.get(name), wish):
                device = self.house.devices[name]
                groups.setdefault((device.kind, wish), []).append(device)
        return [(devices, wish) for (_kind, wish), devices in groups.items()]

    def _read(self) -> Readings:
        """How everything is now, with a second try when the first one breaks."""
        ends = self.clock() + LIMIT_SECONDS
        while True:
            try:
                return self.home.read(self._try_for(ends))
            except HomeAwayError:
                self.pause(PAUSE_SECONDS)
                if self.clock() >= ends:
                    raise


def _all_true(wishes: Mapping[str, State], states: Mapping[str, State]) -> bool:
    return all(agrees(states.get(name), wish) for name, wish in wishes.items())
