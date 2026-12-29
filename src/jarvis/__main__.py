"""Command line entry point.

    jarvis say TEXT...        do what a sentence asks; without TEXT the sentence comes on standard input
    jarvis agent              one request of the orchestrator on standard input, JSON lines on standard output
    jarvis home start         the virtual home, on http://127.0.0.1:8123
    jarvis home stop | check
    jarvis hub-files FOLDER   the simple commands as Home Assistant's own sentences, for the hub at home
    jarvis entry              what the orchestrator's agents.toml should say about Jarvis
    jarvis score tune|report  judge the program with the written commands

Exit codes: 0 there is an answer, also when it is no; 1 it cannot be done (standard error says why); 2 wrong usage.
"""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path
from typing import Any

from jarvis import __version__
from jarvis.agent import BadRequestError, serve
from jarvis.conversation import Jarvis
from jarvis.home import HomeAwayError, wait_for_devices
from jarvis.home_assistant import HomeAssistant
from jarvis.house import BadHouseError, House, load, with_everything_enabled
from jarvis.llama import llama_post, model_off
from jarvis.login import Login
from jarvis.model import Post
from jarvis.settings import VIRTUAL_HOME, BadSettingsError, read_settings, read_token
from jarvis.waiting import WaitingRoom

REPOSITORY = Path(__file__).resolve().parents[2]
FOLDER = Path(os.environ.get("JARVIS_FOLDER", Path.home() / "local-ai/private/jarvis-home"))
SOCKET = Path(os.environ.get("JARVIS_MODEL_SOCKET", Path.home() / "local-ai/run/llm.sock"))
NOT_SET_UP = "The way to your home is not set up yet."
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
    hub_files = commands.add_parser("hub-files", help="the simple commands as files for Home Assistant")
    hub_files.add_argument("folder", type=Path)
    home = commands.add_parser("home", help="the virtual home")
    home.add_argument("do", choices=["start", "stop", "check"])
    score = commands.add_parser("score", help="judge the program with the written commands")
    score.add_argument("half", choices=["tune", "report"])
    score.add_argument("--no-model", action="store_true", help="fixed phrases only")
    score.add_argument(
        "--in-virtual-home", action="store_true", help="in Home Assistant instead of in memory"
    )
    score.add_argument(
        "--hub-sentences", action="store_true", help="judge Home Assistant's own sentences instead"
    )
    score.add_argument(
        "--round-trip-ms", type=float, default=0.0, help="delay on the way to the virtual home"
    )
    score.add_argument(
        "--lost-share", type=float, default=0.0, help="share of requests on that way that break"
    )
    score.add_argument(
        "--save", type=Path, required=True, help="one line per command; a run cut off continues from it"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the arguments, run the command, return the exit code."""
    arguments = _parser().parse_args(argv)
    try:
        house = load(arguments.house.read_text())
        if arguments.command == "score":
            house = with_everything_enabled(
                house
            )  # the path of the lock is judged, though it is closed today
        if arguments.command == "home":
            return _home(house, arguments.do)
        if arguments.command == "score":
            return _score(house, arguments)
        if arguments.command in ("entry", "hub-files"):
            return _write_for_others(house, arguments)

        if arguments.command == "agent":
            return _agent(house)
        return _say(house, arguments)
    except (BadHouseError, BadRequestError, HomeAwayError, BadSettingsError, OSError) as error:
        is_setup = isinstance(error, BadHouseError | BadSettingsError | OSError)
        # what an agent writes there is read aloud; `jarvis say` tells the details
        print(NOT_SET_UP if arguments.command == "agent" and is_setup else error, file=sys.stderr)
        return 1


def _virtual_home(house: House, address: str = VIRTUAL_HOME) -> HomeAssistant:
    return HomeAssistant(house, address, Login(FOLDER / "login.json", VIRTUAL_HOME).token)


def _home_of_settings(house: House) -> HomeAssistant:
    settings = read_settings(FOLDER)
    if settings.token_file is None:
        return HomeAssistant(house, settings.hub, Login(FOLDER / "login.json", settings.hub).token)
    token = read_token(settings.token_file)
    return HomeAssistant(house, settings.hub, lambda: token)


def _jarvis(house: House, post: Post) -> Jarvis:
    return Jarvis(house, _home_of_settings(house), WaitingRoom(FOLDER / "waiting.json"), post)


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


def _write_for_others(house: House, arguments: argparse.Namespace) -> int:
    if arguments.command == "entry":
        from jarvis.entry import entry

        print(entry(house), end="")
        return 0
    _write_hub_files(house, arguments.folder)
    print(f"Copy what is in {arguments.folder} into the configuration folder of Home Assistant.")
    return 0


def _write(file: Path, text: str) -> bool:
    """Write the file if it is not so already. Returns whether it was written."""
    from jarvis.waiting import write_whole

    if file.exists() and file.read_text() == text:
        return False
    file.parent.mkdir(parents=True, exist_ok=True)
    write_whole(file, text)
    return True


def _write_hub_files(house: House, folder: Path) -> bool:
    """The simple commands for Home Assistant itself."""
    from jarvis.hub_sentences import files

    return any([_write(folder / place, text) for place, text in files(house).items()])


def _home(house: House, do: str) -> int:
    # Imported here: a sentence must not wait for what only this command needs.
    from jarvis import container
    from jarvis.virtual_home import configuration

    if do == "stop":
        container.stop()
        print("The virtual home is stopped. What it knows stays in", FOLDER)
        return 0
    settings = FOLDER / "config"
    settings.mkdir(parents=True, exist_ok=True)
    is_new = _write_hub_files(house, settings) | _write(settings / "configuration.yaml", configuration(house))
    problem = container.check_configuration(settings)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    print("Home Assistant accepts the configuration.")
    if do == "start":
        if is_new:
            container.stop()  # one that runs has read the old file
        container.start(settings)
        Login(FOLDER / "login.json", VIRTUAL_HOME).prepare()
        wait_for_devices(house, _virtual_home(house))
        print(f"The virtual home runs on {VIRTUAL_HOME}. User and password are in {FOLDER / 'login.json'}")
    return 0


def _score(house: House, arguments: argparse.Namespace) -> int:
    from jarvis.score import Command, MixedModelsError, Trial, halves, load_commands, run, table
    from jarvis.slow_link import Road, slow_link
    from jarvis.trial import BusyError, TrialError, attempt, attempt_on_hub, one_at_a_time

    if arguments.hub_sentences and not arguments.in_virtual_home:
        print("--hub-sentences needs --in-virtual-home", file=sys.stderr)
        return 2
    commands = halves(load_commands((REPOSITORY / "evaluation/commands.jsonl").read_text(), house))[
        arguments.half
    ]
    post = model_off if arguments.no_model else llama_post(SOCKET, SCORE_WAITS_SECONDS)
    home = _virtual_home(house) if arguments.in_virtual_home else None
    road = Road(arguments.round_trip_ms, arguments.lost_share)
    alone = one_at_a_time(FOLDER / "score.lock") if home else nullcontext()
    try:
        with alone, slow_link(VIRTUAL_HOME, road) as address:

            def trial(command: Command) -> Trial:
                if arguments.hub_sentences:
                    return attempt_on_hub(house, _virtual_home(house), command)
                link = (
                    _virtual_home(house, address) if home and road != Road() else None
                )  # a new line each time
                return attempt(house, post, home, command, link)

            print(table(run(commands, trial, house, arguments.save)))
    except (TrialError, MixedModelsError, BusyError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
