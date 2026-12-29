"""Command line entry point.

    jarvis say TEXT...        do what a sentence asks; without TEXT the sentence comes on standard input
    jarvis agent              one request of the orchestrator on standard input, JSON lines on standard output
    jarvis home start         the virtual home, on http://127.0.0.1:8123
    jarvis home stop | check
    jarvis entry              what the orchestrator's agents.toml should say about Jarvis
    jarvis score tune|report  judge the program with the written commands

Exit codes: 0 there is an answer, also when it is no; 1 it cannot be done (standard error says why); 2 wrong usage.
"""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from jarvis import __version__
from jarvis.agent import BadRequestError, serve
from jarvis.conversation import Jarvis
from jarvis.home import Home, HomeAwayError, wait_for_devices
from jarvis.home_assistant import HomeAssistant
from jarvis.house import BadHouseError, House, load
from jarvis.llama import llama_post, model_off
from jarvis.login import Login
from jarvis.model import Post
from jarvis.waiting import WaitingRoom

PLACE = "127.0.0.1:8123"
REPOSITORY = Path(__file__).resolve().parents[2]
FOLDER = Path(os.environ.get("JARVIS_FOLDER", Path.home() / "local-ai/private/jarvis-home"))
SOCKET = Path(os.environ.get("JARVIS_MODEL_SOCKET", Path.home() / "local-ai/run/llm.sock"))
SCORE_WAITS_SECONDS = 1800.0  # the evaluation may queue behind other work; a person may not


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jarvis", description="Control a house with typed sentences.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--house", type=Path, default=REPOSITORY / "home/house.toml", help="what there is in the house"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    say = commands.add_parser("say", help="do what a sentence asks")
    say.add_argument("text", nargs="*")
    say.add_argument("--json", action="store_true", help="the whole reply as one JSON object")
    say.add_argument("--no-model", action="store_true", help="fixed phrases only")
    say.add_argument("--caller", default="terminal", help="whose questions and confirmations these are")
    commands.add_parser("agent", help="answer one request of the orchestrator")
    commands.add_parser("entry", help="the entry for the orchestrator's agents.toml")
    home = commands.add_parser("home", help="the virtual home")
    home.add_argument("do", choices=["start", "stop", "check"])
    score = commands.add_parser("score", help="judge the program with the written commands")
    score.add_argument("half", choices=["tune", "report"])
    score.add_argument("--no-model", action="store_true", help="fixed phrases only")
    score.add_argument("--real", action="store_true", help="in the running virtual home instead of in memory")
    score.add_argument(
        "--save", type=Path, required=True, help="one line per command; a run cut off continues from it"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the arguments, run the command, return the exit code."""
    arguments = _parser().parse_args(argv)
    try:
        house = load(arguments.house.read_text())
        if arguments.command == "home":
            return _home(house, arguments.do)
        if arguments.command == "score":
            return _score(house, arguments)
        if arguments.command == "entry":
            from jarvis.entry import entry

            print(entry(house), end="")
            return 0
        if arguments.command == "agent":
            return _agent(house)
        return _say(house, arguments)
    except (BadHouseError, BadRequestError, HomeAwayError, OSError) as error:
        print(error, file=sys.stderr)
        return 1


def _real_home(house: House) -> HomeAssistant:
    return HomeAssistant(house, PLACE, Login(FOLDER / "login.json", PLACE).token)


def _jarvis(house: House, post: Post) -> Jarvis:
    return Jarvis(house, _real_home(house), WaitingRoom(FOLDER / "waiting.json"), post)


def _say(house: House, arguments: argparse.Namespace) -> int:
    text = " ".join(arguments.text) or sys.stdin.read()
    jarvis = _jarvis(house, model_off if arguments.no_model else llama_post(SOCKET))
    reply = jarvis.answer(text, arguments.caller)
    if arguments.json:
        print(json.dumps(asdict(reply), ensure_ascii=False))
    else:
        print(reply.text, file=sys.stderr if reply.kind == "failed" else sys.stdout)
    return 1 if reply.kind == "failed" else 0


def _agent(house: House) -> int:
    def line(what: Any) -> None:
        print(json.dumps(what, ensure_ascii=False), flush=True)

    ask = llama_post(SOCKET)

    def post(body: dict[str, Any]) -> dict[str, Any]:
        line({"activity": "Working out what you mean"})
        return ask(body)

    problem = serve(_jarvis(house, post), sys.stdin.read(), line)
    if problem:
        print(problem, file=sys.stderr)
    return 1 if problem else 0


def _home(house: House, do: str) -> int:
    # Imported here: a sentence must not wait for what only this command needs.
    from jarvis import container
    from jarvis.virtual_home import configuration
    from jarvis.waiting import write_whole

    if do == "stop":
        container.stop()
        print("The virtual home is stopped. What it knows stays in", FOLDER)
        return 0
    settings = FOLDER / "config"
    settings.mkdir(parents=True, exist_ok=True)
    file, text = settings / "configuration.yaml", configuration(house)
    is_new = not file.exists() or file.read_text() != text
    write_whole(file, text)
    problem = container.check_configuration(settings)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    print("Home Assistant accepts the configuration.")
    if do == "start":
        if is_new:
            container.stop()  # one that runs has read the old file
        container.start(settings)
        Login(FOLDER / "login.json", PLACE).prepare()
        wait_for_devices(house, _real_home(house))
        print(f"The virtual home runs on http://{PLACE}. User and password are in {FOLDER / 'login.json'}")
    return 0


def _score(house: House, arguments: argparse.Namespace) -> int:
    from jarvis.score import MixedModelsError, halves, load_commands, run, table
    from jarvis.trial import TrialError, attempt

    commands = halves(load_commands((REPOSITORY / "evaluation/commands.jsonl").read_text(), house))[
        arguments.half
    ]
    post = model_off if arguments.no_model else llama_post(SOCKET, SCORE_WAITS_SECONDS)
    home: Home | None = _real_home(house) if arguments.real else None
    try:
        print(
            table(run(commands, lambda command: attempt(house, post, home, command), house, arguments.save))
        )
    except (TrialError, MixedModelsError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
