export const ACTION_LIMIT = 50;

export interface RequestReceipt {
  outcome: string;
  detail?: string;
  at?: number;
}

export interface Player {
  id: string;
  handle: string;
  tags: string[];
  tag?: string;
  manual_tag?: string;
  alert?: boolean;
  is_self?: boolean;
  is_leader?: boolean;
  in_party?: boolean;
  is_friend?: boolean;
  is_org?: boolean;
  on_shard?: boolean;
  relationship?: string;
  source?: string;
  invited_before?: boolean;
  friend_requested_before?: boolean;
  requests?: {
    friend?: RequestReceipt;
    party?: RequestReceipt;
  };
}

export interface ChatChannel {
  id: string;
  kind: 'global' | 'party' | 'ship' | 'dm' | 'group' | string;
  group_type?: number;
  name: string;
  label: string;
  member_count?: number;
  leader_urn?: string;
  updated_at?: number;
}

export interface ChatMessage {
  id: string;
  group_id: string;
  channel_kind: 'global' | 'party' | 'ship' | 'dm' | 'group' | string;
  channel_label: string;
  sender_id: string;
  sender_handle: string;
  sender_display_name?: string;
  sender_tags?: string[];
  sender_tag?: string;
  is_self?: boolean;
  is_friend?: boolean;
  in_party?: boolean;
  is_org?: boolean;
  raw_content: string;
  content: string;
  translated_content?: string;
  was_zh_encoded?: boolean;
  source_lang?: string;
  at: number;
}

export interface QueueRecipientResult {
  id: string;
  handle: string;
  outcome: string;
  detail?: string;
}

export interface InviteQueueState {
  id: string;
  operation?: 'party' | 'friend' | string;
  active: boolean;
  paused: boolean;
  cancelling?: boolean;
  state: string;
  sent: number;
  skipped: number;
  remaining: number;
  total: number;
  next_in_seconds?: number;
  current_handle?: string;
  results?: QueueRecipientResult[];
}

export interface BuyerMatchOffer {
  id?: string;
  price: number;
  unit: string;
  location: string;
  renewed?: number;
  url?: string;
}

export interface BuyerWatch {
  id: string;
  item_id?: number;
  name: string;
  quality: number;
  minimum_price: number;
  unit?: string;
  enabled: boolean;
  checked_at?: number;
  error?: string;
  matches?: BuyerMatchOffer[];
}

export interface MarketCatalogItem {
  id: number;
  name: string;
}

export interface CompanionNotice {
  id?: string;
  kind?: string;
  category?: string;
  title: string;
  detail: string;
  at: number;
  url?: string;
}

export interface HomeRecapBlueprint {
  name: string;
}

export interface HomeRecapReputation {
  rep_key?: string;
  faction: string;
  delta: number;
  scope?: string;
  before?: number;
  after?: number;
  standing_changed?: boolean;
}

export interface HomeSessionRecap {
  contracts_completed?: number;
  rep_baseline_at?: number;
  rep_checked_at?: number;
  hidden_rep_count?: number;
  blueprints?: HomeRecapBlueprint[];
  reputation?: HomeRecapReputation[];
}

export interface HomeRefineryEntry {
  station: string;
  count?: number;
  at?: number;
  dismissed?: boolean;
}

export interface HomeSpawnState {
  verified?: boolean;
  home_label?: string;
  spawn_label?: string;
  zone_kind?: string;
  zone_badge?: string;
  safety_summary?: string;
}

export interface HomeWelcomeState {
  active?: boolean;
  message?: string;
  previous_patch?: string;
  current_patch?: string;
  days_away?: number;
}

export interface HomeOverviewState {
  identity?: string;
  connected?: boolean;
  current?: HomeSessionRecap;
  previous?: HomeSessionRecap;
  refinery?: HomeRefineryEntry[];
  refinery_notice?: string;
  spawn?: HomeSpawnState;
  player_welcome?: HomeWelcomeState;
  rep_prefs?: { hide_negative?: boolean; muted?: string[] };
  synthstrings?: {
    state?: string;
    title?: string;
    patch_label?: string;
    status_label?: string;
    status_kind?: string;
    summary?: string;
    at?: number;
    restart_required?: boolean;
  };
}

export interface DaylightSyncState {
  state: 'idle' | 'checking' | 'ok' | 'offline';
  at?: number;
  message?: string;
}

export interface DaylightCalibrationEntry {
  phase_offset: number;
  quality: string;
  calibrated: boolean;
}

export interface DaylightNotice {
  id?: string;
  ok: boolean;
  message: string;
}

export interface DaylightState {
  kind?: string;
  schema?: number;
  revision?: number;
  written_at?: number;
  owner_pid?: number;
  catalogue?: {
    schema?: number;
    source?: string;
    signature?: string;
    checked_at?: number;
    bodies?: import('./daylight_math').BodyRecord[];
    sites?: import('./daylight_math').SiteRecord[];
  };
  calibration?: Record<string, DaylightCalibrationEntry>;
  preferences?: {
    system?: string;
    body?: string;
    site?: string;
  };
  build?: {
    available?: boolean;
    patch?: string;
  };
  sync?: DaylightSyncState;
  notice?: DaylightNotice;
}

export interface FleetShipEntry {
  name: string;
  mfg: string;
  color?: string;
  sorties: number;
  seconds: number;
  jumps: number;
  contracts: number;
  losses: number;
  kills?: number;
  pct: number;
}

export interface FlightSortieEntry {
  ship: string;
  mfg: string;
  color?: string;
  duration_s: number;
  jumps: number;
  contracts: number;
  kills?: number;
  kill_targets?: Array<{ ship: string; target_kind?: string; cause_label?: string }>;
  destination?: string;
  incident?: string;
  reason?: string;
  time: string;
}

export interface ShipCombatEntry {
  id: string;
  at: number;
  time: string;
  kind: 'kill' | 'loss' | string;
  target_kind?: 'ai' | 'player' | 'self' | string;
  ship: string;
  mfg?: string;
  color?: string;
  raw_class?: string;
  reason?: string;
  killer?: string;
  killer_is_npc?: boolean;
  pilot_kia?: boolean;
  is_ordnance_blast?: boolean;
  cause_label?: string;
  player_ship?: string;
}

export interface FlightState {
  state?: 'ON_FOOT' | 'BOARDED' | 'IN_FLIGHT' | string;
  active_ship?: string;
  active_mfg?: string;
  active_color?: string;
  active_helm_s?: number;
  active_boarded_s?: number;
  active_jumps?: number;
  active_contracts?: number;
  active_kills?: number;
  active_route?: string;
  jurisdiction?: string;
  monitored?: boolean | null;
  entitlements?: number;
  total_sorties?: number;
  total_helm_s?: number;
  total_jumps?: number;
  total_contracts?: number;
  total_losses?: number;
  total_incident_sorties?: number;
  total_ship_kills?: number;
  ai_ship_kills?: number;
  player_ship_kills?: number;
  total_ship_losses?: number;
  pilot_kia_count?: number;
  fleet?: FleetShipEntry[];
  recent?: FlightSortieEntry[];
  combat_log?: ShipCombatEntry[];
}

export interface PiracyPullEntry {
  id: string;
  at: number;
  target: string;
  lane: string;
  outcome: 'catch' | 'escaped' | 'dry' | 'combat' | string;
  value_uec: number;
  notes?: string;
}

export interface PiracyWatchState {
  waiting_s?: number;
  waiting_active?: boolean;
  source?: string;
  status?: string;
  timer_note?: string;
  pulls?: PiracyPullEntry[];
  pull_stats?: {
    total: number;
    catches: number;
    hit_rate: number;
    total_loot_uec: number;
  };
  flight?: FlightState;
}

export interface PiracySnapshotPayload {
  flight?: FlightState;
  piracy_watch?: PiracyWatchState;
  session_token?: string;
  server_joined?: boolean;
  account_handle?: string;
  game_running?: boolean;
}

export interface MissionAnalyticsRepTrack {
  scope: string;
  scope_display: string;
  current_rank: string;
  next_rank: string | null;
  score: number;
  next_min: number | null;
  points_needed: number;
  progress_pct: number;
  is_max: boolean;
}

export interface MissionAnalyticsFaction {
  name: string;
  auec: number;
  missions: number;
  rep_net: number;
  avg_per_mission: number | null;
  standing?: string;
  next_standing?: string | null;
  points_to_next?: number;
  rep_progress_pct?: number;
  rep_score?: number;
  scope?: string;
  is_max_rank?: boolean;
  rep_tracks?: MissionAnalyticsRepTrack[];
}

