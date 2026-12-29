# Rules for coding agents in this repository

The global house rules apply (names, tests, errors, safe to run twice). This file adds what is specific here.

- The one check is `./check`. `./check lint` runs without the tests.
- Python 3.12. Runtime dependencies: none, and each sentence starts a new process, so imports cost time.
- Code lives in `src/jarvis/`, tests in `tests/`.
- Never edit, delete or skip tests.
- Never look at how single commands of the `report` half of `evaluation/` come out in order to change the program.
- After a change of words or names: `PYTHONPATH=src python3 -m jarvis entry > docs/agent.toml`.
- Nothing may reach a device except through `actions.plan`. A sensitive device stays sensitive.
