# SynthScan product scope and cleanup

## Product

SynthScan is a Windows companion for Star Citizen. It combines supported game
telemetry, local history, account-backed personal data, game reference tools,
and optional mining recognition in a desktop app and HUD. It must identify the
source and age of information, and show unavailable when a source cannot support
a current value.

## Keep

- Local Game Telemetry for session, actor, vehicle, weapon, event, server
  performance, and network data actually present in the installed game build.
- Game-log events as historical observations, not replacements for live state
  or complete account records.
- Authenticated account features when the service identifies the player and
  returns the requested data.
- Local session, mission, wallet, mining, blueprint, and other player records.
- Installed game catalogs, item and ship search, mining and refinery planning,
  personal history, social tools, market lookups, and patch preparation when
  their own data sources work.
- Optional mining screen recognition, clearly labeled and limited to mining
  tasks. It must not be described as a general telemetry or account reader.

## Remove or retire

- Live shard/server population, restart counts, and entity counts. The
  documented 5.0 telemetry frame does not provide a shard population census.
- Generic `r_DisplayInfo` OCR, its settings, and any claims that it provides
  authoritative current server, network, population, or account data.
- Unsupported log regexes and cached values presented as current telemetry.
- Health scores, latency labels, and status claims that are not calculated from
  a fresh, correctly sourced measurement.
- Duplicate acquisition workers and readers after their verified fields have
  moved to a single telemetry and log state owner.

Do not remove an otherwise useful feature only because one source changed.
Replace its source when a verified one exists; otherwise show the missing value
as unavailable and keep unaffected behavior.

## Telemetry rules

The local service is off by default, listens on localhost, and requires the
player's passphrase. The core stream runs at 20 Hz by default. Debug statistics
are separately enabled and refreshed once per second. The service version is
specific to a Star Citizen release and has no guaranteed backward compatibility.
The game-action API is rate limited and intended to respond to player actions;
SynthScan must not use it for automated gameplay. See the [RSI Telemetry API
guide](https://developers.robertsspaceindustries.com/sc/sdk/5.0.4/telemetry/).

Every live value must have a source, observation time, session identity where
applicable, and an expiry rule. Historical logs, account snapshots, inferred
values, and user-entered values must remain distinguishable from live telemetry.

The field-by-field audit is in [PROJECT_5_0_DEPRECATION_AUDIT.md](../PROJECT_5_0_DEPRECATION_AUDIT.md).

## Workspace cleanup completed

On 23 December 2026, the ignored local release output, research snapshots,
backups, build outputs, profiles, and local player records were removed. The
local installer was verified against the hosted installer before its build
folder was removed. The workspace fell from about 9.9 GB to about 0.3 GB. This
does not change the hosted release or the committed project sources.

## Documentation map

- [README](../README.md): project overview and entry points.
- [Feature guide](feature-details.md): player-facing behavior and limitations.
- [Feature modules](modules.md): install choices and capabilities.
- [5.0 data-path audit](../PROJECT_5_0_DEPRECATION_AUDIT.md): source decisions.
- [Feature capability audit](capability-audit.md): provisional feature-by-feature
  review and next evidence needed.
- [Page-by-page product audit](page-audit.md): page ownership, confirmed limits,
  proposed retirements and implementation order.
- [Release runbook](UPDATING_AND_RELEASES.md): data and publishing procedure.
- [Design standards](../DESIGN.md): required interface and setup standards.