export interface MissionAnalyticsPromotion {
  faction: string;
  rank: string;
  threshold?: number;
  previous_rank?: string | null;
  scope: string;
  scope_display?: string;
  delta?: number;
  at: number;
}

export interface MissionAnalyticsState {
  totals?: {
    gains: number;
    losses: number;
    net: number;
    attributed: number;
    unattributed_gain: number;
    missions_completed: number;
  };
  factions?: MissionAnalyticsFaction[];
  categories?: { key: string; label: string; gain: number; loss: number }[];
  daily?: { day: string; gain: number; loss: number; net: number }[];
  sessions?: { id: string; started_at?: number; ended_at?: number | null; net: number | null; completed: number }[];
  top_missions?: { title: string; faction: string; auec: number; at: number }[];
  balance_history?: { at: number; auec: number }[];
  telemetry_balance?: { at: number; auec: number };
  promotions?: MissionAnalyticsPromotion[];
  note?: string;
}

export interface MissionLogEntry {
  id: string;
  at: number;
  session?: string;
  cells: string[];
  detail: string;
  change_id?: string;
  is_wallet?: boolean;
  category?: string;
  is_promotion?: boolean;
  promotion?: { rank: string; threshold?: number; scope: string };
}

export interface MissionLogSession {
  id: string;
  started_at?: number;
  ended_at?: number | null;
  completed?: number;
  failed?: number;
  abandoned?: number;
  active?: number;
  wallet?: {
    currency: string;
    before?: number;
    after?: number;
    delta: number | null;
    baseline_at?: number;
    last_read_at?: number;
  }[];
}

export interface MissionLogState {
  columns?: [string, number][];
  entries?: MissionLogEntry[];
  display_count?: number;
  display_offset?: number;
  display_limit?: number;
  mode?: string;
  direction?: string;
  sessions?: MissionLogSession[];
  current_session?: string;
  recording?: boolean;
  error?: string;
  wallet_error?: string;
  latest_rep_at?: number | null;
  note?: string;
  note_until?: number;
  analytics?: MissionAnalyticsState;
  written_at?: number;
  count?: number;
}

export interface KnickKnackLocationSummary {
  id: string;
  name: string;
  system: string;
  unique: number;
  quantity: number;
}

export interface KnickQualityTier {
  quality: number;
  units: number;
  uscu: number;
  scu: number;
}

export interface KnickCraftIngredient {
  name: string;
  quality: number;
  amount: number;
}

export interface KnickKnackItem {
  crc: number;
  name: string;
  category:
    | 'ship_components'
    | 'mining_crafting'
    | 'wikelo'
    | 'comp_boards'
    | 'gear_weapons'
    | 'other'
    | string;
  category_label: string;
  sub_type: string;
  manufacturer: string;
  size: number | null;
  grade: number | null;
  is_wikelo: boolean;
  is_crafting: boolean;
  is_comp_board: boolean;
  is_ship_component: boolean;
  is_crafted?: boolean;
  crafted_quality?: number | null;
  crafted_ingredients?: KnickCraftIngredient[];
  is_cargo_scu?: boolean;
  quality_tiers?: KnickQualityTier[];
  total_uscu?: number;
  total_scu?: number;
  max_quality?: number | null;
  min_quality?: number | null;
  location_id: string;
  location_name: string;
  system: string;
  storage_kind: string;
  container: string;
  quantity: number;
}

export interface KnickAccountItem {
  crc: number;
  name: string;
  category: 'ships' | 'paints' | 'ship_components' | 'gear_weapons' | 'flair' | string;
  category_label: string;
  sub_type: string;
  manufacturer: string;
  size: number | null;
  grade: number | null;
  source_kind: 'rsi_hangar' | 'ingame_ltp' | string;
  source_label: string;
  status_label: string;
  real_money?: boolean;
  created_at?: string;
  quantity: number;
}

export interface KnickShipEntry {
  crc: number;
  name: string;
  company: string;
  role: string;
  owned: boolean;
  ownership: 'ingame_earned' | 'pledged' | 'unowned' | string;
  ownership_label: string;
  channel: 'dealership' | 'wikelo' | 'exec_hangar' | 'rsi_hangar' | 'ingame' | string;
  channel_label: string;
  also_wikelo?: boolean;
  price_auec: number;
  dealer_label: string;
  recipe: string;
  scu: number;
  quantity: number;
}

export interface TelemetryLiveMetrics {
  observed_at?: number;
  cpu_name?: string;
  cpu_cores?: number;
  sc_pid?: number | null;
  cpu_pct?: number | null;
  sc_cpu_pct?: number | null;
  ram_total_mb?: number;
  ram_used_mb?: number;
  ram_pct?: number;
  commit_total_mb?: number;
  commit_used_mb?: number;
  sc_ram_mb?: number;
  sc_commit_mb?: number;
  sc_io_read_mb_s?: number;
  sc_io_write_mb_s?: number;
  gpu_name?: string;
  gpu_pct?: number | null;
  sc_gpu_pct?: number | null;
  gpu_temp_c?: number | null;
  gpu_power_w?: number | null;
  gpu_power_limit_w?: number | null;
  gpu_clock_mhz?: number | null;
  gpu_mem_clock_mhz?: number | null;
  gpu_fan_pct?: number | null;
  vram_total_mb?: number | null;
  vram_used_mb?: number | null;
  vram_pct?: number | null;
  sc_vram_mb?: number | null;
  vram_shared_mb?: number | null;
  gpu_thermal_throttle?: boolean;
  gpu_power_throttle?: boolean;
  fps?: number | null;
  fps_1pct?: number | null;
  frametime_avg_ms?: number | null;
  gpu_busy_ms?: number | null;
  rtt_ms?: number | null;
  bottleneck?: string;
}

export interface TelemetryPoint {
  t: number;
  fps?: number | null;
  fps_1pct?: number | null;
  ft_ms?: number | null;
  gpu_busy_ms?: number | null;
  cpu?: number | null;
  sc_cpu?: number | null;
  gpu?: number | null;
  gpu_temp?: number | null;
  vram_mb?: number | null;
  vram_pct?: number | null;
  sc_vram_mb?: number | null;
  ram_mb?: number | null;
  ram_pct?: number | null;
  sc_ram_mb?: number | null;
  sc_commit_mb?: number | null;
  io_mb_s?: number | null;
  rtt?: number | null;
  loc?: string;
  act?: string;
  ship?: string;
  bottleneck?: string;
}

export interface TelemetryBucketRow {
  name: string;
  kind: 'location' | 'activity' | 'ship' | string;
  samples: number;
  duration_s: number;
  avg_fps?: number | null;
  min_fps?: number | null;
  max_fps?: number | null;
  avg_1pct_fps?: number | null;
  patch?: string;
  avg_frametime_ms?: number | null;
  id?: string;
  label?: string;
  started_at?: number;
  ended_at?: number;
  active?: boolean;
  crashes?: number;
  crashes_per_hour?: number | null;
  exposure_hours?: number;
  avg_cpu_pct?: number | null;
  avg_sc_cpu_pct?: number | null;
  avg_gpu_pct?: number | null;
  avg_gpu_temp_c?: number | null;
  avg_vram_mb?: number | null;
  peak_vram_mb?: number | null;
  avg_ram_mb?: number | null;
  peak_ram_mb?: number | null;
  avg_sc_ram_mb?: number | null;
  peak_sc_ram_mb?: number | null;
  avg_rtt_ms?: number | null;
  avg_io_mb_s?: number | null;
  bottleneck?: string;
  last_seen?: number;
  last_patch?: string;
}

export interface TelemetrySnapshotEntry {
  id: string;
  at: number;
  label: string;
  loc: string;
  act: string;
  ship: string;
  patch?: string;
  fps?: number | null;
  fps_1pct?: number | null;
  ft_ms?: number | null;
  gpu_busy_ms?: number | null;
  cpu?: number | null;
  sc_cpu?: number | null;
  gpu?: number | null;
  gpu_temp?: number | null;
  vram_mb?: number | null;
  ram_mb?: number | null;
  sc_ram_mb?: number | null;
  rtt?: number | null;
  bottleneck?: string;
}

export interface TelemetryPreferences {
  show_hud_fps?: boolean;
  show_hud_net_rtt?: boolean;
  visible_cards?: {
    fps?: boolean;
    gpu?: boolean;
    vram?: boolean;
    cpu?: boolean;
    ram?: boolean;
    net_io?: boolean;
  };
}

