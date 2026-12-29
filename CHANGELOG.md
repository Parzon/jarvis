# Changelog

## 0.1.0 (29 December 2026)
- A virtual home in Home Assistant, made from one file.
- Typed sentences: fixed phrases in English and Hindi, the language model for the rest, a check of every action, and a confirmation for the lock.
- `jarvis agent` for the orchestrator, with its registry entry.
- 186 written commands, and a program that judges by them.
- The home may be on another network: address and key of the hub are settings, a change is done only when the hub reports it, and broken connections are measured with a proxy (`--round-trip-ms`, `--lost-share`).
- `jarvis hub-files`: the simple commands as Home Assistant's own sentences, for when the server is out of reach.
- The lock is known but not enabled.
- A failure is told so that no part of it, heard alone, sounds like a success: "I could not switch off the bedroom light."
