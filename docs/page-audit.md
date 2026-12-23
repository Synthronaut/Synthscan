# SynthScan page-by-page product audit

**Working baseline: 23 December 2026.** This audit turns the feature inventory
into page responsibilities. It is based on the checked-in interface, module
definitions, data-path review, and existing tests. A source may be technically
available without making its information a good fit for a page.

## Page contract

Every page must answer one player question. Data appears on the page that owns
that question; other pages may link to it or show a small, clearly sourced
summary. Each displayed value needs an identified source and freshness behavior.
Tests must check page placement and exclusions as well as rendering. “Not
observed” and “not supported by this source” remain distinct from zero.

The audit uses these dispositions:

- **Keep:** the task and source fit; improve only where a concrete defect exists.
- **Repair:** the task remains useful and a supported source or action exists.
- **Move:** the information belongs to another page; make one page its owner.
- **Retire:** remove an unsupported claim or a feature with no defensible core
  task. Preserve player records unless separately proven obsolete.
- **Verify:** source or live behavior is not established well enough to claim
  that a feature works or is impossible.

## Page decisions

| Page | What belongs here | Remove, move, or retire | What remains or is the target | Feasibility and evidence |
| --- | --- | --- | --- | --- |
| **Home** | Current game/session status, this-session recap, useful entry points. | Move detailed records and repeated controls to their owning pages. Do not imply that missed history can be reconstructed. | A compact launch/session hub with source-labeled recap and shortcuts. | **Repairable.** Local session, account, and observed log records already exist; preserve their separate provenance. |
| **Citizens** | Saved player tags and local history; live social features only if current supported service reads succeed. | Retire claims of a complete shard roster, live friends/party/chat, and social actions while the denied service path is paused. Move buyer advertisements to Buyer Alerts. | Keep saved local records; show live features as unavailable until fresh supported responses are demonstrated. | **Paused in current release.** The 5.0 live social requests were denied and are blocked before connection. Saved local tags are not evidence of current presence. |
| **Buyer Alerts** | UEX buyer watches, matching offers, prices, quality, marketplace messages, and their check times. | Tagged-player appearance notices have been moved to Citizens. Broad “live” copy was replaced with actual message polling and buyer-watch cadence. | A buyer-workflow page: create, pause, refresh, inspect, and remove watches; open the source advertisement. | **Repair in progress.** UEX offers and local watch state exist. Source categories now separate citizen alerts from UEX notices. |
| **Settings / integrations** | App preferences, installed modules, account and UEX connection setup, telemetry passphrase, privacy and update controls. | Remove feature content that is only repeated here. Do not suggest a connection is healthy just because a key is saved. | Settings grouped by app, data connection, privacy, and installed features, with a status from each real source. | **Keep.** Settings have direct read/write commands; health must come from source status, not saved configuration alone. |
| **Day/Night Forecast** | Plan light at a selected system, body, and destination; save local preferences and observations. | Retire claims of exact on-site lighting where terrain, weather, buildings, or instance alignment are not modeled. | Keep the calculator and clearly label estimates and user observations. | **Keep / verify coverage.** The daylight parity suite checks 1,428 cases; catalogue completeness and live location alignment need separate validation. |
| **Piracy & Flight** | Personal flight history, ship use, destruction events with a locally matched killer ID, jurisdiction transitions, and manual interdiction reports. | Remove AI/player target classification based on class-name heuristics. Remove “safe to interdict,” array-disable, and crime-reporting advice inferred from an old jurisdiction transition. Remove any nearby-player or fleet census implication. | A personal flight/event log. Label jurisdiction as the last Game.log transition; label destruction counts as local killer-ID matches; preserve manual pulls as user reports. | **Repair / verify.** The audited Game Telemetry API does not supply attacker/weapon attribution. Game.log destruction rows may include killer and owner IDs, so a local-ID match can be shown with that narrow label; AI/player hull classification still needs verified source evidence. |
| **Missions & Ledger** | Local mission lifecycle observations, 5.0 local balance samples, historical account snapshots, and contract notifications, each with its own source and freshness. | Retire current-reputation claims and rank alerts while authenticated reads fail; retire reconstructed party payout splits or implied transaction-level completeness. Do not merge account snapshots and logs into one source of truth. | Keep observed history and local balance samples with explicit source/freshness; show current reputation unavailable until verified post-patch reads resume. | **Partially available.** The installed 5.0 profile has mission log observations and local UEC samples, but no post-patch reputation observations; authenticated mission/wallet/reputation calls are failing. |
| **Inventory & Materials** | Personal inventory scope, owned/unowned records, mining materials, recipes, and account storage views. | Remove any wording that implies mounted/equipped or unavailable entitlement items were fully enumerated. Keep catalog presence separate from ownership. | Separate account inventory from reference recipes and manual ownership checkboxes; show source and coverage. | **Keep / verify coverage.** The account entity graph is a snapshot of supported storage scope. Mounted items or unavailable entitlement streams may be absent. |
| **Telemetry** | Local PC/game performance, crash diagnosis, benchmarks, and current game-session actor/vitals/vehicle/contract state. | Move shard visit history and player social roster elsewhere. Do not merge game FPS, PC FPS, RTT, and server FPS into an unlabeled health score. | One telemetry dashboard with clearly separated game state, PC performance, and crash/history sections. | **Keep / consolidate.** Game Telemetry and local performance/crash sources exist; each keeps its own units, timestamp, and freshness. |
| **Servers / Server History** | Current shard identity and connection state, personal shard visits, names/notes, hop history, per-visit server-performance observations. | Move player name, vitals, vehicle, and contracts to Telemetry. Retire server age, reset time, restart count, population, and entity-count claims. | A personal shard/visit page: “where was I, when, and what did this PC observe?” | **Keep / repair.** Full shard IDs, Game.log, and debug server FPS are available. Server creation/reset and census data are not supported by audited 5.0 sources. |
| **Mining Diary / Refinery** | Personal mining runs, manual notes, refinery orders, collected receipts, and supported screen-read imports. | Retire automatic values when OCR is absent, partial, or uncertain. Do not call estimated completion “collected stock.” | Personal work records with manual, OCR, and confirmed game-notice values distinguished. | **Keep / verify.** Planning and records are independent of OCR. Recognition is feasible only for individually supported screens and installed modules. |
| **Automatic Acceptance** | Passive notices of incoming shared contracts or requests, if still supported. | Retire automated key sending as a default or core companion behavior; it can send input to the focused game and is easy to confuse with telemetry actions. | Keep passive, player-controlled notices; acceptance should be an explicit in-game/player action. | **Retire automated input; keep notices if source-tested.** It is technically possible as focused-window input, but has a poor safety/product boundary and is not a supported telemetry automation channel. |
| **Rock Bookmarks** | Player-created saved rock/mining observations and notes. | Remove any field presented as a verified current location or live scan if it is only user-entered or historical. | Keep as personal mining memory and link back to Mining/Diary. | **Keep.** Local saved records are valid regardless of live telemetry; label manual versus captured details. |
| **Item Directory** | Searchable item, ship, component, recipe, and blueprint reference pages; source-linked public prices. | Retire stale “current price” language when cached; do not treat a catalog match as player ownership. | Keep as a reference and lookup page with patch/source/cache age and unknown values. | **Keep / repair.** Installed catalogs and UEX feeds exist; their freshness and ID coverage can be measured independently. |
| **Executive Hangar** | Personal ship/board records and separately labeled community schedule estimates. | Remove implied account verification from local checklists and avoid presenting estimated timers as authoritative live schedules. | Keep owned/local records distinct from community schedule data. | **Keep / verify.** Local records are feasible; schedule precision depends on the public source and its update age. |
| **Fate Roulette** | Optional player-selected challenge/randomizer activity. | Remove from the core navigation if it has no supported Star Citizen task or active player value. Keep it optional and out of default install/navigation until demonstrated useful. | Treat as an optional community mini-tool, not a core companion capability. | **Retire from core; preserve its module boundary.** It is technically functional but independent of game data and session support. |
| **In-game HUDs** | Small, immediate mining, finder, mission, hangar, or server context while the game is running. | Remove duplicated full-page tables, stale values, unsupported population, and controls that act without a player gesture. | Each HUD presents only the few values and actions needed in that activity, with a route to its desktop owner page. | **Keep / consolidate.** Existing native views and module gates are tested. Validate each against the exact source and use context. |

