# 0001. The model chooses from a list and never acts or speaks

Date: 2026-12-29

**Situation.** Home Assistant can hand its device tools straight to a language model. Then the model decides what is called, and words the reply. Other projects report replies that claim things which are not so.

**Choice.** The model gets one question and answers with one JSON object inside a schema made from `house.toml`: act, ask or refuse. Code turns that into exact states, checks limits, holds sensitive devices back for a person, carries it out, reads the state again, and words the reply.

**Rejected.** Home Assistant's own conversation agent with the model behind it: two model calls for each command, thinking that cannot be set, no place for a confirmation the model cannot give. Free tool calls: more ways to be wrong, nothing gained for ten lamps.

**Cost.** A new kind of device needs a verb list in `actions` and words in `words`. Jarvis cannot chat.