export interface TelemetryCrashEntry {
  id: string;
  at: number;
  source?: string;
  source_file?: string;
  category: string;
  title: string;
  reason: string;
  suggestions?: string[];
  exception_name?: string;
  exception_code?: string;
  exception_addr?: string;
  digest?: string;
  crash_owner?: string;
  version?: string;
  changelist?: string;
  renderer?: string;
  driver_version?: string;
  gpu_name?: string;
  uptime?: string;
  fatal_message?: string;
  is_gpu_crash?: boolean;
  is_timeout?: boolean;
  is_oom_system?: boolean;
  is_oom_vram?: boolean;
  process_ram_mb?: number | null;
  process_commit_mb?: number | null;
  peak_commit_mb?: number | null;
  commit_left_mb?: number | null;
  free_ram_mb?: number | null;
  fault_module?: string;
  context?: {
    location?: string;
    activity?: string;
    ship?: string;
    fps?: number | null;
    cpu_pct?: number | null;
    gpu_pct?: number | null;
    gpu_temp_c?: number | null;
    vram_used_mb?: number | null;
    vram_pct?: number | null;
    sc_ram_mb?: number | null;
    sc_commit_mb?: number | null;
    rtt_ms?: number | null;
  };
}

export interface TelemetryState {
  schema?: number;
  written_at?: number;
  game_running?: boolean;
  sc_pid?: number | null;
  session_token?: string;
  patch?: string;
  preferences?: TelemetryPreferences;
  context?: {
    location?: string;
    activity?: string;
    ship?: string;
    jurisdiction?: string;
    shard_name?: string;
    region?: string;
    shard_group_members?: number | null;
    is_loading?: boolean;
  };
  live?: TelemetryLiveMetrics;
  sources?: {
    hardware?: string;
    presentmon?: string;
    network_rtt?: string;
    auto_task_installed?: boolean;
    in_perf_log_users?: boolean;
    action_note?: string;
    last_export?: string;
  };
  timeline?: TelemetryPoint[];
  events?: Array<{ t: number; kind: string; label: string }>;
  crashes?: TelemetryCrashEntry[];
  session_comparison?: {
    locations?: TelemetryBucketRow[];
    activities?: TelemetryBucketRow[];
    ships?: TelemetryBucketRow[];
  };
  comparison?: {
    locations?: TelemetryBucketRow[];
    activities?: TelemetryBucketRow[];
    ships?: TelemetryBucketRow[];
    snapshots?: TelemetrySnapshotEntry[];
    changes?: Array<{
      id: string; at: number; setting: string; before: string; after: string;
      note?: string; patch?: string; configuration_id: string;
    }>;
    configurations?: TelemetryBucketRow[];
  };
}

export interface KnickKnacksState {
  sync_message?: string;
  sync_status?: string;
  inventory_owner?: string;
  recovery_waiting?: boolean;
  first_recovery?: KnickKnacksState['recovery'];
  recovery?: {
    before: number; after: number; fromPatch: string; toPatch: string;
    legacy: boolean; unchecked: string[];
    rows: Array<{ id: string; name: string; before: number; after: number; flags: string[]; was: string; now: string }>;
  };
  schema?: number;
  status: string;
  message?: string;
  syncing?: boolean;
  updated_at?: number;
  mounted_excluded_count?: number;
  total_quantity?: number;
  unique_items?: number;
  locations: KnickKnackLocationSummary[];
  category_counts: Record<string, number>;
  items: KnickKnackItem[];
  account_counts?: Record<string, number>;
  account_items?: KnickAccountItem[];
  account_sync_status?: 'ok' | 'unavailable' | string;
  ship_counts?: Record<string, number>;
  ships?: KnickShipEntry[];
  synth_targets?: { cyan: string[]; red: string[] };
}

export interface ServerHistoryLocation {
  name: string;
  observed_at?: string;
  observed_local?: string;
}

export interface ServerHistoryEncounter {
  target: string;
  observed_utc?: string;
  observed_local?: string;
}

export interface ServerHistoryRow {
  id: string;
  name: string;
  kind?: string;
  category?: string;
  detail?: string;
  notes?: string;
  joined_local: string;
  left_local: string;
  full_shard_id: string;
  shard_id: string;
  shard_short?: string;
  duration: string;
  duration_sec?: number;
  is_active?: boolean;
  status: string;
  visit: string;
  region: string;
  region_display?: string;
  joined_utc?: string | null;
  left_utc?: string | null;
  join_source?: string;
  leave_source?: string;
  last_confirmed_utc?: string | null;
  last_confirmed_local?: string | null;
  exit_upper_bound_local?: string | null;
  end_reason?: string;
  locations?: ServerHistoryLocation[];
  encounters?: ServerHistoryEncounter[];
  reminders?: { label: string }[];
  observation?: {
    first_recorded_local: string;
    visits: number;
    explanation: string;
  } | null;
  prior_visit?: {
    joined_local: string;
    left_local: string;
  } | null;
  interdiction_reports?: number;
  interdicted_handles?: string;
  shard_recorded_visits?: number;
  telemetry?: { avg_sfps?: number | null; sfps_samples?: number; avg_ping?: number | null; ping_samples?: number };
}

export interface ServersWorkspaceState {
  session_token?: string;
  full_shard_id?: string;
  shard_name?: string;
  game_shard_name?: string;
  region?: string;
  location?: string;
  joined_at?: number | null;
  server_fps?: number | null;
  server_fps_avg?: number | null;
  server_fps_samples?: number;
  hop?: string;
  cooldowns?: { label?: string; remaining?: string }[];
  shard_observation?: { visits?: number; first_recorded_local?: string; explanation?: string };
  storage_warning?: boolean;
  note?: string;
  session_log?: {
    count: number;
    total: number;
    offset: number;
    limit?: number;
    regions: string[];
    timezone?: string;
    filters?: { query?: string; region?: string; date_from?: string; date_to?: string };
  };
  session_rows?: ServerHistoryRow[];
}

export interface GameTelemetrySnapshot {
  connected?: boolean;
  status?: string;
  observed_at?: number;
  player_name?: string;
  location?: string;
  location_path?: string[];
  role?: string;
  credit_balance?: number;
  crime_stat?: number;
  jurisdiction?: string;
  armistice_zone?: boolean;
  environment?: {
    external_temperature_c?: number;
    ambient_radiation_rate?: number;
    breathable_atmosphere?: boolean;
  };
  vitals?: Record<string, { current?: number; maximum?: number }>;
  heart_rate?: number;
  contract?: {
    title?: string;
    giver?: string;
    objective?: string;
    completed?: number;
    total?: number;
  };
  vehicle?: {
    name?: string;
    health?: number;
    shields?: { level?: number; faces?: number[] };
    mode?: string;
    quantum?: string;
    destination?: string;
    spool?: number;
    calibration?: number;
    speed?: number;
    hydrogen?: number;
    heading?: number;
    vertical_speed?: number;
    altitude?: number;
    quantum_fuel?: number;
    landed?: boolean;
    gear?: string;
    vtol?: string;
    alerts?: string[];
  };
}

export type DiaryEntryKind = 'scanned' | 'mined' | 'haul' | 'refined' | 'sale' | 'trip';

export interface DiaryCompositionPart {
  material: string;
  percent: number;
  quality?: number | null;
  inert?: boolean;
}

export interface DiaryEntry {
  id?: string;
  kind: DiaryEntryKind;
  title?: string;
  occurred_at?: string;
  material?: string;
  mass_kg?: number | string | null;
  quality?: number | string | null;
  system?: string;
  location?: string;
  ship?: string;
  patch?: string;
  scu?: number | string | null;
  proceeds?: number | string | null;
  crew?: string;
  notes?: string;
  screenshot?: string;
  source?: string;
  confirmation?: string;
  location_source?: string;
  identity?: string;
  parts?: DiaryCompositionPart[];
  updated_at?: number;
}

export interface DiaryRecordSummary {
  label: string;
  value: string;
  id: string;
  entry?: DiaryEntry | null;
}

export interface DiaryRowSummary {
  id: string;
  name: string;
  kind: string;
  category: string;
  detail: string;
  entry: DiaryEntry;
}

export interface DiaryWorkspaceState {
  diary?: {
    rows: DiaryRowSummary[];
    records: DiaryRecordSummary[];
    systems: string[];
    patches: string[];
    count: number;
    revision: number;
    offset: number;
  };
  diary_result?: {
    command_id?: string;
    note?: string;
    error?: boolean;
    entry?: DiaryEntry;
    preview?: string;
  };
  auto_log?: boolean;
  picked_screenshot?: string;
  picked_screenshot_seq?: number;
  preview_data_url?: string;
  note?: string;
}

export interface HotkeyBinding {
  key: number;
  modifiers: number;
  label?: string;
}

