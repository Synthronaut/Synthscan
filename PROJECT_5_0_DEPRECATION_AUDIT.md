# Star Citizen 5.0 data-path audit

This audit compares SynthScan's data paths with the installed `sc-alpha-5.0.0`
build and RSI's published [Star Citizen 5.0.4 Telemetry API
guide](https://developers.robertsspaceindustries.com/sc/sdk/5.0.4/telemetry/).
The game API is version-specific and does not promise compatibility across game
releases. Findings about local files apply to the build inspected; the official
guide is the source for the published 5.0 API contract.

## Supported 5.0 sources

- **Local Game Telemetry:** session/game state; player vitals, location,
  jurisdiction, CrimeStat, wallet balance, and tracked contract; vehicle,
  weapon, and turret state when applicable; and discrete lifecycle events.
- **Optional debug statistics:** client/server performance, network statistics,
  video memory, and shard identity. This section is off by default and refreshed
  once per second. It does not report a complete shard or server population.
- **Authenticated account services:** the player's own supported mission,
  wallet, reputation, blueprint, and inventory data, when the account identity
  and response are verified.
- **Game.log:** historical session transitions, locations, contract and reward
  notices, mining text, and other observed events. A log is not a complete
  account snapshot or a reliable source for live population or all combat data.
- **Installed game data:** reference catalogs for ships, items, locations,
  recipes, materials, mission definitions, reward blueprints, and destinations.
  Catalog presence does not prove account ownership.
- **Mining recognition:** optional local screen reading for mining signatures
  and supported mining workflows only.

## Retired paths

The generic `r_DisplayInfo` capture and OCR path has been removed, along with its
readers, probes, tests, generated captures, and user setting that wrote the cvar
to `user.cfg`. Old population log parsing and population history are also gone.
New telemetry samples and live interfaces do not contain guessed shard/server
population, restart counts, or entity counts. Existing UI surfaces show those
values as unavailable. Historical user values are not promoted to current data.

## Feature limits

- **Citizens / roster:** available social group members and resolved names are
  not a complete shard census or presence API.
- **Inventory:** an authenticated entity graph is a snapshot of the supported
  storage scope; mounted/equipped items and unavailable entitlement streams may
  be absent.
- **Missions:** account responses are authoritative when available. Log
  reconstruction is a historical trace; missing party payout or reputation
  splits are not inferred.
- **Combat:** lifecycle events and some vehicle-destroyed log lines exist, but
  the audited telemetry schema does not report attacker or weapon for a kill.
- **Health and latency:** show only values computed from fresh, identified
  sources. Missing measurements must not produce a healthy score or substitute
  a generic network probe for game latency.
- **Game actions:** RSI documents a rate-limited action API for responses to
  player actions and prohibits using the Telemetry service to automate
  gameplay. SynthScan does not use telemetry actions as an automation loop.

## Release alignment

The hosted release manifest checked on 23 December 2026 still reported game
version `4.10.4`. It must be updated as part of the 5.0 release and data sync;
this audit alone does not establish that the currently published installer
contains the reviewed 5.0 implementation or catalogs.
