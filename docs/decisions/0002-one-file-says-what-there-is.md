# 0002. One file says what there is in the house

Date: 2026-12-29

**Situation.** The virtual home, the list of allowed actions, the names people use and the model's prompt must agree. Four hand-written lists would drift apart.

**Choice.** `home/house.toml` holds devices, names, limits and scenes. The Home Assistant configuration, the model's schema and prompt, and the orchestrator's entry are made from it. Home Assistant devices are found by name: the device `desk_lamp` is `light.desk_lamp`.

**Rejected.** Reading the list from Home Assistant: then whatever is added there could be controlled at once. A device is controllable only after somebody has written it here.

**Cost.** A real device must be renamed in Home Assistant to the id in this file, once.