export interface SettingsWorkspaceState {
  general?: {
    auto_start?: boolean;
    scan_on_launch?: boolean;
    show_hud?: boolean;
    session_strip?: boolean;
    snare_alerts?: boolean;
    screen_reading?: boolean;
    activity_available?: boolean;
    server_hud_available?: boolean;
    piracy_available?: boolean;
    strings_available?: boolean;
    watcher_error?: string;
  };
  hotkeys?: {
    enabled?: boolean;
    game_only?: boolean;
    toggle?: HotkeyBinding;
    cycle?: HotkeyBinding;
    status_text?: string;
    hotkey_ok?: boolean;
    key_error?: string;
  };
  privacy?: {
    paused?: boolean;
    pause_unfocused?: boolean;
    account_access?: boolean;
    game_running?: boolean;
  };
  uex?: {
    connected?: boolean;
    suffix?: string;
  };
  status_message?: string;
  synthstrings?: {
    title?: string;
    patch_label?: string;
    status_label?: string;
    status_kind?: string;
    summary?: string;
    state?: string;
    at?: number;
    restart_required?: boolean;
  };
}

export interface AcceptanceWorkspaceState {
  auto_launch_mode?: 'launcher' | 'game' | 'off' | string;
  prefs?: {
    enabled?: boolean;
    party_enabled?: boolean;
    friend_enabled?: boolean;
    hide_global_chat?: boolean;
    hide_hud_alerts?: boolean;
  };
  status?: {
    fresh?: boolean;
    armed?: boolean;
    queued?: number;
    attempts?: number;
    confirmed?: number;
    global_chat_status?: string;
    paused_reason?: string;
    error?: string;
    decision?: string;
  };
  auto_share?: {
    fresh?: boolean;
    enabled?: boolean;
    due_at?: number;
    last_at?: number;
    status?: string;
  };
  status_message?: string;
}

export interface BookmarkBodyOption {
  id: string;
  name: string;
  system: string;
}

export interface BookmarkEntry {
  id: string;
  name: string;
  body_id: string;
  stand_off_m?: number;
  imported?: boolean;
  fix?: {
    xyz_m?: number[];
    received_at?: number;
    full_shard_id?: string;
  };
  rotation_check?: {
    at?: number;
    elapsed_s?: number;
    error_m: number;
    passed: boolean;
  };
}

export interface BookmarksWorkspaceState {
  bodies?: BookmarkBodyOption[];
  marks?: BookmarkEntry[];
  selected?: string;
  message?: string;
  armed?: boolean;
  capture_until?: number | null;
  revision?: number;
  guidance?: {
    unavailable?: string;
    distance_m?: number;
    surface_m?: number;
    bearing_deg?: number | null;
    target_height_delta_m?: number;
    fix_age_s?: number;
    status?: string;
  } | null;
}

export interface DirectoryRowSummary {
  id: string;
  item_id?: string;
  name: string;
  kind: string;
  category: string;
  manufacturer?: string;
  favorite?: boolean;
  manual_inventory?: boolean;
  manual_owned?: boolean;
}

export interface DirectoryShopListing {
  shop: string;
  place: string;
  price: number;
  reported_label?: string;
  patch_label?: string;
  different_patch?: boolean;
  deal?: 'lowest' | 'higher' | 'neutral';
  delta_vs_lowest?: number;
}

export interface DirectorySelectedItem {
  id: string;
  item_id?: string;
  name: string;
  kind: string;
  category: string;
  manufacturer?: string;
  detail?: string;
  favorite?: boolean;
  manual_inventory?: boolean;
  manual_owned?: boolean;
  hangar_info?: {
    hangar?: string;
    size_label?: string;
  };
  ship_overview?: {
    concept?: boolean;
    scu?: number;
    crew?: string;
    length?: number;
    width?: number;
    height?: number;
  };
  ship_stats?: {
    role?: string;
    hull_hp?: number;
    body_hp?: number;
    shield_hp?: number;
    armor_physical?: number;
    armor_energy?: number;
    armor_deflection_physical?: number;
    armor_deflection_energy?: number;
    quantum_fuel_scu?: number;
    quantum_fuel_tanks?: number;
    hardpoints?: {
      groups?: { label: string; count: number; minimum?: number; maximum?: number }[];
    };
  };
  weapon_stats?: {
    status?: string;
    modes?: {
      name?: string;
      alpha?: number;
      burst_dps?: number;
      rpm?: number;
      projectile_speed?: number;
      distortion_alpha?: number;
      distortion_dps?: number;
    }[];
  };
  wikelo_turnin?: {
    task?: string;
    favors?: number;
    favors_label?: string;
    locations?: string;
    prerequisite?: string;
    items?: { label?: string; name?: string; detail?: string }[];
  };
}

export interface DirectoryWorkspaceState {
  tab?: 'items' | 'vehicles';
  query?: string;
  kind?: string;
  category?: string;
  categories?: string[];
  manufacturer?: string;
  manufacturers?: string[];
  sort_col?: number;
  sort_desc?: boolean;
  matched?: number;
  favorites_only_default?: boolean;
  player_location?: string;
  external_sync?: boolean;
  selected_id?: string;
  rows?: DirectoryRowSummary[];
  selected_item?: DirectorySelectedItem | null;
  shops?: {
    loading?: boolean;
    error?: boolean;
    stale?: boolean;
    checked_label?: string;
    rows?: DirectoryShopListing[];
  };
}

export interface ExecutiveHangarWorkspaceState {
  timing?: {
    known?: boolean;
    phase?: 'open' | 'charging' | 'reset' | 'waiting';
    lights?: ('green' | 'red' | 'empty')[];
    remaining_ms?: number;
    light_remaining_ms?: number;
    event_ms?: number;
    next_open_ms?: number;
    closes_ms?: number;
    green_ends_ms?: number;
    source_modified?: string;
    patch?: string;
    fetching?: boolean;
    community_synced?: boolean;
    reason?: string;
  };
  boards?: {
    ready?: boolean;
    unavailable?: boolean;
    auto_synced?: boolean;
    counts?: number[];
    complete_sets?: number;
    can_undo?: boolean;
    pending?: boolean;
    note?: string;
  };
  exec_ships?: {
    crc?: number;
    name: string;
    role: string;
    owned?: boolean;
    quantity?: number;
  }[];
}

export interface RouletteWorkspaceState {
  category_prefs?: Record<string, boolean>;
  unowned_bp_count?: number;
  unowned_ship_count?: number;
  dynamic_blueprints?: {
    label: string;
    wheel_label: string;
    description: string;
    is_wanted?: boolean;
    blueprint_index?: number;
  }[];
  dynamic_collections?: {
    label: string;
    wheel_label: string;
    description: string;
    target_material?: string;
  }[];
  dynamic_ships?: {
    label: string;
    wheel_label: string;
    description: string;
    ship_crc?: number;
    ship_name?: string;
  }[];
}

export interface WorkspacePayload {
  servers?: ServersWorkspaceState;
  diary?: DiaryWorkspaceState;
  settings?: SettingsWorkspaceState;
  acceptance?: AcceptanceWorkspaceState;
  bookmarks?: BookmarksWorkspaceState;
  directory?: DirectoryWorkspaceState;
  executive_hangar?: ExecutiveHangarWorkspaceState;
  roulette?: RouletteWorkspaceState;
}

export interface PeopleSnapshot {
  revision: number;
  owner_pid?: number;
  written_at?: number;
  session: string;
  session_token?: string;
  mode?:
    | 'people'
    | 'buyer_alerts'
    | 'home'
    | 'settings'
    | 'daylight'
    | 'hud_piracy'
    | 'mission_log'
    | 'knick_knacks'
    | 'telemetry'
    | 'servers'
    | 'diary'
    | 'acceptance'
    | 'bookmarks'
    | 'directory'
    | 'executive_hangar'
    | 'roulette';
  players: Player[];
  rows?: Player[];
  action_people?: Player[];
  friend_people?: Player[];
  search?: Player[];
  search_query?: string;
  search_busy?: boolean;
  tags?: Record<string, { label?: string; labels?: string[]; handle?: string; alert?: boolean; updated_at?: number; org?: string; pending_match?: boolean; is_org?: boolean; is_friend?: boolean; in_party?: boolean; on_shard?: boolean; relationship?: string }>;
  tag_options?: string[];
  action_limit?: number;
  roster_at?: number;
  roster_loading?: boolean;
  roster_error?: string;
  roster_stale?: boolean;
  friends_known?: boolean;
  friends_at?: number;
  friend_names_error?: string;
  party_known?: boolean;
  party_people?: Player[];
  party_group_id?: string;
  party_leader_id?: string;
  is_party_leader?: boolean;
  party_auto_share?: boolean;
  party_auto_share_due?: number;
  party_auto_share_last_at?: number;
  party_auto_share_status?: string;
  party_share_busy?: boolean;
  chat_active?: boolean;
  chat_auto_translate?: boolean;
  chat_channels?: ChatChannel[];
  chat_messages?: ChatMessage[];
  chat_at?: number;
  chat_loading?: boolean;
  chat_sending?: boolean;
  chat_error?: string;
  voice_dictating?: boolean;
  voice_available?: boolean;
  last_dictated_text?: string;
  social_busy?: boolean;
  status?: string;
  invite_queue?: InviteQueueState;
  batch_results?: QueueRecipientResult[];
  action_log?: ActionLogEntry[];
  watches?: BuyerWatch[];
  notifications?: CompanionNotice[];
  market_items?: MarketCatalogItem[];
  uex_connected?: boolean;
  uex_key_tail?: string;
  uex_notify_error?: string;
  home?: HomeOverviewState;
  daylight?: DaylightState;
  piracy?: PiracySnapshotPayload;
  mission?: MissionLogState;
  knick_knacks?: KnickKnacksState;
  telemetry?: TelemetryState;
  sc_telemetry?: GameTelemetrySnapshot;
  workspace?: WorkspacePayload;
}

