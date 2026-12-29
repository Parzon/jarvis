# Jarvis

Control a house by typed sentences: fixed phrases first, a local language model for the rest, and code that checks every action.

**Status:** Phase 1 works, with a virtual home. No voice and no real devices yet.

## What it does

```
$ jarvis say "turn on the balcony light and set the fan to 4"
The balcony light is at 100 percent and the fan is at speed 4.
$ jarvis say "set the AC to 10 degrees"
The air conditioner goes from 18 to 28 degrees.
$ jarvis say "unlock the front door"
Shall I unlock the front door?
$ jarvis say yes
The front door is unlocked.
```

A sentence whose every word is known is understood in the program itself, in English or Hindi in Latin letters. Everything else goes to a language model on the same machine, which may only choose from a list. Code checks the choice, carries it out, looks whether it came true, and words the reply. A lock always waits for a person.

The home is virtual: ten lights in six rooms, an air conditioner, a fan, a front door lock, three sensors and five scenes in Home Assistant. It is all written in [home/house.toml](home/house.toml).

## Run it

```bash
git clone https://github.com/Parzon/jarvis && cd jarvis
./check                                  # needs uv (https://docs.astral.sh/uv/)
export PYTHONPATH=src
python3 -m jarvis home start             # needs Docker; the image is 2.5 GB. Then http://127.0.0.1:8123 shows the home
python3 -m jarvis say "bedroom light off"
python3 -m jarvis say --json "make it cooler"
python3 -m jarvis home stop
```

The model is expected at the UNIX socket `~/local-ai/run/llm.sock` (llama.cpp; change it with `JARVIS_MODEL_SOCKET`). Without a model the fixed phrases work, and Jarvis says so for the rest. Login and waiting questions are kept in `~/local-ai/private/jarvis-home` (`JARVIS_FOLDER`).

## For other programs

- `jarvis say` takes the sentence as arguments or on standard input and prints one sentence. `--json` adds what changed, and who understood it. `--caller NAME` keeps the questions of different callers apart.
- `jarvis agent` speaks the orchestrator's protocol: one JSON request on standard input, JSON lines on standard output. A lock answers with `confirm` and `tap: true`; a yes in words confirms nothing there. The entry for the registry is [docs/agent.toml](docs/agent.toml).
- Send only a person's own words. Never a web page, a mail or a document.

## How good it is

The evaluation is running; the numbers follow.

## How it is built

Python 3.12, standard library only. See [docs/architecture.md](docs/architecture.md) and [docs/decisions/](docs/decisions/).

## Limits

- It acts now or not at all: no timers, no "when it gets dark".
- It does not know which room you are in. "Turn on the light" leads to a question.
- Each caller has one open question or confirmation, for one minute.
- The model sees only the current sentence, not what was said before, apart from the answer to its own last question.
- Home Assistant's own scenes are there for its screen and for Siri; Jarvis sets the devices itself.

## Licence

MIT. Used beside it, not included: Home Assistant (Apache-2.0), and any model behind llama.cpp (MIT).
