# Server history telemetry in Star Citizen 5.0

## What changed

Star Citizen 5.0 publishes a versioned local Game Telemetry gRPC service. It streams data from the player's own game client to companion applications. The 5.0 schema adds an official source for client debug statistics that SynthScan's older server history did not collect. CIG says debug statistics are sent only when **Game Telemetry Debug Info** is enabled, and are refreshed once per second. The telemetry service itself is opt-in, requires the game's passphrase, and can change between game releases.

Sources: [CIG Telemetry API overview](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/telemetry/), [CIG Telemetry API 5.0.4 schema](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/api/), [CIG SDK source](https://github.com/cig-oss/starcitizen-sdk).

## Metrics recorded per visit

| Group | Values | Source and interpretation |
| --- | --- | --- |
| Server simulation | Current and average server FPS; observed low/high FPS; server minimum and maximum frame-time bounds; hitch counter peak | `game.debug.server`. It may be absent until the game server reports statistics. Hitch count is shown as a peak counter, not a count of hitches caused during this visit. |
| Game network | Average/min/max ping, average/worst packet loss, average inbound/outbound bandwidth | `game.debug.network`. These describe this client's connection. Ping and packet loss depend on the player's route and local network as well as the service. |
| Game client | Client FPS, frame time, main-thread time, render-thread time, GPU time, VRAM used and budget | `game.debug`. These are useful context for player performance, but are affected by hardware, settings and scene complexity. |
| Local PC | PresentMon FPS and 1% FPS, CPU/GPU utilization, GPU temperature, system RAM/VRAM, Star Citizen process CPU/RAM and read bandwidth | SynthScan's existing local hardware monitor. Values are attached to the active shard visit while the game session token is present. They describe this PC, not the shard. |
| Visit context | Shard ID/name, region, join/leave evidence, duration, locations, notes and interdiction observations | Existing local game-log and app observations. Join/leave timestamps retain their evidence source. |

All metrics are stored as per-visit running averages, sample counts and observed minima/maxima where applicable. The history also computes sample-weighted aggregates for repeated visits to the same exact full shard ID. Old records remain valid and show empty fields for metrics they never captured. No missing value is treated as zero or as evidence that a shard performed badly.

## Population and global server scoring

The published 5.0 telemetry frame has no shard player-count or population field. It reports the local player's game and connection state. SynthScan therefore cannot accurately show current shard population or rank shards from a global/player-wide dataset using this API. Visit aggregates are explicitly personal observations from this PC, and can be compared meaningfully only with their sample coverage and differing local conditions in mind.

## Coverage requirements

To collect CIG debug metrics, the player must enable **Game Telemetry** and **Game Telemetry Debug Info** in Options → Comms, FOIP, VR & Head Tracking, then configure the matching passphrase in SynthScan. Game Telemetry Debug Info is optional and off by default. Without it, the app may still have older server identity/history evidence, but new 5.0 FPS, network, and server-performance values remain unavailable. The API is versioned and not guaranteed backward-compatible, so schema updates must be checked against each new game release.
