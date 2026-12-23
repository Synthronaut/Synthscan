# Mission & Wallet Log audit for Star Citizen 5.0

Audit date: 2026-12-23

## Finding

The feature is not reduced to a single balance. SynthScan has code paths for
mission lifecycle events, owned active missions, full reputation snapshots,
authenticated wallet balances and the new 5.0 local telemetry balance. The
5.0 telemetry schema also exposes the currently tracked contract. These are
distinct evidence sources and should remain labeled as such.

The limitation is transaction-level detail. Neither the public 5.0 telemetry
schema nor the `GetFunds` response path used by SynthScan is an itemized
transaction feed. Two observed balances support a net change only. They cannot
reveal purchases, repairs, transfers, fees or offsetting transactions between
samples. The current UI and exports must not present a net change as a proven
individual payment.

## Evidence reviewed

### Official Star Citizen 5.0 interface

The [CIG Telemetry API overview](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/telemetry/)
states that the local game client runs a passphrase-protected gRPC service on
localhost port 2942; `TelemetryStream` sends game frames (20 Hz by default).
Frames are conditional on the player's situation. The tracked contract is
sent in full once per revision, so a client must retain those details until
the revision changes. Game Telemetry is off by default; debug statistics are
also off by default and only supplied when Game Telemetry Debug Info is on.

The [5.0.4 API reference](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/api/)
lists the `GameTelemetryService` with only `TelemetryStream`,
`ListTriggerableActions` and `TriggerGameAction`. The stream's actor state
contains `uec_balance` and an optional `tracked_contract`. The detailed
[ActorState reference](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/api/sc-game-telemetry-v1/messages/actorstate/)
describes the former as the UEC balance and says the latter is only set while
the player tracks a contract. [ContractDetails](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/api/sc-game-telemetry-v1/messages/contractdetails/)
provides contract definition ID, localized title and giver, visible current
objective, objective counters and optional timeout. CIG explicitly describes
the contract ID as stable across accepts of the same contract; it is not a
unique acceptance/instance ID. The published stream reference has no wallet
transaction rows, reputation fields, mission acceptance/completion outcome,
participant list or reward amount fields.

### SynthScan source and tests

- `sc_telemetry.py` decodes the 5.0 frame, including UEC balance and tracked
  contract details. `tests/test_sc_telemetry.py` exercises these fields against
  the checked-in generated 5.0 protobuf client.
- `mission_log_service.py` samples a fresh local balance only while a game
  process and session token exist and the telemetry sample is less than five
  seconds old. It also queries active missions and wallet data through
  `game_account.OwnAccount`.
- `questing.py` restricts those authenticated calls to read-only methods and
  verifies that queried mission participation, funds owners and reputation
  subjects match the signed-in character. `own_wallet` reads `GetFunds`, which
  supplies balances by currency; it does not read a transaction list.
- `mission_log_service.py` also reads `Game.log` lifecycle markers, the
  `questing_journal.json` and `reputation_snapshot.json` publications. The
  code handles accept notifications, mission-end markers, mission IDs,
  definitions, objectives, share notices, participant observations, reputation
  snapshots and wallet observations. This establishes implemented paths, not
  that every marker/service remains reachable in a live 5.0 session.
- `mission_log.py` computes changes from retained before/after samples and
  retains the source, timestamp and session. Its attribution deliberately
  keeps overlap, large gaps, missing data and multiple mission endings
  ambiguous. Player classifications remain separate from measured facts.
- `tests/test_mission_log_service.py`, `tests/test_mission_log.py` and
  `tests/test_questing.py` cover parsing and synthetic service responses. They
  do not prove that a currently signed-in 5.0 account can still call the remote
  services or that the current live game emits the old `Game.log` markers.

### Installed 5.0 log spot check

The installed LIVE build manifest is `5.0.205.33738` with build ID
`d3a8a3b1-7ae2-45b7-a0e7-771fe5ae2de2`. The local `Game.log` was 4,250,730
bytes at inspection. A read-only scan counted 31
`CLocalMissionPhaseMarker::CreateMarker` lines and all 31 parsed as mission
IDs plus definition IDs; 17 `<EndMission>` lines and all 17 parsed; and 21
literal `Added notification "Contract Accepted:` lines and all 21 parsed as
accepted missions. This is direct evidence that these three existing parser
paths still receive data in this installed 5.0 log. A broader substring search
for `Contract Accepted:` returned more lines, but those are not all acceptance
notifications and were not counted as such. The scan did not print mission
names or IDs.

### Saved profile capture check

