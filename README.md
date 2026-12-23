# SynthScan

SynthScan is a Windows companion app for Star Citizen. It brings verified game
telemetry, personal records, reference data, and optional mining screen reading
into one desktop app and in-game HUD.

## Product boundaries

- Read live state from the game's local telemetry service when the player opts
  in and provides the passphrase. Treat missing or stale values as unavailable.
- Use installed game data for reference lookups and screen reading only for
  features that need it, such as mining recognition.
- Keep account-owned records local. Do not infer ownership, server population,
  or live server health from stale logs or screen layouts.
- Favor player initiated controls. The proposed removal of automatic game input
  is recorded in the cleanup roadmap.

Star Citizen's [5.0.4 telemetry API](https://developers.robertsspaceindustries.com/sc/sdk/5.0.4/telemetry/) is version-specific and may change between game releases.
The API is versioned and may change between game releases.

## Start here

- [Design standards](DESIGN.md)
- [Feature guide](docs/feature-details.md)
- [Optional feature modules](docs/modules.md)
- [Feature and 5.0 capability audit](docs/capability-audit.md)
- [Page-by-page product audit](docs/page-audit.md)
- [Star Citizen 5.0 data-path audit](PROJECT_5_0_DEPRECATION_AUDIT.md)
- [Cleanup roadmap](docs/cleanup-roadmap.md)
- [Build instructions](BUILDING.md)
- [Release and data update process](docs/UPDATING_AND_RELEASES.md)

For players, download the current installer from the [SynthScan release hub](https://synthscan.158-101-88-35.sslip.io/releases/).
