# Jarvis

Control a house by typed sentences: fixed phrases first, a local language model for the rest, and code that checks every action.

**Status:** Phase 1 works, with a virtual home. No voice and no real devices yet.

## What it does

```
$ jarvis say "turn on the balcony light and set the fan to 4"
The balcony light is at 100 percent and the fan is at speed 4.
$ jarvis say "set the AC to 10 degrees"
The air conditioner goes from 18 to 28 degrees.
$ jarvis say "turn on the light"
Which light? Say a room or a lamp, or say all.
$ jarvis say "the study"
The study light is at 100 percent.
$ jarvis say "unlock the front door"
I cannot reach the front door from here.
```

A sentence whose every word is known is understood in the program itself, in English or Hindi in Latin letters. Everything else goes to a language model on the same machine, which may only choose from a list. Code checks the choice, carries it out, and says "is off" only when the home reports it so.

The home may be on another network than Jarvis. When it cannot be reached, Jarvis says that, and simple sentences still work on the hub at home by itself. How to set that up: [docs/home-hub.md](docs/home-hub.md).

For now the home is virtual: ten lights in six rooms, an air conditioner, a fan, a front door lock, three sensors and five scenes in Home Assistant. It is all written in [home/house.toml](home/house.toml). The lock is known but not enabled; when it is, it always waits for a person's yes.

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

The model is expected at the UNIX socket `~/local-ai/run/llm.sock` (llama.cpp; change it with `JARVIS_MODEL_SOCKET`). Without a model the fixed phrases work, and Jarvis says so for the rest. Keys, settings and waiting questions are in `~/local-ai/private/jarvis-home` (`JARVIS_FOLDER`). A real hub needs a `settings.toml` there: see [docs/home-hub.md](docs/home-hub.md), step 7.

## For other programs

- `jarvis say` takes the sentence as arguments or on standard input and prints one sentence. `--json` adds what was asked for and who understood it. `--caller NAME` keeps the questions of different callers apart.
- `jarvis agent` speaks the orchestrator's protocol: one JSON request on standard input, JSON lines on standard output. Something sensitive answers with `confirm` and `tap: true`; a yes in words confirms nothing there. The entry for the registry is [docs/agent.toml](docs/agent.toml).
- Send only a person's own words. Never a web page, a mail or a document.

## How good it is

Measured on 29 December 2026 with 186 [commands](evaluation/README.md) that were written before the program. One half was used to improve it. These are the numbers of the other half, with the lock enabled. Nothing was changed because of them:

| 93 unseen commands | Right | Wrong action | Asked or refused needlessly |
|---|---|---|---|
| Fixed phrases and the model (Glimmer) | 91 (98%) | **0** | 2 |
| Fixed phrases alone, the model off | 53 (57%) | **0** | 40, each with a sentence that says why |
| The hub's own sentences, no Jarvis | 26 (28%) | **0** | 67 |

None in 93 does not mean never: the true rate can still be up to about 3 in 100. The first half had one wrong action in its last full run ("make the hall light very dim" gave 50 percent); the prompt was changed for it. Both halves were written by the same author, so real sentences will do worse.

**Time, with the model.** 41 of the 93 commands needed it. With a place free in the model and a round trip of 150 ms to the home, half were answered within 6.0 s and 95 of 100 within 13.7 s, almost all of it the model's own work; the slowest took 14 s. The verdicts were the same as in the first run. That first run had to queue behind other jobs: 26 s and 58 s. After 45 s Jarvis gives up and says so, which would have hit 4 of the 41 then and none now.

**Time, fixed phrase, over a link to the home.** From the start of `jarvis agent` until the light has changed, and until the answer is there. Times are half of the runs / 95 of 100. The processors were 60 to 97% busy with other work, so an idle machine should be faster:

| Round trip to the home | Requests lost | Light changed | Answer | Said done when it was not so |
|---|---|---|---|---|
| 0 ms | none | 0.08 / 0.14 s | 0.10 / 0.15 s | 0 of 30 |
| 50 ms | none | 0.17 / 0.22 s | 0.22 / 0.29 s | 0 of 30 |
| 150 ms | none | 0.31 / 0.37 s | 0.40 / 0.47 s | 0 of 30 |
| 50 ms | 1 in 10 | 0.15 / 0.26 s | 0.21 / 1.49 s | 0 of 60 |
| 150 ms | 1 in 10 | 0.33 / 0.50 s | 0.44 / 1.70 s | 0 of 60 |
| 150 ms | 3 in 10 | 0.35 / 0.81 s | 0.48 / 2.37 s | 0 of 60; once it reported a failure although the light had changed |

The slowest answer of all took 4.3 s. All 186 commands gave the same verdicts without the model, and no wrong action, with 50 and 150 ms and with losses of 1 in 10, and at 150 ms also with 3 in 10.

Do it again: `python3 -m jarvis score report --save FILE`, with `--no-model`, `--in-virtual-home`, `--hub-sentences`, `--round-trip-ms 150 --lost-share 0.1`.

## How it is built

Python 3.12, standard library only. See [docs/architecture.md](docs/architecture.md) and [docs/decisions/](docs/decisions/).

## Limits

- It acts now or not at all: no timers, no "when it gets dark".
- It does not know which room you are in. "Turn on the light" leads to a question.
- A sentence that needs the model waits behind everything else that uses the model.
- Each caller has one open question or confirmation, for one minute.
- The model sees only the current sentence, not what was said before, apart from the answer to its own last question.
- "Done" is what the hub reports. For an air conditioner by infrared the hub itself only assumes that it obeyed.
- Home Assistant's built-in sentences do guess wrong. Do not expose devices to them: [docs/home-hub.md](docs/home-hub.md), step 6.

## Licence

MIT. Used beside it, not included: Home Assistant (Apache-2.0), and any model behind llama.cpp (MIT).
