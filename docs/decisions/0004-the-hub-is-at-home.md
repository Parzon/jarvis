# 0004. The hub is at home, and Jarvis is only a guest

Date: 2026-12-29

**Situation.** The server stands in an office, the devices in a home on another network. The office can lose power, and the link can break in the middle of a command.

**Choice.** Home Assistant runs on a small machine at home. Jarvis talks to its REST interface through the owner's Tailscale network, with a key in a private file. Everything that must always work is on the hub: switches, app, routines, and the simple sentences that `jarvis hub-files` makes from the same source as the fixed phrases. Jarvis sends wanted states, never "the other way round", so that sending twice is harmless, and believes only what the hub reports.

**Rejected.** Home Assistant on the server, devices reached through the tunnel: a power cut in the office would take the light switches of the home with it. A WebSocket kept open by a service: it saves two round trips (100 to 300 ms) and costs a service that must be watched; worth another look if the measured times annoy. MQTT between the two: one more program on each side for the same guarantee.

**Cost.** A change of names means copying two files to the hub again. Jarvis cannot do anything at home while the link is down, and says so.
