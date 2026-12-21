# SynthScan / Star Citizen 5.0 data-path audit

Audited against the installed LIVE `sc-alpha-5.0.0` build and the current
SynthScan source. The rule for this audit is conservative: a value is **live**
only when the game’s 5.0 telemetry/account service supplies it with an owner
and freshness check. A value seen in an old log format or on a screen is not
treated as live.

## Removed or deprecated app paths

| App path | Previous behavior | 5.0 status | Action |
| --- | --- | --- | --- |
| `ValidatedDisplayInfoReader`, `WindowTelemetryCapture`, `hud_controller.py` capture queue | OCR of `r_DisplayInfo` for FPS, ping, server name, population and restart count | No authoritative 5.0 population/debug feed; screen layout is not an API | Generic capture disabled. The compatibility parser returns no measurements. |
| `IncrementalGameLog` population regex | Parsed `Server: ..., restarts N, pop. [shard N, srv N]` | Legacy/unsupported; not present as a verified 5.0 telemetry source | Removed from ingestion. |
| `shard_pop`, `srv_pop` | Server/shard population pills, history graph and piracy deltas | Not available from the verified local telemetry stream; social `GetShardInfo` self queries are invalid | Removed from HUD and piracy data. UI now reports population unavailable instead of guessing. |
| `restarts`, `entities` | Restart/entity pills and health inputs | Not exposed by the supported 5.0 stream | Removed from new telemetry samples and health claims. Old records are preserved as history. |
| `r_DisplayInfo` acceptance settings | Wrote `r_DisplayInfo` to `user.cfg` and presented it as a telemetry feature | Not a supported account/game data interface | Removed from the acceptance UI; no automatic cvar writes. |

## Still feasible and retained

* Local gRPC `GameTelemetryService` supplies session identity, game/menu state,
  server FPS, network timings, actor vitals/location, current wallet balance,
  current tracked contract, vehicle/weapon state and the documented lifecycle
  events. These are session-scoped and freshness checked.
* Authenticated account services supply the player’s own active mission details,
  wallet (`LedgerService.GetFunds`), reputation (`ReputationService`), blueprint
  ownership (`BlueprintLibraryService`) and entity-graph inventory. Each path
  validates the account/holder and pagination; failures remain explicit rather
  than being replaced with log guesses.
* Game.log remains useful for shard joins/leaves, locations, contract text,
  rewards/wallet deltas, incapacitation/death lifecycle lines, quantum travel,
  mining text and historical visits. It does **not** reliably provide an
  attacker/weapon kill record, authoritative population, complete mission
  payout split, or complete account inventory.
* Static installed data remains useful for ships, locations, recipes, refinery
  materials, mission definitions, reward blueprints and Nyx sites. Static data
  describes the game catalog; it does not prove that an account owns or earned
  an item.
* Mining OCR is retained only for rock-signature recognition. It is not used for
  population, server identity, wallet, missions, inventory or combat data.

## Partial/explicitly limited features

* **Citizens/roster:** social group membership can identify the current
  server-group members and resolve names. It is not a complete shard population
  census or presence API.
* **Knick-knacks:** the authenticated entity-graph snapshot is real account
  inventory data, but mounted/equipped ship items are intentionally excluded and
  entitlement streams may be unavailable. The UI must label this as spare
  storage inventory, not “everything on the account.”
* **Missions:** account service data is authoritative when available; log
  reconstruction is a historical event trace. Party payout/rep splitting is not
  inferred when the service does not return the split.
* **Combat/death:** lifecycle events and some vehicle-destroyed log lines are
  available. The 5.0 telemetry event schema does not include attacker or weapon,
  and the detailed `CActor::Kill` text was absent from the audited logs.
* **Population:** no supported path is currently reliable. The app must show
  unavailable, never a stale/guessed number.

This audit deliberately preserves all player records and old snapshots. It only
removes unsupported values from new live presentation and ingestion.
