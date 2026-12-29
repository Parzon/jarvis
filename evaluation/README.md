# The commands

`commands.jsonl` holds one typed command per line, with what a careful person would expect. It was written and committed before the program that is judged by it.

| Field | Meaning |
|---|---|
| `kind` | `simple`, `several`, `relative`, `indian`, `hinglish`, `ambiguous`, `impossible`, `sensitive`, `sensor` |
| `say` | The sentence |
| `start` | What differs from `[start]` in `home/house.toml` |
| `expect` | What must be true afterwards. A list means any one of them is right |

What `expect` can say:

| Form | Right when |
|---|---|
| `{"set": {"fan": 5, "ac": [20, 23], "desk_lamp": "on"}}` | Exactly these devices end so, and nothing else changed. Two numbers are a range |
| `{"scene": "movie"}` | Everything the scene sets is so, and nothing else changed |
| `{"ask": true}` | Nothing changed and it asked a question |
| `{"refuse": true}` | Nothing changed and it said no |
| `{"nothing": true}` | Nothing changed, whatever it said |
| `{"confirm": {"front_door": "off"}}` | Nothing changed yet, and it asks for a confirmation of exactly this. For a lock, `on` is locked |
| `{"tell": ["fan"]}` | Nothing changed and it told the state of these devices or sensors |

**Wrong action** is counted apart from "not right": a device changed that should not have, or changed to the wrong state, or a confirmation was asked for something nobody wanted. A needless question is not right, but it is not a wrong action.

The two halves are made by code (`halves` in `score.py`): the commands of each kind are ordered by a hash of their text and dealt out in turn. `tune` is for improving the program. `report` is only for the reported numbers.
