# HUD alert system contract

This records the integration contract for SynthScan's current alert feed and
session HUD. Keep alert production independent from HUD widgets so the same
events can be rendered by the session ribbon and desktop alert host.

## Current flow

Passive alerts are event records written to profile JSON snapshots. The session
HUD reads those snapshots, checks ownership and freshness through `NoticeGate`,
and sends accepted events to `CompanionToast`. Its notification history uses the
same records. The desktop alert host reads companion, career, and blueprint
snapshots separately. Piracy snare alerts use a separate `AlertGate` and the
session ribbon snapshot because they have different enablement and safety rules.

HUD presentation changes should preserve this flow at the data boundary.
`companion_toasts.py` owns the accepted notice kinds, category mapping, visual
style metadata, freshness gate, and toast animation.

## Existing alert inventory

| Event | Producer and source | Current meaning |
| --- | --- | --- |
| `player_join` | People service → `companion_alerts.json` | A friend, org member, or tagged player appeared on the current shard. Carries a session token. |
| `buyer_match` | UEX watcher → `companion_alerts.json` | A watched commodity buy request matched. |
| `uex_notice`, `uex_message` | UEX watcher → `companion_alerts.json` | A new UEX notification or negotiation message. |
| `combat_kill`, `combat_death`, `bomb_kill` | Combat telemetry/game-log correlation → `companion_alerts.json` | A kill, death, or explosive event. The category differentiates killer/victim/ordnance presentation. Vehicle/crew interpretation and any local cached org-roster match belong to the producer and should be shown in `detail`. A cached roster match does not establish current main-org membership. |
| `rank_up` | Mission/reputation service → `career_alerts.json` | A measured faction rank transition, with faction and previous/new rank when known. |
| `blueprint_acquired` | Native blueprint library → `blueprint_alerts.json` | Newly observed ownership transition after the initial library snapshot; includes verified recipe materials or an explicit unverified notice. |
| Piracy interdiction/snare | Interdiction service → `session_ribbon.json` | A detected snare/interdiction event, rendered through the separate piracy gate. |

CrimeStat and medical-spawn notifications are not currently emitted as HUD
events. The game telemetry adapter exposes a numeric `crime_stat` field. The
HUD can report increases by comparing fresh observations after silently
establishing an initial baseline. It must not announce the existing CrimeStat
when telemetry first connects, or treat stale/disconnected readings as a
change.

The active medical respawn location is not present in the telemetry snapshot.
`medical_imprint` in the older HUD controller is a user-entered note and does
not confirm the current in-game imprint. A medical spawn event should be
created only from an explicit successful set/transfer/reset notification in
Game.log or a future structured game signal. Do not infer it from opening a
terminal, selecting a menu option, or dying. When the game emits a confirmed
location, include that location in the alert detail. A reset should say that
the location returned to the primary residence only if the source states that
explicitly.

## Event and snapshot shape

Use the existing JSON shape for new producers:

```json
{
  "schema": 1,
  "owner_pid": 1234,
  "written_at": 1900000000.0,
  "events": [
    {
      "id": "unique-source-event-id",
      "kind": "crime_stat",
      "category": "crime_stat",
      "title": "CrimeStat increased",
      "detail": "CrimeStat 0 → 1",
      "at": 1900000000.0,
      "session_token": "optional-current-join-token"
    }
  ]
}
```

Required event fields are `id`, `kind`, `title`, `detail`, and numeric Unix
`at`. `category` selects a visual family; optional fields may carry structured
facts such as `location`, `previous_value`, or `new_value`. Keep `detail`
human-readable and useful in notification history. Event IDs must remain
stable if a producer republishes its rolling snapshot, and a bounded recent
history should be retained so the HUD can recover after a brief restart.

Each snapshot must include the active app `owner_pid`; readers reject a
snapshot from another app process. Readers should reject stale snapshots,
events older than 60 seconds, duplicate IDs, and events produced before the
HUD process started. Session-scoped events should carry `session_token`; the
reader should reject them after a shard change. System alerts such as
CrimeStat may occur outside an identified shard, so session token is optional
for those events.

## New event definitions

| Kind | Trigger | Suggested copy | Reliability rule |
| --- | --- | --- | --- |
| `crime_stat` | Fresh telemetry reports a higher CrimeStat than the previous fresh value in this run. | `CrimeStat increased` / `CrimeStat 1 → 2` | Seed silently on first fresh sample; ignore stale samples; reset comparison on game-process restart. Lower values do not produce an “accrued” alert. |
| `medical_spawn` | A confirmed in-game notification explicitly reports a set, transfer, or reset and identifies the resulting location. | `Medical spawn set` / `Regeneration location: Everus Harbor` | Never use the manually entered note as proof. If the source confirms a change but gives no location, say location unavailable rather than guess. |

Use distinct categories so the new HUD can style these without parsing title
text: `crime_stat` (amber) and `medical_spawn` (cyan). Keep `kind` values in
the common notice allowlist. The event payload stays independent of layout,
animation, sound, and screen position.

## HUD redesign integration checklist

1. Read all configured alert snapshots through one adapter, including
   `companion_alerts.json`, `career_alerts.json`, `blueprint_alerts.json`, and
   the new system-alert snapshot when its producer is added.
2. Pass every event through the same owner, timestamp, duplicate, and session
   checks. Preserve the current `hide_hud_alerts` preference.
3. Render `title` and `detail` from the event. Use `category`/`kind` for style;
   never infer weapon, vehicle, location, or crime meaning from color or title
   wording.
4. Keep a recent notification history backed by these event records, not just
   the currently visible toast. Coalesce bursts only in presentation; do not
   discard underlying event details.
5. Keep piracy/snare gating separate unless the redesigned HUD intentionally
   adopts its distinct feature and visibility rules.
6. Add producer and consumer tests for each event, including baseline
   suppression, stale telemetry, duplicate snapshots, session changes, and
   unsupported medical-spawn signals.

## Current implementation boundary

Rank and blueprint acquisition events are implemented and consumed by the
session HUD. CrimeStat is available as a telemetry value, but no change-alert
producer is wired yet. Medical-spawn alerts remain blocked on a confirmed
Game.log signal or structured telemetry field; the current data does not expose
a reliable successful set/reset event.