## Confirmed retirements versus open verification

These are not open product debates: generic `r_DisplayInfo` OCR, population
history, guessed server age/reset/restart data, and unsupported server/entity
counts are already retired or must remain unavailable. Game Telemetry does not
identify an attacker or weapon for a kill. A specific Game.log destruction row
can contain killer and owner IDs; the UI must state when it only matched the
local killer ID, and must not infer a target's AI/player status from heuristics.

Other behaviors are **not** called impossible merely because the present build
is broken. Mining OCR must be checked screen by screen; account inventory must
be checked against supported scope; UEX and hangar data need source-age checks;
and game telemetry needs seat, reconnect, and debug-off fixtures plus a live
session observation before claims expand.

## Implementation order

1. **Done:** fix clear page-boundary errors. Live player/vehicle telemetry now
   belongs to Telemetry; tagged-citizen alerts belong to Citizens; Buyer Alerts
   shows UEX notices and explicit polling cadence.
2. **Done:** remove unsupported piracy safety advice and AI/player target
   attribution; label log-derived killer-ID matches and jurisdiction history.
3. Review Home and page navigation for repeated content and dead routes.
4. Verify uncertain 5.0-dependent screens and account scopes against fixtures
   and a live game session before retiring their surrounding workflows.

## Evidence

- [5.0 data-path audit](../PROJECT_5_0_DEPRECATION_AUDIT.md)
- [Server-history limits](../SERVER_HISTORY.md)
- [Capability audit](capability-audit.md)
- [Feature modules](modules.md)
- [RSI 5.0.4 Telemetry guide](https://developers.robertsspaceindustries.com/sc/sdk/5.0.4/telemetry/)