export interface ActionLogEntry {
  id: string;
  at: number;
  kind:
    | 'tag'
    | 'friend_sent'
    | 'friend_accepted'
    | 'friend_rejected'
    | 'party_sent'
    | 'party_accepted'
    | 'party_rejected'
    | 'party_manage'
    | 'party_share';
  player_id?: string;
  handle: string;
  outcome?: string;
  detail: string;
  session_token?: string;
}

export type DesktopCommandAction =
  | 'search'
  | 'refresh_people'
  | 'refresh_market'
  | 'stage_people'
  | 'unstage_people'
  | 'clear_actions'
  | 'stage_tag'
  | 'tag'
  | 'tag_many'
  | 'save_manual_tag'
  | 'remove_manual_tag'
  | 'toggle_tag_alert'
  | 'bulk_tag_manage'
  | 'mark_org'
  | 'import_org'
  | 'friend'
  | 'friend_many'
  | 'party'
  | 'party_many'
  | 'kick_party_member'
  | 'transfer_party_leader'
  | 'leave_party'
  | 'share_party_contracts'
  | 'set_auto_share_contracts'
  | 'set_chat_active'
  | 'set_chat_translate'
  | 'refresh_chat'
  | 'send_chat_message'
  | 'start_voice_dictation'
  | 'stop_voice_dictation'
  | 'pause_invites'
  | 'resume_invites'
  | 'cancel_invites'
  | 'add_watch'
  | 'toggle_watch'
  | 'remove_watch'
  | 'set_uex_key'
  | 'test_hud_notice'
  | 'dismiss_notices'
  | 'clear_action_log'
  | 'open_uex_ad'
  | 'strings_settings'
  | 'strings_details'
  | 'strings_check'
  | 'daylight_preferences'
  | 'daylight_observe'
  | 'daylight_refresh'
  | 'daylight_copy_forecast'
  | 'piracy_toggle_wait'
  | 'piracy_reset_wait'
  | 'piracy_log_pull'
  | 'piracy_delete_pull'
  | 'mission_view'
  | 'mission_classify'
  | 'mission_export'
  | 'knick_knacks_refresh'
  | 'knick_knacks_set_target'
  | 'telemetry_setup_auto'
  | 'telemetry_start_session'
  | 'telemetry_save_passphrase'
  | 'telemetry_snapshot'
  | 'telemetry_log_change'
  | 'telemetry_reset'
  | 'telemetry_export'
  | 'telemetry_set_pref'
  | 'telemetry_clear_crashes'
  | 'telemetry_rescan_crashes'
  | 'telemetry_stop_helper'
  | 'nav_back'
  | 'nav_forward'
  | 'navigate'
  | 'open_blueprint'
  | 'open_blueprints_material'
  | 'session_view'
  | 'session_export'
  | 'session_note'
  | 'server_rename'
  | 'server_cooldown'
  | 'diary_view'
  | 'diary_save'
  | 'diary_delete'
  | 'diary_merge'
  | 'diary_share'
  | 'diary_toggle_auto_log'
  | 'diary_pick_screenshot'
  | 'settings_save_general'
  | 'settings_save_hotkeys'
  | 'settings_save_uex'
  | 'settings_save_privacy'
  | 'settings_open_privacy_preview'
  | 'settings_open_modules'
  | 'acceptance_save_prefs'
  | 'auto_launch_save'
  | 'nav_arm'
  | 'nav_select'
  | 'nav_cancel'
  | 'nav_delete'
  | 'nav_export'
  | 'nav_import'
  | 'directory_view'
  | 'directory_toggle_favorite'
  | 'directory_toggle_manual_ship'
  | 'hangar_open_hud'
  | 'hangar_refresh_timing'
  | 'hangar_board_cmd'
  | 'hangar_open_finder'
  | 'roulette_save_prefs'
  | 'roulette_shuffle'
  | 'roulette_jump';

export interface DesktopCommand {
  action: DesktopCommandAction;
  blueprint?: string;
  query?: string;
  text?: string;
  passphrase?: string;
  player_id?: string;
  player_ids?: string[];
  label?: string;
  setting?: string;
  before?: string;
  after?: string;
  note?: string;
  alert?: boolean;
  clear_tags?: boolean;
  scope?: 'shard' | 'friends';
  include_org_affiliate?: boolean;
  from_actions?: boolean;
  allow_friends?: boolean;
  confirmed?: boolean;
  resend?: boolean;
  queue_id?: string;
  item_id?: number;
  quality?: number;
  price?: number;
  unit?: string;
  watch_id?: string;
  url?: string;
  target?: string;
  page?: string;
  system?: string;
  body?: string;
  site?: string;
  kind?: 'sunrise' | 'sunset';
  observed_at?: number;
  signature?: string;
  lane?: string;
  outcome?: string;
  value_uec?: number;
  notes?: string;
  pull_id?: string;
  mode?: string;
  direction?: string;
  category?: string;
  change_id?: string;
  format?: 'csv' | 'json' | 'html';
  current_session?: boolean;
  offset?: number;
  group_id?: string;
  encode_zh?: boolean;
  send?: boolean;
  active?: boolean;
  enabled?: boolean;
  share_now?: boolean;
  handle?: string;
  material?: string;
  symbol?: string;
  tag_label?: string;
  new_label?: string;
  operation?: string;
  key?: string;
  value?: boolean;
  title?: string;
  detail?: string;
  region?: string;
  date_from?: string;
  date_to?: string;
  session_id?: string;
  name?: string;
  minutes?: number;
  patch?: string;
  entry_id?: string;
  entry_ids?: string[];
  entry?: DiaryEntry;
  options?: {
    name?: string;
    location?: boolean;
    crew?: boolean;
    notes?: boolean;
    value?: boolean;
    screenshot?: boolean;
  };
  export_kind?: 'preview' | 'png' | 'txt';
  auto_start?: boolean;
  scan_on_launch?: boolean;
  show_hud?: boolean;
  session_strip?: boolean;
  snare_alerts?: boolean;
  game_only?: boolean;
  toggle_key?: number;
  toggle_modifiers?: number;
  cycle_key?: number;
  cycle_modifiers?: number;
  paused?: boolean;
  pause_unfocused?: boolean;
  account_access?: boolean;
  party_enabled?: boolean;
  friend_enabled?: boolean;
  hide_global_chat?: boolean;
  hide_hud_alerts?: boolean;
  bookmark_id?: string;
  body_id?: string;
  role?: string;
  stand_off_m?: string;
  kind_filter?: string;
  manufacturer?: string;
  switch_tab?: boolean;
  sort_col?: number;
  sort_desc?: boolean;
  selected_id?: string;
  board_op?: 'adjust' | 'add_set' | 'use_set' | 'undo_set';
  index?: number;
  delta?: number;
  ship_name?: string;
  category_prefs?: Record<string, boolean>;
  nav_kind?: string;
  blueprint_index?: number;
}

export interface DesktopBridge {
  subscribePeople(listener: (snapshot: PeopleSnapshot) => void): () => void;
  stagePlayers(ids: string[]): Promise<void>;
  sendCommand(command: DesktopCommand): Promise<void>;
}

const SOCIAL_ACTIONS = new Set<DesktopCommandAction>([
  'friend',
  'friend_many',
  'party',
  'party_many',
  'kick_party_member',
  'transfer_party_leader',
  'leave_party',
  'share_party_contracts',
  'send_chat_message',
]);

