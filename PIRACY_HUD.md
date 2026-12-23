# Piracy HUD

Open **HUD + → Piracy**. The HUD can show fresh server performance and network
statistics from Star Citizen's local Game Telemetry service when the game and
player enable debug statistics and SynthScan has the passphrase. These fields
expire when their source stops updating. Population, restart counts, and entity
counts are unavailable and are not estimated.

The Piracy view also provides a manual wait timer and available log-derived
crime/interdiction reports. The timer does not detect a snare, arrivals, nearby
ships, or catches. Missing reports do not prove that no interdiction occurred.

See [the 5.0 data-path audit](PROJECT_5_0_DEPRECATION_AUDIT.md) for source limits
and [the feature guide](docs/feature-details.md) for the other HUD modes.
