# Jarvis

Control a house by typed sentences: fixed phrases first, a local language model for the rest, and code that checks every action

**Status:** just started. Nothing here works yet.

## What it does

One paragraph and one real example of the output.

## Run it

```bash
git clone https://github.com/Parzon/jarvis && cd jarvis
./check                      # needs uv (https://docs.astral.sh/uv/)
uv run python -m jarvis --help
```

## How it is built

See [docs/architecture.md](docs/architecture.md). Decisions that are hard to reverse are in [docs/decisions/](docs/decisions/).

## Limits

What it does not do, and what is known to be weak.

## Licence

MIT