export function validateOutgoingCommand(command: DesktopCommand): void {
  if (SOCIAL_ACTIONS.has(command.action)) {
    if (command.confirmed !== true) {
      throw new Error(`Unconfirmed outgoing social action rejected: ${command.action}`);
    }
    if (command.action === 'friend_many' || command.action === 'party_many') {
      if (!Array.isArray(command.player_ids) || command.player_ids.length === 0) {
        throw new Error('Batch social action requires at least one recipient');
      }
      if (command.player_ids.length > ACTION_LIMIT) {
        throw new Error(`Batch social action exceeds cap of ${ACTION_LIMIT}`);
      }
    }
  }
  if (command.action === 'stage_people' && Array.isArray(command.player_ids)) {
    if (command.player_ids.length > ACTION_LIMIT) {
      throw new Error(`Cannot stage more than ${ACTION_LIMIT} players at once`);
    }
  }
  if (command.action === 'open_uex_ad') {
    const url = command.url ?? '';
    if (!url.startsWith('https://uexcorp.space/marketplace/item/info/') || /[\r\n\t ]/.test(url)) {
      throw new Error('Invalid UEX advertisement URL');
    }
  }
  if (command.action === 'daylight_observe') {
    if (!command.system || !command.body || !command.site || !command.kind || typeof command.observed_at !== 'number') {
      throw new Error('Daylight observation requires system, body, site, kind and observed_at timestamp');
    }
    if (command.kind !== 'sunrise' && command.kind !== 'sunset') {
      throw new Error('Daylight observation kind must be sunrise or sunset');
    }
  }
}

export function normalizePlayer(raw: Partial<Player> & { id: string; handle?: string }): Player {
  const tagText =
    typeof raw.tag === 'string'
      ? raw.tag
      : Array.isArray(raw.tags)
        ? raw.tags.join(', ')
        : '';
  const tags = Array.isArray(raw.tags)
    ? raw.tags
    : tagText
        .split(',')
        .map((s) => s.trim())
        .filter((s) => s.length > 0);
  return {
    ...raw,
    id: String(raw.id),
    handle: String(raw.handle ?? raw.id),
    tags,
    tag: tagText,
  };
}

export function normalizeSnapshot(raw: Partial<PeopleSnapshot>): PeopleSnapshot {
  const rawPlayers = raw.players ?? raw.rows ?? [];
  const players = rawPlayers.map((p) => normalizePlayer(p));
  const actionPeople = (raw.action_people ?? []).map((p) => normalizePlayer(p));
  const friendPeople = (raw.friend_people ?? []).map((p) => normalizePlayer(p));
  const partyPeople = Array.isArray(raw.party_people)
    ? raw.party_people.map((p) => normalizePlayer(p))
    : players.filter((p) => p.in_party);
  const searchPeople = (raw.search ?? []).map((p) => normalizePlayer(p));
  const session = raw.session ?? raw.session_token ?? '';
  return {
    ...raw,
    revision: typeof raw.revision === 'number' ? raw.revision : Date.now(),
    session,
    session_token: session,
    players,
    rows: players,
    action_people: actionPeople,
    friend_people: friendPeople,
    party_people: partyPeople,
    search: searchPeople,
    chat_channels: raw.chat_channels ?? [],
    chat_messages: raw.chat_messages ?? [],
    action_log: Array.isArray(raw.action_log) ? raw.action_log : [],
    tag_options: raw.tag_options ?? ['Org', 'Friendly', 'Aggressive', 'Trader', 'Friend'],
    action_limit: typeof raw.action_limit === 'number' ? raw.action_limit : ACTION_LIMIT,
    daylight: raw.daylight,
    piracy: raw.piracy,
    mission: raw.mission,
    knick_knacks: raw.knick_knacks,
    telemetry: raw.telemetry,
    sc_telemetry: raw.sc_telemetry,
    workspace: raw.workspace,
  };
}

/**
 * Deterministic in-memory bridge for tests and offline verification.
 * Never performs network I/O or sends game input.
 */
export class InMemoryDesktopBridge implements DesktopBridge {
  private listeners = new Set<(snapshot: PeopleSnapshot) => void>();
  private snapshot: PeopleSnapshot;
  public readonly commands: DesktopCommand[] = [];

  constructor(initial?: Partial<PeopleSnapshot>) {
    this.snapshot = normalizeSnapshot(
      initial ?? {
        revision: 1,
        session: 'synthetic-session',
        players: [],
        action_people: [],
        friends_known: true,
        party_known: true,
        roster_at: Date.now() / 1000 - 5,
        status: 'Ready',
      },
    );
  }

  public getSnapshot(): PeopleSnapshot {
    return this.snapshot;
  }

  public publish(next: Partial<PeopleSnapshot>): void {
    this.snapshot = normalizeSnapshot({
      ...this.snapshot,
      ...next,
      revision: (this.snapshot.revision ?? 0) + 1,
    });
    for (const listener of this.listeners) {
      listener(this.snapshot);
    }
  }

  public subscribePeople(listener: (snapshot: PeopleSnapshot) => void): () => void {
    this.listeners.add(listener);
    listener(this.snapshot);
    return () => {
      this.listeners.delete(listener);
    };
  }

  public async stagePlayers(ids: string[]): Promise<void> {
    await this.sendCommand({
      action: 'stage_people',
      player_ids: ids.slice(0, ACTION_LIMIT),
    });
  }

