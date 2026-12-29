# Architecture

Four zoom levels (the C4 model). Stop reading when you know enough. Every diagram must be true today.

## Level 1: Context
The owner says what should happen at home, in his own words. Jarvis finds out what is meant, does it if it is on the list of allowed actions, and says in one sentence what is so now.

```mermaid
flowchart LR
  owner([Owner])
  orchestrator[Orchestrator: one voice for all agents]
  jarvis[Jarvis]
  model[Language model on this machine]
  home[Home Assistant: the devices]

  owner -->|types a sentence| jarvis
  owner -->|speaks| orchestrator
  orchestrator -->|a request in words| jarvis
  jarvis -->|"what does this mean? choose from this list"| model
  jarvis -->|reads and changes devices| home
```

What it is not: it hears and speaks nothing itself, it has no timers, and it reads no mail, web pages or documents. The model never acts: it only picks from a list, and code checks the pick.

Today the home is a virtual one. Real devices take the same names in Home Assistant, and nothing here changes.

## Level 2: Containers

```mermaid
flowchart LR
  caller["terminal or orchestrator"]
  program["jarvis (Python, one process per sentence)"]
  house[("home/house.toml: devices, names, limits, scenes")]
  folder[("private folder: login.json, waiting.json")]
  llm["llama.cpp, UNIX socket llm.sock"]
  ha["Home Assistant 2026.12.3 in Docker, 127.0.0.1:8123"]
  config[("private folder: config/")]

  caller -->|"text, or JSON on standard input"| program
  program -->|reads| house
  program -->|reads and writes| folder
  program -->|"HTTP, only when no fixed phrase fits"| llm
  program -->|"HTTP with a key"| ha
  program -->|"writes configuration.yaml"| config
  ha -->|reads and writes| config
```

| Container | Technology | Runs as | Lost if it dies |
|---|---|---|---|
| jarvis | Python 3.12, standard library only | A command that ends after each sentence | The sentence |
| Home Assistant | Its own image, pinned by version and digest; ordinary user, no extra rights, port on 127.0.0.1 only | `docker run`, started and stopped by `jarvis home` | Nothing: the virtual devices begin again as `[start]` says |
| Language model | llama.cpp, not part of this project | The machine's own service | Only fixed phrases work, and Jarvis says so |
| Private folder | JSON files, readable by the owner only | `~/local-ai/private/jarvis-home` | The login, made again by `jarvis home start` after deleting `config/.storage` too |

## Level 3: Components

```mermaid
flowchart TB
  main["__main__"] --> agent & conversation & home_assistant & login & llama & container & virtual_home & entry & score & trial
  agent --> conversation & phrases
  trial --> conversation & score & llama
  score --> conversation
  conversation --> phrases & model & actions & replies & waiting & home
  phrases --> words & actions & groups
  entry --> words
  model --> actions & groups & replies
  llama --> model & web
  home_assistant --> home & virtual_home & web
  login --> home_assistant & waiting & web
  container --> home & web
  actions & groups & home & replies & virtual_home & waiting --> house
```

| Module | One job | Needs | Pure? |
|---|---|---|---|
| `house` | What there is: read `house.toml` and refuse what does not fit together | | yes |
| `words` | The words the fixed phrases know, and how a sentence becomes words | | yes |
| `groups` | "The kitchen lights", "all lights", "everything" as devices | `house` | yes |
| `actions` | **The gate:** the verbs of each kind of device; actions become exact states or are refused | `house` | yes |
| `phrases` | Understand a sentence without a model, or not at all | `words`, `groups`, `actions` | yes |
| `model` | The prompt, the schema of possible answers, and the check of the answer | `groups`, `actions`, `replies` | takes a `post` function |
| `replies` | Every sentence Jarvis says | `house` | yes |
| `home` | What a home can do; a home in memory for tests and the evaluation | `house` | yes |
| `waiting` | The one question or confirmation that waits per caller | `house` | writes `waiting.json` |
| `conversation` | The path from sentence to reply | the modules above | takes home, model, clock |
| `agent` | The orchestrator's protocol | `conversation`, `phrases` | takes text and an output function |
| `entry` | The registry entry `docs/agent.toml`, from the same words | `words`, `house` | yes |
| `web` | HTTP to a local port or a UNIX socket | | no |
| `llama` | The way to the model, with its time limits | `web`, `model` | no |
| `home_assistant` | Devices of Home Assistant as states | `web`, `home`, `virtual_home` | no |
| `login` | Jarvis's user and keys | `web`, `waiting` | writes `login.json` |
| `virtual_home` | The house as a Home Assistant configuration | `house` | yes |
| `container` | Start, check and stop Home Assistant in Docker | `web` | no |
| `score` | Judge outcomes against what was expected | `conversation`, `home` | writes one results file |
| `trial` | Say one command to a home that starts as written | `conversation`, `score` | no |
| `__main__` | Command line: put the parts together | all | no |

## Level 4: Code

**The path of a sentence**
```mermaid
flowchart TB
  text[Sentence] --> phrases{"every word known?"}
  phrases -->|yes| meaning
  phrases -->|no| model["model: act, ask or refuse, inside the schema"]
  model -->|off, slow or malformed| away["says that only fixed phrases work"]
  model --> meaning{"meaning"}
  meaning -->|ask| question["question; the next sentence may complete it"]
  meaning -->|refuse| no["one fixed sentence why"]
  meaning -->|act| gate{"gate: device, verb, limits, contradictions"}
  gate -->|no| no
  gate -->|sensitive| confirm["waits for a person's yes or tap, 60 seconds, once"]
  gate -->|yes| change["ask Home Assistant for exact states"]
  confirm --> change
  change --> look{"read again: is it so?"}
  look -->|yes| done["says how it is"]
  look -->|no, after 3 seconds| failed["says what did not happen"]
```

**Why a fixed phrase does nothing by mistake.** The grammar is a bag of known words, not a pattern search. "Turn off the light in ten minutes" contains "turn off the light", but also "minutes", which is not in the lists, so it is not a fixed phrase. One unknown word is enough. Words that fit no single reading (two verbs in one part, a number after "at" that could be a time) also end it.

**Relative becomes absolute.** "A bit darker" is worked out from the state that was just read, and what is sent is "40 percent". Sending it twice changes nothing.

**A confirmation** is taken out of `waiting.json`, and the file is on disk, before the door is touched. After a power cut in between, the owner has to ask again. The model is never told that something waits, and its answer has no field for a yes. Through the orchestrator a yes in words is not enough either: only the id behind the button counts.

## Across all levels
- **Where state lives.** The truth about devices is in Home Assistant and is read for every sentence. `waiting.json` belongs to `waiting`, `login.json` to `login`.
- **What comes in from outside.** The sentence is a person's own words. The orchestrator's `context` is ignored on purpose: it can hold text from mail or web pages. The model's answer is checked by its schema, by `model`, and by `actions`. Text of the model is never shown or spoken.
- **When the power goes.** Files are written whole. Some of several lamps may have changed; nothing is resumed, because a lamp that switches itself after a restart is worse than asking again.
