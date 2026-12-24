import { InMemoryDesktopBridge } from './bridge';
import { DesktopAppController } from './people_controller';

export async function runWorkspaceViewsRegressionSuite(root: HTMLElement): Promise<{
  passed: boolean;
  checks: Record<string, boolean>;
}> {
  const checks: Record<string, boolean> = {};
  const bridge = new InMemoryDesktopBridge({
    revision: 1,
    session: 'test-session',
    players: [],
    mode: 'servers',
    notifications: [
      { id: 'tagged-1', kind: 'player_join', category: 'tagged', title: 'Tagged citizen joined: Pilot <North>', detail: 'Join alert · Avoid', at: Date.now() / 1000 },
      { id: 'uex-1', kind: 'uex_message', category: 'uex', title: 'UEX Message · Ouratite', detail: 'New offer received', at: Date.now() / 1000 },
    ],
    sc_telemetry: {
      connected: true,
      observed_at: Date.now() / 1000,
      player_name: 'Pilot <North>',
      role: 'Pilot',
      credit_balance: 12450,
      crime_stat: 0,
      jurisdiction: 'Stanton',
      vitals: { health: { current: 100, maximum: 100 } },
      vehicle: { name: 'Aegis Avenger', mode: 'NAV', speed: 142, altitude: 850 },
      contract: { title: 'Recover Supplies', objective: 'Reach the wreck', completed: 1, total: 3 },
    },
    workspace: {
      servers: {
        session_token: 'tok-live-1',
        full_shard_id: 'pub_use1b_100_042',
        shard_name: 'Clean Pyro',
        region: 'US East',
        location: 'ORISON',
        joined_at: Date.now() / 1000 - 300,
        hop: '1st join',
        cooldowns: [{ label: 'Hangar Sweep', remaining: '42m' }],
        shard_observation: { visits: 3, first_recorded_local: '2026-11-20 10:00:00', explanation: 'Local PC observation' },
        session_log: {
          count: 2,
          total: 2,
          offset: 0,
          regions: ['use1b', 'euw1a'],
          timezone: 'Asia/Taipei · UTC+08:00',
          filters: {},
        },
        session_rows: [
          {
            id: 's1',
            name: 'Clean Pyro',
            joined_local: '2026-11-28 03:00:00',
            left_local: 'Still playing',
            full_shard_id: 'pub_use1b_100_042',
            shard_id: '042',
            shard_short: '42',
            duration: '5m 0s',
            is_active: true,
            status: 'Current session',
            visit: 'Return #3',
            region: 'USE1B',
            region_display: 'US East',
            notes: 'Initial server note',
            locations: [{ name: 'ORISON', observed_local: '2026-11-28 03:02:00' }],
            encounters: [{ target: 'SnarePilot', observed_local: '2026-11-28 03:04:00' }],
            reminders: [{ label: 'Hangar Sweep' }],
            observation: { first_recorded_local: '2026-11-20 10:00:00', visits: 3, explanation: 'Observed locally' },
            interdiction_reports: 1,
          },
          {
            id: 's2',
            name: 'Shard 19',
            joined_local: '2026-11-27 21:00:00',
            left_local: '2026-11-27 22:30:00',
            full_shard_id: 'pub_euw1a_100_019',
            shard_id: '019',
            shard_short: '19',
            duration: '1h 30m',
            is_active: false,
            status: 'Ended',
            visit: 'First recorded visit',
            region: 'EUW1A',
            region_display: 'Europe',
            notes: 'Second server',
            locations: [],
            encounters: [],
            interdiction_reports: 0,
          },
        ],
      },
    },
  });

  const controller = new DesktopAppController(root, bridge);
  const srvSection = root.querySelector<HTMLElement>('#ss-view-servers')!;
  checks.servers_mode_mounted_with_live_banner_and_locations = Boolean(
    !srvSection.hidden &&
      srvSection.textContent?.includes('LIVE SHARD CONNECTION') &&
      srvSection.textContent?.includes('ORISON') &&
      srvSection.textContent?.includes('SnarePilot'),
  );
  bridge.publish({ mode: 'telemetry' });
  const telemetrySection = root.querySelector<HTMLElement>('#ss-view-telemetry')!;
  const gameStateCard = telemetrySection.querySelector<HTMLElement>('#ss-telem-game-state');
  checks.player_vehicle_contract_telemetry_is_on_telemetry_page = Boolean(
    telemetrySection.textContent?.includes('Aegis Avenger') &&
    telemetrySection.textContent?.includes('Recover Supplies'),
  );
  checks.player_telemetry_text_is_escaped = Boolean(
    gameStateCard?.innerHTML.includes('Pilot &lt;North&gt;') &&
    !gameStateCard.querySelector('north'),
  );
  checks.servers_page_excludes_player_and_vehicle_details = Boolean(
    !srvSection.textContent?.includes('Pilot <North>') &&
    !srvSection.textContent?.includes('Aegis Avenger') &&
    !srvSection.textContent?.includes('Recover Supplies'),
  );
  bridge.publish({ mode: 'buyer_alerts' });
  bridge.publish({ mode: 'people' });
  const buyerNotices = root.querySelector<HTMLElement>('#market-notices-tbody');
  const taggedNotices = root.querySelector<HTMLElement>('#people-tagged-notices');
  checks.buyer_alerts_and_citizen_alerts_are_separated = Boolean(
    buyerNotices?.textContent?.includes('UEX Message') &&
    !buyerNotices?.textContent?.includes('Tagged citizen') &&
    taggedNotices?.textContent?.includes('Tagged citizen joined'),
  );

  // Save edited session note & rename shard
  const noteEl = srvSection.querySelector<HTMLTextAreaElement>('#ss-srv-note-editor')!;
  noteEl.value = 'Smooth 28 SFPS cargo run';
  noteEl.dispatchEvent(new Event('input', { bubbles: true }));
  srvSection.querySelector<HTMLButtonElement>('[data-srv-action="save_note"]')?.click();
  const shardInput = srvSection.querySelector<HTMLInputElement>('#ss-srv-shard-name')!;
  shardInput.value = 'Cargo Haven';
  shardInput.dispatchEvent(new Event('input', { bubbles: true }));
  srvSection.querySelector<HTMLButtonElement>('[data-srv-action="rename_shard"]')?.click();
  srvSection.querySelector<HTMLButtonElement>('[data-srv-action="set_cooldown"]')?.click();
  checks.servers_dispatches_note_rename_and_cooldown = Boolean(
    bridge.commands.some((c) => c.action === 'session_note' && c.session_id === 's1' && c.text === 'Smooth 28 SFPS cargo run') &&
      bridge.commands.some((c) => c.action === 'server_rename' && c.name === 'Cargo Haven') &&
      bridge.commands.some((c) => c.action === 'server_cooldown'),
  );

  // Switch to Mining Diary
  bridge.publish({
    mode: 'diary',
    workspace: {
      diary: {
        diary: {
          revision: 1,
          count: 2,
          offset: 0,
          systems: ['Stanton'],
          patches: ['4.10.2'],
          records: [
            {
              label: 'Largest scan',
              value: '98,000 kg',
              id: 'd1',
              entry: { id: 'd1', kind: 'scanned', material: 'Quantanium', mass_kg: 98000, quality: 910, system: 'Stanton', location: 'Wala' },
            },
          ],
          rows: [
            {
              id: 'd1',
              name: 'Quantanium · Rock scanned',
              kind: 'Rock scanned',
              category: 'Stanton / Wala',
              detail: '',
              entry: {
                id: 'd1',
                kind: 'scanned',
                material: 'Quantanium',
                mass_kg: 98000,
                quality: 910,
                system: 'Stanton',
                location: 'Wala',
                parts: [{ material: 'Quantanium', percent: 34.5, quality: 910 }],
              },
            },
            {
              id: 'd2',
              name: 'Quantanium · Rock scanned',
              kind: 'Rock scanned',
              category: 'Stanton / Wala',
              detail: '',
              entry: { id: 'd2', kind: 'scanned', material: 'Quantanium', mass_kg: 44000, system: 'Stanton', location: 'Wala' },
            },
          ],
        },
        auto_log: true,
      },
    },
  });

  const diarySection = root.querySelector<HTMLElement>('#ss-view-diary')!;
  const recBtn = diarySection.querySelector<HTMLButtonElement>('[data-diary-record-id="d1"]');
  recBtn?.click();
  diarySection.querySelector<HTMLElement>('[data-diary-row-id="d1"]')?.click();
  const c1 = diarySection.querySelector<HTMLInputElement>('[data-diary-check="d1"]')!;
  const c2 = diarySection.querySelector<HTMLInputElement>('[data-diary-check="d2"]')!;
  c1.checked = true;
  c1.dispatchEvent(new Event('click', { bubbles: true }));
  c2.checked = true;
  c2.dispatchEvent(new Event('click', { bubbles: true }));
  diarySection.querySelector<HTMLButtonElement>('[data-diary-action="merge_scans"]')?.click();
  const autoBox = diarySection.querySelector<HTMLInputElement>('#ss-diary-auto-log')!;
  autoBox.checked = false;
  autoBox.dispatchEvent(new Event('change', { bubbles: true }));

  checks.diary_records_merge_and_autolog_work = Boolean(
    !diarySection.hidden &&
      diarySection.textContent?.includes('34.5% Quantanium') &&
      bridge.commands.some((c) => c.action === 'diary_merge' && c.entry_ids?.length === 2) &&
      bridge.commands.some((c) => c.action === 'diary_toggle_auto_log' && c.enabled === false),
  );

  // Switch to Settings
  bridge.publish({
    mode: 'settings',
    home: { synthstrings: {
      state: 'ready', patch_label: 'Star Citizen 5.0.0 · LIVE',
      status_label: 'SynthStrings ready', status_kind: 'ready',
      summary: 'Game text verified for this patch.', at: Date.now() / 1000,
    } },
    workspace: {
      settings: {
        general: {
          auto_start: true,
          scan_on_launch: true,
          show_hud: true,
          session_strip: true,
          snare_alerts: true,
          screen_reading: true,
          activity_available: true,
          server_hud_available: true,
          piracy_available: true,
          strings_available: true,
        },
        hotkeys: {
          enabled: false,
          game_only: true,
          toggle: { key: 134, modifiers: 0, label: 'F23' },
          cycle: { key: 135, modifiers: 0, label: 'F24' },
          status_text: 'HUD shortcuts are disabled.',
          hotkey_ok: false,
        },
        privacy: { paused: false, pause_unfocused: true, account_access: true, game_running: false },
        uex: { connected: true, suffix: '9abc' },
      },
    },
  });

  const setSection = root.querySelector<HTMLElement>('#ss-view-settings')!;
  setSection.querySelector<HTMLButtonElement>('[data-set-action="save_general"]')?.click();
  const telemetryPhrase = setSection.querySelector<HTMLInputElement>('[data-telemetry-passphrase]')!;
  telemetryPhrase.value = 'sample-game-passphrase';
  setSection.querySelector<HTMLButtonElement>('[data-set-action="telemetry_save_passphrase"]')?.click();
  setSection.querySelector<HTMLButtonElement>('[data-set-tab="hotkeys"]')?.click();
  setSection.querySelector<HTMLButtonElement>('[data-set-action="preset_f23_f24"]')?.click();
  setSection.querySelector<HTMLButtonElement>('[data-set-action="save_hotkeys"]')?.click();
  setSection.querySelector<HTMLButtonElement>('[data-set-tab="privacy"]')?.click();
  const pauseCb = setSection.querySelector<HTMLInputElement>('[data-set-privacy-opt="paused"]')!;
  pauseCb.checked = true;
  pauseCb.dispatchEvent(new Event('change', { bubbles: true }));
  setSection.querySelector<HTMLButtonElement>('[data-set-tab="connections"]')?.click();
  const uexInput = setSection.querySelector<HTMLInputElement>('#ss-set-uex-key')!;
  uexInput.value = '0123456789abcdef0123456789abcdef01234567';
  uexInput.dispatchEvent(new Event('input', { bubbles: true }));
  setSection.querySelector<HTMLButtonElement>('[data-set-action="uex_connect"]')?.click();

  checks.settings_tabs_and_commands_work = Boolean(
    !setSection.hidden &&
      setSection.textContent?.includes('…9abc') &&
      !setSection.querySelector('[data-set-general-key="auto_start"]') &&
      setSection.querySelector('[data-set-action="open_acceptance"]') &&
      bridge.commands.some((c) => c.action === 'settings_save_general') &&
      bridge.commands.some((c) => c.action === 'settings_save_hotkeys' && c.toggle_key === 134 && c.cycle_key === 135) &&
      bridge.commands.some((c) => c.action === 'settings_save_privacy' && c.paused === true) &&
      bridge.commands.some((c) => c.action === 'settings_save_uex' && c.operation === 'connect') &&
      bridge.commands.some((c) => c.action === 'telemetry_save_passphrase' && c.passphrase === 'sample-game-passphrase'),
  );
  setSection.querySelector<HTMLButtonElement>('[data-set-action="open_strings"]')?.click();
  setSection.querySelector<HTMLButtonElement>('[data-set-action="strings_check"]')?.click();
  checks.synthstrings_lives_inside_settings = Boolean(
    setSection.textContent?.includes('Star Citizen 5.0.0 · LIVE') &&
      setSection.textContent?.includes('Last verified:') &&
      !setSection.textContent?.includes('Restart Star Citizen to refresh') &&
      bridge.commands.some((c) => c.action === 'strings_check'),
  );

  // Switch to Automations
  bridge.publish({
    mode: 'acceptance',
    workspace: {
      acceptance: {
        auto_launch_mode: 'off',
        prefs: {
          enabled: true,
          party_enabled: false,
          friend_enabled: false,
          hide_global_chat: false,
          hide_hud_alerts: false,
        },
        status: {
          fresh: true,
          armed: true,
          queued: 0,
          attempts: 2,
          confirmed: 2,
          decision: 'Watching for prompts',
        },
        auto_share: { fresh: true, enabled: false, status: 'Automatic sharing is off.' },
      },
    },
  });

  const accSection = root.querySelector<HTMLElement>('#ss-view-acceptance')!;
  const partyPrefCb = accSection.querySelector<HTMLInputElement>('[data-acc-pref="party_enabled"]')!;
  partyPrefCb.checked = true;
  partyPrefCb.dispatchEvent(new Event('change', { bubbles: true }));
  const gameLaunchRadio = accSection.querySelector<HTMLInputElement>('[data-auto-launch-mode="game"]')!;
  gameLaunchRadio.checked = true;
  gameLaunchRadio.dispatchEvent(new Event('change', { bubbles: true }));
  checks.auto_launch_options_work = Boolean(
    accSection.textContent?.includes('RSI Launcher') &&
      accSection.textContent?.includes('Star Citizen') &&
      accSection.textContent?.includes('Never') &&
      bridge.commands.some((c) => c.action === 'auto_launch_save' && c.mode === 'game'),
  );
  bridge.publish({
    mode: 'acceptance',
    workspace: { acceptance: { auto_launch_mode: 'off', status_message: 'Updating the Windows process trigger…' } },
  });
  checks.auto_launch_choice_stays_selected_while_saving = Boolean(
    accSection.querySelector<HTMLInputElement>('[data-auto-launch-mode="game"]')?.checked,
  );
  checks.acceptance_renders_and_saves_prefs = Boolean(
    !accSection.hidden &&
      !accSection.textContent?.includes('BACKGROUND AUTOMATION ENGINE') &&
      bridge.commands.some((c) => c.action === 'acceptance_save_prefs' && c.party_enabled === true) &&
      accSection.textContent?.includes('Generic r_DisplayInfo, population and HUD OCR are retired'),
  );

  const autoShareCb = accSection.querySelector<HTMLInputElement>('[data-auto-share="true"]')!;
  const autoShareTextBeforeUpdate = autoShareCb.parentElement?.textContent;
  bridge.publish({
    mode: 'acceptance',
    workspace: { acceptance: { auto_share: { fresh: true, enabled: false, status: 'Changing countdown…', due_at: 12345 } } },
  });
  checks.auto_share_copy_does_not_shift = autoShareCb.parentElement?.textContent === autoShareTextBeforeUpdate;
  autoShareCb.checked = true;
  autoShareCb.dispatchEvent(new Event('change', { bubbles: true }));
  checks.auto_share_is_in_automations = Boolean(
    autoShareCb &&
      accSection.textContent?.includes('Automatically re-share active contracts with your party') &&
      bridge.commands.some((c) => c.action === 'set_auto_share_contracts' && c.enabled === true) &&
      !root.querySelector('#party-auto-share-checkbox'),
  );

  // Switch to Rock Bookmarks
  bridge.publish({
    mode: 'bookmarks',
    workspace: {
      bookmarks: {
        bodies: [{ id: 'Stanton/Wala', name: 'Wala', system: 'Stanton' }],
        selected: 'bm1',
        armed: false,
        message: 'Bookmark selected.',
        marks: [
          {
            id: 'bm1',
            name: 'Quant Cluster',
            body_id: 'Stanton/Wala',
            stand_off_m: 120,
            fix: { full_shard_id: 'pub_use1b_100_042' },
            rotation_check: { error_m: 4.2, passed: true },
          },
        ],
        guidance: {
          distance_m: 1840,
          surface_m: 1835,
          bearing_deg: 127.5,
          target_height_delta_m: 12,
          fix_age_s: 3,
          status: 'Stationary rotation check passed',
        },
      },
    },
  });
  const bmSection = root.querySelector<HTMLElement>('#ss-view-bookmarks')!;
  bmSection.querySelector<HTMLButtonElement>('[data-bm-action="arm_mark"]')?.click();
  checks.bookmarks_renders_guidance_and_arms_capture = Boolean(
    !bmSection.hidden &&
      bmSection.textContent?.includes('Quant Cluster') &&
      bmSection.textContent?.includes('127.5') &&
      bridge.commands.some((c) => c.action === 'nav_arm' && c.body_id === 'Stanton/Wala' && c.role === 'mark'),
  );

  // Switch to Item & Ship Finder (default starred items, sub-tabs, and smart ARC-L2 shop highlight)
  bridge.publish({
    mode: 'directory',
    workspace: {
      directory: {
        tab: 'items',
        query: 'Dragonfire',
        kind: 'All',
        category: 'All categories',
        categories: ['Missiles'],
        matched: 1,
        player_location: 'ARC-L2 Lively Pathway Station',
        selected_id: 'dir-msl-1',
        rows: [
          { id: 'dir-msl-1', item_id: '7001', name: 'Dragonfire III Missile', kind: 'Component', category: 'Missiles', favorite: false },
        ],
        selected_item: {
          id: 'dir-msl-1',
          item_id: '7001',
          name: 'Dragonfire III Missile',
          kind: 'Component',
          category: 'Missiles',
          favorite: false,
        },
        shops: {
          checked_label: 'just now',
          rows: [
            { shop: 'Dumpers Depot', place: 'Stanton · Area18', price: 2100, deal: 'lowest', reported_label: '1h ago', patch_label: '4.10' },
            { shop: 'Platinum Bay', place: 'Stanton · ArcCorp · ARC-L2', price: 2450, deal: 'higher', delta_vs_lowest: 350, reported_label: '1h ago', patch_label: '4.10' },
          ],
        },
      },
    },
  });
  const dirSection = root.querySelector<HTMLElement>('#ss-view-directory')!;
  const firstShopText = dirSection.querySelector('.ss-dir-shop-row')?.textContent ?? '';
  const hasSearchButton = Boolean(dirSection.querySelector('[data-dir-action="search"]'));
  dirSection.querySelector<HTMLButtonElement>('[data-dir-action="search"]')?.click();
  dirSection.querySelector<HTMLButtonElement>('[data-dir-tab="vehicles"]')?.click();
  const vehicleSearchVal = dirSection.querySelector<HTMLInputElement>('#ss-dir-search')?.value ?? 'stale';
  const hasMfgSelect = Boolean(dirSection.querySelector('#ss-dir-manufacturer'));
  dirSection.querySelector<HTMLButtonElement>('[data-dir-fav="dir-msl-1"]')?.click();
  bridge.publish({
    mode: 'directory',
    workspace: {
      directory: {
        tab: 'vehicles',
        query: 'Carrack',
        kind: 'All',
        category: 'All categories',
        manufacturer: 'Anvil Aerospace',
        manufacturers: ['Anvil Aerospace', 'Drake Interplanetary'],
        categories: ['Exploration'],
        external_sync: true,
        matched: 1,
        selected_id: 'veh-carrack',
        rows: [
          { id: 'veh-carrack', item_id: 'vehicle-39', name: 'Anvil Carrack', kind: 'Ship', category: 'Exploration', manufacturer: 'Anvil Aerospace', favorite: false },
          { id: 'wikelo-test', name: 'Drake Pitbull Wikelo Sneak Special', kind: 'Ship', category: 'Wikelo Barter Ships', manufacturer: 'Drake Interplanetary', manual_inventory: true, manual_owned: false },
        ],
        selected_item: {
          id: 'veh-carrack',
          item_id: 'vehicle-39',
          name: 'Anvil Carrack',
          kind: 'Ship',
          category: 'Exploration',
          manufacturer: 'Anvil Aerospace',
          ship_overview: { scu: 456, crew: '6', length: 126, width: 74, height: 30 },
          ship_stats: {
            role: 'Expedition',
            hull_hp: 88000,
            shield_hp: 144000,
            armor_physical: 0.75,
            armor_energy: 0.6,
            armor_deflection_physical: 420,
            armor_deflection_energy: 240,
            quantum_fuel_scu: 20.9,
            quantum_fuel_tanks: 1,
          },
        },
        shops: { rows: [] },
      },
    },
  });
  const carrackText = dirSection.textContent ?? '';
  const hasCardSwitch = Boolean(dirSection.querySelector('[data-dir-layout="cards"]'));
  const hasManualShipButton = Boolean(dirSection.querySelector('[data-dir-manual-owned="wikelo-test"]'));
  dirSection.querySelector<HTMLButtonElement>('[data-dir-manual-owned="wikelo-test"]')?.click();
  checks.directory_renders_dossier_and_toggles_favorite = Boolean(
    !dirSection.hidden &&
      firstShopText.includes('ARC-L2') &&
      firstShopText.includes('YOU ARE HERE') &&
      hasSearchButton &&
      hasCardSwitch &&
      hasManualShipButton &&
      vehicleSearchVal === '' &&
      hasMfgSelect &&
      carrackText.includes('88,000') &&
      carrackText.includes('20.9 SCU') &&
      carrackText.includes('420 pts') &&
      carrackText.includes('240 pts') &&
      Boolean(dirSection.querySelector('.ss-mode-tabs')) &&
      Boolean(dirSection.querySelector('.ss-tab.is-active')) &&
      bridge.commands.some((c) => c.action === 'directory_view' && c.mode === 'vehicles' && c.switch_tab === true) &&
      bridge.commands.some((c) => c.action === 'directory_toggle_favorite' && c.entry_id === 'dir-msl-1') &&
      bridge.commands.some((c) => c.action === 'directory_toggle_manual_ship' && c.entry_id === 'wikelo-test'),
  );

  // Switch to Executive Hangar
  bridge.publish({
    mode: 'executive_hangar',
    workspace: {
      executive_hangar: {
        timing: {
          known: true,
          phase: 'charging',
          lights: ['green', 'green', 'red', 'red', 'red'],
          remaining_ms: 4294000,
          light_remaining_ms: 820000,
          event_ms: Date.now() + 4294000,
          next_open_ms: Date.now() + 4294000,
          source_modified: '2026-10-29',
          patch: '4.10.2-LIVE',
          community_synced: true,
          reason: 'Timing verified against PYAM community feed',
        },
        boards: {
          ready: true,
          auto_synced: true,
          counts: [2, 1, 1, 0, 2, 1, 1],
          complete_sets: 0,
          can_undo: false,
          pending: false,
        },
        exec_ships: [
          { crc: 2651921316, name: 'Anvil F7A Hornet Mk II (PYAM Exec)', role: 'Fighter', owned: true, quantity: 1 },
          { crc: 3494349459, name: 'Drake Corsair (PYAM Exec)', role: 'Exploration', owned: false, quantity: 0 },
        ],
      },
    },
  });

  const ehSection = root.querySelector<HTMLElement>('#ss-view-executive-hangar')!;
  const rects = ehSection.querySelectorAll('.ss-eh-rect');
  const bulkheadLine = ehSection.querySelector('.ss-eh-bulkhead-line');
  ehSection.querySelector<HTMLButtonElement>('[data-eh-board-op="add_set"]')?.click();
  ehSection.querySelector<HTMLButtonElement>('[data-eh-find-ship="Drake Corsair (PYAM Exec)"]')?.click();
  checks.executive_hangar_renders_rectangles_boards_and_ships = Boolean(
    !ehSection.hidden &&
      rects.length === 5 &&
      bulkheadLine &&
      ehSection.textContent?.includes('Missing for Set') &&
      ehSection.textContent?.includes('Anvil F7A Hornet Mk II') &&
      bridge.commands.some((c) => c.action === 'hangar_board_cmd' && c.board_op === 'add_set') &&
      bridge.commands.some((c) => c.action === 'hangar_open_finder' && c.ship_name === 'Drake Corsair (PYAM Exec)'),
  );

  // Switch to Fate Roulette
  bridge.publish({
    mode: 'roulette',
    workspace: {
      roulette: {
        category_prefs: {
          pvp: true,
          masochism: true,
          mining: true,
          trading: true,
          missions: true,
          exploration: true,
          social: true,
          racing: true,
          chaos: true,
          collection: true,
          blueprints: true,
          ships: true,
        },
        unowned_bp_count: 142,
        unowned_ship_count: 45,
        dynamic_blueprints: [
          {
            label: 'UNLOCK: P4-AR "Nightstalker" Rifle',
            wheel_label: 'BP: P4-AR..',
            description: 'FPS Weapon · Unlock via Ghost Arena',
            is_wanted: true,
            blueprint_index: 12,
          },
        ],
        dynamic_collections: [
          { label: 'COLLECT: Q800+ Quantainium', wheel_label: 'Q800+ Quant', description: 'Mine 4 SCU Quantainium at Q800+', target_material: 'Quantainium' },
        ],
        dynamic_ships: [
          { label: 'EARN SHIP: Drake Corsair', wheel_label: 'SHIP: Drake..', description: 'Drake Interplanetary · Exploration', ship_crc: 3494349459, ship_name: 'Drake Corsair' },
        ],
      },
    },
  });

  const rlSection = root.querySelector<HTMLElement>('#ss-view-roulette')!;
  const masCount = rlSection.querySelector('[data-rl-cat="masochism"]')?.querySelector('.ss-rl-cat-cnt')?.textContent ?? '';
  const expCount = rlSection.querySelector('[data-rl-cat="exploration"]')?.querySelector('.ss-rl-cat-cnt')?.textContent ?? '';
  const socCount = rlSection.querySelector('[data-rl-cat="social"]')?.querySelector('.ss-rl-cat-cnt')?.textContent ?? '';
  rlSection.querySelector<HTMLButtonElement>('#ss-rl-spin-btn')?.click();
  const hasLockedRoll = rlSection.textContent?.includes('Copy for Discord') ?? false;
  rlSection.querySelector<HTMLButtonElement>('[data-rl-preset="discord"]')?.click();
  checks.roulette_expands_pools_spins_and_shares = Boolean(
    !rlSection.hidden &&
      Number(masCount) >= 16 &&
      Number(expCount) >= 14 &&
      Number(socCount) >= 14 &&
      hasLockedRoll &&
      rlSection.textContent?.includes('SPINS: 1') &&
      bridge.commands.some((c) => c.action === 'roulette_save_prefs'),
  );

  controller.destroy();
  const passed = Object.values(checks).every(Boolean);
  return { passed, checks };
}