  public async sendCommand(command: DesktopCommand): Promise<void> {
    validateOutgoingCommand(command);
    this.commands.push(structuredClone(command));

    const limit = Math.min(ACTION_LIMIT, this.snapshot.action_limit ?? ACTION_LIMIT);
    const allById = new Map<string, Player>();
    for (const list of [
      this.snapshot.players,
      this.snapshot.friend_people ?? [],
      this.snapshot.search ?? [],
      this.snapshot.action_people ?? [],
    ]) {
      for (const p of list) {
        allById.set(p.id, p);
      }
    }

    if (command.action === 'stage_people' && Array.isArray(command.player_ids)) {
      const current = [...(this.snapshot.action_people ?? [])];
      const existingIds = new Set(current.map((p) => p.id));
      for (const id of command.player_ids) {
        if (current.length >= limit) break;
        if (existingIds.has(id)) continue;
        const found = allById.get(id);
        if (found && !found.is_self && (found.on_shard !== false || found.is_friend)) {
          current.push(found);
          existingIds.add(id);
        }
      }
      this.publish({ action_people: current });
    } else if (command.action === 'unstage_people' && Array.isArray(command.player_ids)) {
      const removeSet = new Set(command.player_ids);
      const current = (this.snapshot.action_people ?? []).filter((p) => !removeSet.has(p.id));
      this.publish({ action_people: current });
    } else if (command.action === 'clear_actions') {
      this.publish({ action_people: [] });
    } else if (command.action === 'stage_tag' && command.label) {
      const current = [...(this.snapshot.action_people ?? [])];
      const existingIds = new Set(current.map((p) => p.id));
      const wanted = command.label.trim().toLowerCase();
      for (const p of this.snapshot.players) {
        if (current.length >= limit) break;
        if (p.is_self || existingIds.has(p.id)) continue;
        const pTags = p.tags.map((t) => t.toLowerCase());
        const matches =
          (wanted === 'org' &&
            (p.is_org ||
              pTags.includes('org') ||
              (command.include_org_affiliate && pTags.includes('org affiliate')))) ||
          (wanted === 'friend' && (p.is_friend || pTags.includes('friend'))) ||
          pTags.includes(wanted);
        if (matches) {
          current.push(p);
          existingIds.add(p.id);
        }
      }
      this.publish({ action_people: current });
    } else if (command.action === 'tag' && command.player_id) {
      this.applyTagUpdate([command.player_id], command.label ?? '', Boolean(command.clear_tags), command.alert);
    } else if (command.action === 'tag_many' && Array.isArray(command.player_ids)) {
      this.applyTagUpdate(command.player_ids, command.label ?? '', Boolean(command.clear_tags));
    } else if (command.action === 'save_manual_tag') {
      const handle = String(command.handle ?? '').trim();
      if (!handle) return;
      const tagsMap = { ...(this.snapshot.tags ?? {}) };
      const lower = handle.toLowerCase();
      let targetKey = command.player_id ?? '';
      if (!targetKey) {
        const matchedShard = this.snapshot.players.find((p) => p.handle.toLowerCase() === lower);
        if (matchedShard) targetKey = matchedShard.id;
      }
      if (!targetKey) {
        const existingEntry = Object.entries(tagsMap).find(([, v]) => (v.handle ?? '').toLowerCase() === lower);
        targetKey = existingEntry ? existingEntry[0] : `handle:${lower}`;
      }
      const nextLabels = (command.label ?? '')
        .split(',')
        .map((s) => s.trim())
        .filter((s) => s.length > 0);
      if (nextLabels.length === 0) {
        delete tagsMap[targetKey];
      } else {
        const prev = tagsMap[targetKey] ?? {};
        const merged =
          command.mode === 'merge' && prev.label
            ? Array.from(new Set([...(prev.labels ?? prev.label.split(',').map((s) => s.trim()).filter(Boolean)), ...nextLabels]))
            : Array.from(new Set(nextLabels));
        const shardRow = this.snapshot.players.find((p) => p.id === targetKey || p.handle.toLowerCase() === lower);
        tagsMap[targetKey] = {
          ...prev,
          handle: shardRow?.handle ?? handle,
          label: merged.join(', '),
          labels: merged,
          alert: typeof command.alert === 'boolean' ? command.alert : Boolean(prev.alert),
          updated_at: Date.now() / 1000,
          pending_match: targetKey.startsWith('handle:'),
          on_shard: Boolean(shardRow?.on_shard),
        };
      }
      this.publish({ tags: tagsMap });
      if (!targetKey.startsWith('handle:')) {
        this.applyTagUpdate([targetKey], tagsMap[targetKey]?.label ?? '', !tagsMap[targetKey], tagsMap[targetKey]?.alert);
      }
    } else if (command.action === 'remove_manual_tag') {
      const tagsMap = { ...(this.snapshot.tags ?? {}) };
      const ids = Array.isArray(command.player_ids)
        ? command.player_ids
        : command.player_id
          ? [command.player_id]
          : [];
      const drop = (command.tag_label ?? '').trim().toLowerCase();
      for (const id of ids) {
        const entry = tagsMap[id];
        if (!entry) continue;
        if (drop) {
          const cur = (entry.labels ?? (entry.label ?? '').split(',').map((s) => s.trim()).filter(Boolean)).filter(
            (l) => l.toLowerCase() !== drop,
          );
          if (cur.length > 0) {
            tagsMap[id] = { ...entry, label: cur.join(', '), labels: cur, updated_at: Date.now() / 1000 };
          } else {
            delete tagsMap[id];
          }
        } else {
          delete tagsMap[id];
        }
      }
      this.publish({ tags: tagsMap });
    } else if (command.action === 'toggle_tag_alert' && command.player_id) {
      const tagsMap = { ...(this.snapshot.tags ?? {}) };
      const entry = tagsMap[command.player_id];
      if (entry) {
        const nextAlert = typeof command.alert === 'boolean' ? command.alert : !Boolean(entry.alert);
        tagsMap[command.player_id] = { ...entry, alert: nextAlert, updated_at: Date.now() / 1000 };
        this.publish({ tags: tagsMap });
      }
    } else if (command.action === 'bulk_tag_manage') {
      const tagsMap = { ...(this.snapshot.tags ?? {}) };
      const op = command.operation ?? '';
      if (op === 'rename_tag' || op === 'delete_label') {
        const oldLower = (command.label ?? '').trim().toLowerCase();
        const newLbl = (command.new_label ?? '').trim();
        for (const [key, entry] of Object.entries(tagsMap)) {
          const cur = entry.labels ?? (entry.label ?? '').split(',').map((s) => s.trim()).filter(Boolean);
          if (!cur.some((l) => l.toLowerCase() === oldLower)) continue;
          const next = Array.from(
            new Set(
              cur.flatMap((l) => {
                if (l.toLowerCase() !== oldLower) return [l];
                return op === 'rename_tag' && newLbl ? [newLbl] : [];
              }),
            ),
          );
          if (next.length > 0) {
            tagsMap[key] = { ...entry, label: next.join(', '), labels: next, updated_at: Date.now() / 1000 };
          } else {
            delete tagsMap[key];
          }
        }
      } else {
        const ids = Array.isArray(command.player_ids) ? command.player_ids : [];
        for (const id of ids) {
          const entry = tagsMap[id];
          if (!entry) continue;
          if (op === 'clear_all') {
            delete tagsMap[id];
          } else if (op === 'alerts_on' || op === 'alerts_off') {
            tagsMap[id] = { ...entry, alert: op === 'alerts_on', updated_at: Date.now() / 1000 };
          } else if (op === 'add_tag' && command.label) {
            const cur = entry.labels ?? (entry.label ?? '').split(',').map((s) => s.trim()).filter(Boolean);
            const next = Array.from(new Set([...cur, ...command.label.split(',').map((s) => s.trim()).filter(Boolean)]));
            tagsMap[id] = { ...entry, label: next.join(', '), labels: next, updated_at: Date.now() / 1000 };
          }
        }
      }
      this.publish({ tags: tagsMap });
    } else if (command.action === 'kick_party_member' && command.player_id) {
      const nextParty = (this.snapshot.party_people ?? []).filter((p) => p.id !== command.player_id);
      const nextPlayers = this.snapshot.players.map((p) =>
        p.id === command.player_id ? { ...p, in_party: false, relationship: p.is_friend ? 'Friend' : 'Shard' } : p,
      );
      this.publish({ party_people: nextParty, players: nextPlayers });
    } else if (command.action === 'transfer_party_leader' && command.player_id) {
      const nextParty = (this.snapshot.party_people ?? []).map((p) => ({
        ...p,
        is_leader: p.id === command.player_id,
      }));
      this.publish({
        party_people: nextParty,
        party_leader_id: command.player_id,
        is_party_leader: false,
      });
    } else if (command.action === 'leave_party') {
      this.publish({ party_people: [], party_group_id: '', party_leader_id: '', is_party_leader: false });
    } else if (command.action === 'share_party_contracts') {
      const mates = (this.snapshot.party_people ?? []).filter((p) => !p.is_self);
      this.publish({
        party_auto_share_last_at: Date.now() / 1000,
        party_auto_share_status: `Shared active contracts with ${mates.length} party member(s).`,
      });
    } else if (command.action === 'set_auto_share_contracts') {
      const on = Boolean(command.enabled);
      this.publish({
        party_auto_share: on,
        party_auto_share_due: on ? Date.now() / 1000 + 60 : 0,
        party_auto_share_status: on ? 'Watching for party or contract changes.' : 'Auto-share paused.',
      });
    } else if (command.action === 'set_chat_active') {
      this.publish({ chat_active: Boolean(command.active ?? true) });
    } else if (command.action === 'set_chat_translate') {
      this.publish({ chat_auto_translate: Boolean(command.enabled ?? true) });
    } else if (command.action === 'send_chat_message' && command.group_id && command.text) {
      const ch = (this.snapshot.chat_channels ?? []).find((c) => c.id === command.group_id);
      const msgs = [...(this.snapshot.chat_messages ?? [])];
      const text = command.text.trim();
      const content = command.encode_zh ? `[zh] @IH@E8 (${text})` : text;
      msgs.push({
        id: `msg-${msgs.length + 1}`,
        group_id: command.group_id,
        channel_kind: ch?.kind ?? 'global',
        channel_label: ch?.label ?? 'Global',
        sender_id: 'pilot-000',
        sender_handle: 'You',
        is_self: true,
        raw_content: content,
        content: text,
        was_zh_encoded: Boolean(command.encode_zh),
        at: Date.now() / 1000,
      });
      this.publish({ chat_messages: msgs });
    } else if (command.action === 'start_voice_dictation') {
      this.publish({ voice_dictating: true });
    } else if (command.action === 'stop_voice_dictation') {
      const text = 'Voice transmission test message';
      this.publish({ voice_dictating: false, last_dictated_text: text });
      if (command.send && command.group_id) {
        const ch = (this.snapshot.chat_channels ?? []).find((c) => c.id === command.group_id);
        const msgs = [...(this.snapshot.chat_messages ?? [])];
        msgs.push({
          id: `msg-${msgs.length + 1}`,
          group_id: command.group_id,
          channel_kind: ch?.kind ?? 'global',
          channel_label: ch?.label ?? 'Global',
          sender_id: 'pilot-000',
          sender_handle: 'You',
          is_self: true,
          raw_content: command.encode_zh ? `[zh] @IH@E8 (${text})` : text,
          content: text,
          was_zh_encoded: Boolean(command.encode_zh),
          at: Date.now() / 1000,
        });
        this.publish({ chat_messages: msgs });
      }
    } else if (command.action === 'daylight_preferences' && command.system && command.body && command.site) {
      const prev = this.snapshot.daylight ?? {};
      this.publish({
        daylight: {
          ...prev,
          preferences: {
            system: command.system,
            body: command.body,
            site: command.site,
          },
        },
      });
    } else if (command.action === 'daylight_observe' && command.body && command.kind) {
      const prev = this.snapshot.daylight ?? {};
      const cal = { ...(prev.calibration ?? {}) };
      cal[command.body] = {
        phase_offset: 0.123,
        quality: 'Local observation · Just now',
        calibrated: true,
      };
      this.publish({
        daylight: {
          ...prev,
          calibration: cal,
          notice: {
            id: 'mock-obs',
            ok: true,
            message: `Observation saved. ${command.body} clock adjusted.`,
          },
        },
      });
    } else if (command.action === 'daylight_refresh') {
      const prev = this.snapshot.daylight ?? {};
      this.publish({
        daylight: {
          ...prev,
          sync: {
            state: 'ok',
            at: Date.now() / 1000,
            message: 'Public catalogue checked · timing calibration is separate',
          },
        },
      });
    } else if (command.action === 'piracy_toggle_wait') {
      const prev = this.snapshot.piracy ?? {};
      const watch = { ...(prev.piracy_watch ?? {}) };
      watch.waiting_active = !watch.waiting_active;
      watch.waiting_s = watch.waiting_s ?? 0;
      this.publish({ piracy: { ...prev, piracy_watch: watch } });
    } else if (command.action === 'piracy_reset_wait') {
      const prev = this.snapshot.piracy ?? {};
      const watch = { ...(prev.piracy_watch ?? {}) };
      watch.waiting_s = 0;
      this.publish({ piracy: { ...prev, piracy_watch: watch } });
    } else if (command.action === 'piracy_log_pull') {
      const prev = this.snapshot.piracy ?? {};
      const watch = { ...(prev.piracy_watch ?? {}) };
      const pulls = [...(watch.pulls ?? [])];
      const nextPull: PiracyPullEntry = {
        id: `pull-${pulls.length + 1}`,
        at: Date.now() / 1000,
        target: command.target ?? 'Unknown Vessel',
        lane: command.lane ?? 'Open Lane',
        outcome: command.outcome ?? 'catch',
        value_uec: command.value_uec ?? 0,
        notes: command.notes ?? '',
      };
      pulls.unshift(nextPull);
      const catches = pulls.filter((p) => p.outcome === 'catch').length;
      const totalLoot = pulls.reduce((acc, p) => acc + (p.value_uec ?? 0), 0);
      watch.pulls = pulls;
      watch.pull_stats = {
        total: pulls.length,
        catches,
        hit_rate: Math.round((catches / pulls.length) * 100),
        total_loot_uec: totalLoot,
      };
      this.publish({ piracy: { ...prev, piracy_watch: watch } });
    } else if (command.action === 'piracy_delete_pull' && command.pull_id) {
      const prev = this.snapshot.piracy ?? {};
      const watch = { ...(prev.piracy_watch ?? {}) };
      const pulls = (watch.pulls ?? []).filter((p) => p.id !== command.pull_id);
      const catches = pulls.filter((p) => p.outcome === 'catch').length;
      const totalLoot = pulls.reduce((acc, p) => acc + (p.value_uec ?? 0), 0);
      watch.pulls = pulls;
      watch.pull_stats = {
        total: pulls.length,
        catches,
        hit_rate: pulls.length > 0 ? Math.round((catches / pulls.length) * 100) : 0,
        total_loot_uec: totalLoot,
      };
      this.publish({ piracy: { ...prev, piracy_watch: watch } });
    } else if (command.action === 'knick_knacks_set_target' && command.material) {
      const kk = { ...(this.snapshot.knick_knacks ?? { status: 'ok', locations: [], category_counts: {}, items: [] }) };
      const prevT = kk.synth_targets ?? { cyan: [], red: [] };
      const mat = String(command.material).trim();
      const norm = (s: string) =>
        s
          .replace(/\s*\((?:ore|raw)\)\s*$/i, '')
          .replace(/^raw\s+/i, '')
          .replace(/aluminium/gi, 'aluminum')
          .replace(/quantanium/gi, 'quantainium')
          .replace(/pressurized\s+ice/gi, 'ice')
          .replace(/[^a-z0-9]/gi, '')
          .toLowerCase();
      const matKey = norm(mat);
      const cyan = (prevT.cyan ?? []).filter((x) => norm(x) !== matKey);
      const red = (prevT.red ?? []).filter((x) => norm(x) !== matKey);
      if (command.target === 'cyan') cyan.push(mat);
      else if (command.target === 'red') red.push(mat);
      kk.synth_targets = { cyan, red };
      this.publish({ knick_knacks: kk });
    }
  }