I inspected counts and timestamps in the local mission database without reading
or printing mission names, character identifiers or balances. The database has
1,145 mission rows and 16,140 lifecycle events overall. Since 2026-12-18 UTC,
it has 67 mission rows (48 complete, 11 abandoned, 3 accepted, 3 shared offers,
2 unknown) and 607 event rows. This means the installed profile has recorded
usable mission history during the 5.0 period, not just a wallet balance.

After 2026-12-18 UTC, the database has 782 wallet observations, all tagged
`sc_telemetry`; the newest is 2026-12-22 10:20 UTC. It has **zero** reputation
observations after 5.0 launch. Its last saved reputation read is 2026-11-27
22:51 UTC. The current authenticated service snapshot reports mission and
wallet calls failing with `_InactiveRpcError`. The current mission logger also
reports `Account read unavailable (ImportError)`. The currently published
telemetry status is `unavailable`, with the exact error `cannot import name
'cygrpc' from 'grpc._cython'` resolving inside
`third_party/python_services/grpc`.

This establishes the present operational split: mission events and earlier
local balance samples did persist; current telemetry is down due to a local
Python import collision; and reputation plus authenticated service reads are
stale or failing in this profile. It would be inaccurate to call the feature
fully healthy based on the event markers alone.

## Source coverage and limits

| Evidence | What it can support | What is not established by it |
| --- | --- | --- |
| 5.0 local telemetry balance | Repeated own-client UEC balance observations while telemetry is enabled; short-window net changes | Transaction identity, payer/payee, category, exact reward, past balance before collection began |
| 5.0 tracked contract | Better live title, giver, objective and progress for the currently tracked definition | Acceptance time, a unique mission instance, completion/failure, reward paid, all untracked active missions |
| `Game.log` parser | Lifecycle and timing when the recognized lines are present | Current 5.0 emission/format until sampled from a 5.0 log; events before SynthScan capture or in rotated/deleted logs |
| Authenticated mission service | Active owned mission IDs and participant data when the service call succeeds | Completion history if absent from the returned active set; continued 5.0 service availability is not validated here |
| Authenticated reputation service | Own-character reputation records and observed changes when reads succeed | Event-level attribution to a mission unless timing and evidence support only a correlation |
| Authenticated `GetFunds` | Currency balances at successful reads | Individual ledger transactions; continued 5.0 service availability is not validated here |
| Local extracted mission definitions | Configured reward values for definitions present in matching game-build references | Amount actually paid, payout adjustments, who paid or whether a reward was received |

## Recovery direction

Keep the mission timeline and independently sourced local balance history.
Current reputation is unavailable in the audited profile: there are no
post-patch reputation observations, the authenticated service calls fail, and
the 5.0 Game Telemetry schema has no reputation field. Retire rank-up alerts,
current rank eligibility, and point/run estimates until a fresh authenticated
sample from the current patch succeeds. Hide stale values and remove only
SynthScan-owned numeric language annotations; preserve historical snapshots,
player records, blueprint mission rewards, and unrelated game text. Do not
bridge stale data across characters, sessions or patch versions.

Mission history and local UEC balance observations remain usable with explicit
source labels. Their presence does not establish current reputation or prove
mission payout attribution.

Use 5.0 tracked-contract frames to enrich an existing mission when its
definition ID agrees with an independently captured mission ID. The frame can
improve the title/objective/giver display but must not manufacture acceptance,
completion, duration or reward evidence. Because the telemetry ID is stable
across accepts, it must not be used alone as a unique mission instance key.

If transaction attribution needs to improve, capture user-confirmed labels for
known balance windows and retain them as player classifications. Automated
classification from price matches, temporal proximity or configured rewards
must stay explicitly labeled as inference/correlation. No source examined in
the public 5.0 telemetry API offers raw wallet transactions or mission reward
receipts.

## Unverified items

This audit did not connect to the local telemetry stream or a signed-in RSI
service. It therefore does not claim that mission, reputation or wallet service
RPCs still succeed against the launched backend, nor that every legacy
`Game.log` pattern remains available in all sessions. The checked-in tests use
fixtures and generated protobufs. To resolve remaining runtime questions,
capture telemetry connection status, one tracked contract, two or more balance
samples, and success/failure class and RPC name for each existing read-only
service query. Never include credentials, passphrases or account tokens in that
capture.

StarBreaker is not exposed as an executable command in this session, so I
could not rerun it. I verified the installed LIVE build manifest and SynthScan's
StarBreaker provenance in `data/local_game_library.json`: both identify build
`d3a8a3b1-7ae2-45b7-a0e7-771fe5ae2de2`, version `5.0.205.33738`; the extraction
records `Installed Game2.dcb and Data.p4k via StarBreaker v0.3.2` with no
extraction failures. This verifies the existing local 5.0 extraction matches
the installed build, but it does not substitute for inspecting a live 5.0 log
or probing service availability.
