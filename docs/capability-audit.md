# SynthScan feature and 5.0 capability audit

**Status: review draft, 23 December 2026.** This records the repository's
present feature inventory and source boundaries. A disposition marked
*provisional* is not a claim of successful live-game validation. No gameplay
workflow should be removed or redesigned based only on a missing source field.

## Decision rules

For each user-visible capability, record:

1. **Source:** telemetry field, game log event, installed game record, account
   service, public service, local observation, or screen recognition.
2. **Evidence:** exact build/proto or record, representative fixture, and live
   observation where the feature depends on live behavior.
3. **Freshness and identity:** when it was observed, which session it belongs
   to, how long it can be shown as current, and what happens after disconnect.
4. **Failure behavior:** explicit unavailable or stale state; never substitute
   an estimate or a value from a different source without labelling it.
5. **Product decision:** keep, repair, replace, retire, or explore, with the
   user value and maintenance cost stated.

## Feature inventory

| Feature | Current source and implementation | 5.0 capability fit | Provisional disposition and evidence needed |
| --- | --- | --- | --- |
| **SynthStrings & Reputation** | Managed English `global.ini`; current reputation points require fresh verified authenticated account readings. | 5.0 Game Telemetry contains no reputation field. The audited installed profile has no post-patch reputation observations and authenticated reads are failing. | **Keep SynthStrings; suspend current-reputation display.** Remove owned stale numeric annotations, preserve historical records, and do not show rank/point estimates or alerts until a fresh current-patch account sample is verified. |
| **Mining Tools** | Bundled mining/catalog references, configured ship profiles, manual diary and refinery records. | Planning and personal records do not depend on telemetry being present. | **Keep.** Validate bundled reference provenance and make manual versus observed values clear. |
| **Live Mining Recognition** | Optional local game-window capture/OCR for signatures, rock contents and supported terminal screens. | No general mining composition feed is implied by the telemetry API. The source remains screen content for these workflows. | **Repair / verify.** Test each supported panel and resolution on the installed build; label partial reads and retain manual entry. |
| **Crafting & Blueprints** | Installed game records/catalogs, reward catalog, account-backed ownership where available, local checkboxes. | Mostly independent of live telemetry. Catalog presence is not proof of ownership. | **Keep / validate data.** Check obtainable-reward rules and 5.0 record extraction separately from account ownership. |
| **Item & Ship Finder** | Installed reference catalogs plus UEX/public market and vehicle services. | Independent of the telemetry stream; price and catalog freshness are separate concerns. | **Keep / repair source checks.** Validate 5.0 IDs, catalog coverage, cache age and unknown offers. |
| **Server HUD** | Game Telemetry for debug server/network fields and shard identity; Game.log for lifecycle and naming observations. | 5.0 supports direct client/server performance and network values when debug info is enabled, and shard identity when supplied. | **Keep / repair.** Field-by-field check freshness, debug-off behavior, shard naming and disconnect transitions. |
| **Server History** | Timestamped shard and visit observations from Game.log and telemetry. | Supports observed visits and identifiers, not continuous server uptime or a population census. | **Keep with narrower claims.** Verify join/hop/reconnect sequences; do not infer restart time or uninterrupted uptime. |
| **Citizens / People** | Supported account/social requests and current-shard member results. | Not a complete shard census and not a substitute for presence/account services. | **Keep / repair independently.** Verify identity, pagination/limits, scope and stale roster presentation. |
| **Piracy & Flight Telemetry** | Game Telemetry, personal flight records, log-derived interdiction reports, and a manual wait timer. | Telemetry can support vehicle/flight state and debug networking. It does not supply population, nearby-ship census, catches, or every combat attribution. | **Replace old population concepts; explore a flight dashboard.** First validate ship/seat transitions, instruments and available event fields. Keep the wait timer explicitly manual. |
| **Missions & Ledger** | Local Game.log lifecycle observations, local telemetry balance samples, historical account data and authenticated service reads when available. | Telemetry can add current tracked-contract/objective and observed wallet balance; it cannot reconstruct transactions, mission outcomes or reputation. Audited 5.0 account calls are currently failing. | **Keep observed history; suspend current account claims.** Compare sources without merging them into one implied source of truth; show current reputation unavailable. |
| **Hangars & Compboards** | Local entitlement/record extraction, local inventory and public schedule/community data. | Separate from telemetry. Inventory coverage depends on the account service and installed records. | **Keep / validate coverage.** Check 5.0 inventory scope and item identity; retain uncertainty for mounted or missing items. |
| **Day/Night Forecast** | Bundled body/location catalogue and local solar calculations. | No live telemetry dependency. | **Keep.** Validate catalogue coverage and calculation output independently. |
| **Automatic Acceptance** | Game.log prompt observation and optional focused-window key input; saved disabled by default. | Telemetry game actions are a separate API, disabled by default and documented for responses to player actions, not automation loops. | **Policy review before expanding.** Validate current notification/key behavior and decide whether this opt-in input feature remains in product scope. Do not use telemetry actions to automate acceptance. |
| **AFK input helper** | Local idle/focus observations and synthetic mouse input. | Not a telemetry feature; telemetry cannot make unattended input policy-compliant. | **Policy review separately.** Decide product scope and acceptable safeguards before additional work. |
| **Patch Preparation & Staging** | Local launcher/game manifests, files and staged patch artifacts. | Independent of Game Telemetry. | **Keep / verify operationally.** Check current launcher/build formats and preserve safe staging/rollback behavior. |
| **Telemetry dashboard** | Local process performance, crash logs, pinned comparisons, plus the current player, vitals, vehicle, and tracked contract state from Game Telemetry. | This is session state, not server history. Game Telemetry server/network diagnostics may also support the server performance summary, while the detailed player and vehicle fields belong on Telemetry. | **Keep on Telemetry.** Preserve shard identity and visit history on Servers; keep detailed player/vehicle state on the Telemetry page. |