  private applyTagUpdate(
    targetIds: string[],
    labelText: string,
    clearTags: boolean,
    alertFlag?: boolean,
  ): void {
    const idSet = new Set(targetIds);
    const newTags = clearTags
      ? []
      : labelText
          .split(',')
          .map((t) => t.trim())
          .filter((t) => t.length > 0);
    const updateList = (list: Player[]): Player[] =>
      list.map((p) => {
        if (!idSet.has(p.id)) return p;
        const merged = clearTags ? [] : Array.from(new Set([...newTags]));
        return normalizePlayer({
          ...p,
          tags: merged,
          tag: merged.join(', '),
          manual_tag: merged.join(', '),
          alert: typeof alertFlag === 'boolean' ? alertFlag : p.alert,
        });
      });
    this.publish({
      players: updateList(this.snapshot.players),
      action_people: updateList(this.snapshot.action_people ?? []),
    });
  }
}

declare global {
  interface Window {
    chrome?: {
      webview?: {
        postMessage(message: unknown): void;
        addEventListener(
          type: 'message',
          listener: (event: { data: unknown }) => void,
        ): void;
        removeEventListener(
          type: 'message',
          listener: (event: { data: unknown }) => void,
        ): void;
      };
    };
  }
}

/**
 * Production WebView2 bridge using in-process COM postMessage channel.
 * Requires per-session bridge_token issued by the native C++ host.
 */
export class WebViewDesktopBridge implements DesktopBridge {
  private listeners = new Set<(snapshot: PeopleSnapshot) => void>();
  private snapshot: PeopleSnapshot | null = null;
  private bridgeToken = '';
  private sequence = 0;

  constructor() {
    const wv = typeof window !== 'undefined' ? window.chrome?.webview : undefined;
    if (wv) {
      wv.addEventListener('message', (event) => {
        const payload =
          typeof event.data === 'string' ? JSON.parse(event.data) : event.data;
        if (!payload || typeof payload !== 'object') return;
        const record = payload as Record<string, unknown>;
        if (typeof record.bridge_token === 'string' && record.bridge_token.length > 0) {
          this.bridgeToken = record.bridge_token;
        }
        if (record.kind === 'snapshot' && record.state && typeof record.state === 'object') {
          const stateObj = record.state as Partial<PeopleSnapshot>;
          this.snapshot = normalizeSnapshot({
            ...stateObj,
            mode: (record.mode as PeopleSnapshot['mode']) ?? stateObj.mode ?? 'people',
            market_items:
              (record.market_items as MarketCatalogItem[] | undefined) ??
              stateObj.market_items,
            home: (record.home as HomeOverviewState | undefined) ?? stateObj.home,
            daylight: (record.daylight as DaylightState | undefined) ?? stateObj.daylight,
            piracy: (record.piracy as PiracySnapshotPayload | undefined) ?? stateObj.piracy,
            mission: (record.mission as MissionLogState | undefined) ?? stateObj.mission,
            knick_knacks:
              (record.knick_knacks as KnickKnacksState | undefined) ?? stateObj.knick_knacks,
            telemetry:
              (record.telemetry as TelemetryState | undefined) ?? stateObj.telemetry,
            workspace:
              (record.workspace as WorkspacePayload | undefined) ?? stateObj.workspace,
          });
          for (const listener of this.listeners) {
            listener(this.snapshot);
          }
        }
      });
      wv.postMessage({ kind: 'ui_ready', at: Date.now() / 1000 });
    }
  }

  public subscribePeople(listener: (snapshot: PeopleSnapshot) => void): () => void {
    this.listeners.add(listener);
    if (this.snapshot) {
      listener(this.snapshot);
    }
    return () => {
      this.listeners.delete(listener);
    };
  }

  public async stagePlayers(ids: string[]): Promise<void> {
    await this.sendCommand({
      action: 'stage_people',
      player_ids: ids.slice(0, ACTION_LIMIT),
    });
  }

  public async sendCommand(command: DesktopCommand): Promise<void> {
    validateOutgoingCommand(command);
    const wv = typeof window !== 'undefined' ? window.chrome?.webview : undefined;
    if (!wv) {
      throw new Error('WebView2 host channel is not available');
    }
    this.sequence += 1;
    wv.postMessage({
      kind: 'command',
      bridge_token: this.bridgeToken,
      client_seq: this.sequence,
      at: Date.now() / 1000,
      command,
    });
  }
}