## 5.0 fields to map into product capabilities

The repository's `sc_telemetry.py` currently extracts client FPS, server FPS,
server hitch count, ping, packet loss, inbound bandwidth, shard ID/name, player
handle, wallet balance, CrimeStat, location/jurisdiction/armistice, tracked
contract/objective, player vitals, and a partial vehicle snapshot. It does not
yet expose the full breadth of the API in a product-ready feature set.

The SDK/API also describes vehicle flight/instruments, power, shields, weapons,
turret state, environment, game events, and optional debug details. Treat each
as *candidate capability* until the exact generated 5.0.4 proto field is mapped,
the receiver is tested against real frames, and the UI handles absent fields and
seat/session changes. Use the installed game's exact SDK/protos for a future
game release; do not assume 5.0.4 compatibility carries forward.

The API's action methods are not a general automation channel. Any future action
must be directly initiated by the player, checked against the current action
allowlist and game response, and reviewed against the API's limits.

## Proposed work order

1. **Source map:** annotate each feature's readers, services, caches, UI, and
   tests; identify duplicate telemetry/log ownership and stale fallback paths.
2. **Schema map:** compare bundled 5.0.4 protos with `extract_snapshot`; list
   supported, optional, currently ignored, and unverified fields.
3. **Behavior review:** capture representative menu, on-foot, seated/ship,
   disconnect/reconnect, debug-off, and log-rotation cases. Use synthetic
   fixtures for repeatability; use a parked live session for field confirmation.
4. **Product decision:** finalize each row's disposition and agree on the first
   small set of capabilities that matters most to players.
5. **Implementation slices:** centralize session/source/freshness state first,
   then repair or add one feature at a time. Keep account, logs, installed data,
   public services, and telemetry visibly distinguishable.

## References

- [RSI Telemetry API guide](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/telemetry/)
- [RSI 5.0.4 API reference](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/api/)
- [Current repository feature definitions](../feature_modules.py)
- [5.0 data-path audit](../PROJECT_5_0_DEPRECATION_AUDIT.md)
- [Player-facing feature guide](feature-details.md)
