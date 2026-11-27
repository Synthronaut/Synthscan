import type { DesktopBridge, ExecutiveHangarWorkspaceState } from './bridge';

export interface ExecutiveHangarViewCallbacks {
  onNotice?: (message: string) => void;
}

type ShipFilter = 'all' | 'needed' | 'owned';

const COMPBOARD_META: { code: string; location: string; zone: string }[] = [
  { code: 'DCHS-01', location: 'Checkmate Contested Zone', zone: 'Checkmate' },
  { code: 'DCHS-02', location: 'Checkmate Contested Zone', zone: 'Checkmate' },
  { code: 'DCHS-03', location: 'Checkmate Contested Zone', zone: 'Checkmate' },
  { code: 'DCHS-04', location: 'Orbituary Contested Zone', zone: 'Orbituary' },
  { code: 'DCHS-05', location: 'Ruin Station Contested Zone', zone: 'Ruin Station' },
  { code: 'DCHS-06', location: 'Ruin Station Contested Zone', zone: 'Ruin Station' },
  { code: 'DCHS-07', location: 'Orbituary Contested Zone', zone: 'Orbituary' },
];

const CZ_STATIONS: { station: string; boards: number[] }[] = [
  { station: 'Checkmate', boards: [0, 1, 2] },
  { station: 'Orbituary', boards: [3, 6] },
  { station: 'Ruin Station', boards: [4, 5] },
];

const DEFAULT_EXEC_SHIPS = [
  { crc: 2651921316, name: 'Anvil F7A Hornet Mk II (PYAM Exec)', role: 'Fighter' },
  { crc: 981430424, name: 'Anvil F8C Lightning (PYAM Exec)', role: 'Fighter' },
  { crc: 3494349459, name: 'Drake Corsair (PYAM Exec)', role: 'Exploration' },
  { crc: 4155388182, name: 'Drake Cutlass Black (PYAM Exec)', role: 'Multi-Role' },
  { crc: 1054717367, name: 'Gatac Syulen (PYAM Exec)', role: 'Starter / Cargo' },
  { crc: 3428858608, name: 'Mirai Guardian MX Wikelo War Special', role: 'Combat' },
  { crc: 2002062392, name: 'RSI Meteor PYAM Exec', role: 'Combat' },
  { crc: 1109514387, name: 'RSI Scorpius Stealth (PYAM Exec)', role: 'Fighter' },
];

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtDuration(ms: number, withHours = true): string {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  if (withHours) return `${pad(hrs)}:${pad(mins)}:${pad(secs)}`;
  return `${pad(Math.floor(total / 60))}:${pad(secs)}`;
}

function fmtLocalTarget(epochMs?: number): string {
  if (!epochMs || !Number.isFinite(epochMs) || epochMs <= 0) return '';
  try {
    const d = new Date(epochMs);
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

export class ExecutiveHangarViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: ExecutiveHangarViewCallbacks;

  private state: ExecutiveHangarWorkspaceState | null = null;
  private shipFilter: ShipFilter = 'all';
  private syncMs = 0;
  private syncPerfMs = 0;
  private lastSig = '';
  private tickTimerId: number | null = null;

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: ExecutiveHangarViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderShell();
  }

  public update(ws?: ExecutiveHangarWorkspaceState | null): void {
    this.state = ws ?? {};
    this.syncPerfMs = typeof performance !== 'undefined' ? performance.now() : Date.now();
    this.syncMs = Date.now();

    const sig = JSON.stringify({
      timing: {
        known: this.state.timing?.known,
        phase: this.state.timing?.phase,
        lights: this.state.timing?.lights,
        event_ms: this.state.timing?.event_ms,
        next_open_ms: this.state.timing?.next_open_ms,
        closes_ms: this.state.timing?.closes_ms,
        source_modified: this.state.timing?.source_modified,
        patch: this.state.timing?.patch,
        fetching: this.state.timing?.fetching,
        community_synced: this.state.timing?.community_synced,
        reason: this.state.timing?.reason,
      },
      boards: this.state.boards,
      ships: this.state.exec_ships,
      shipFilter: this.shipFilter,
    });

    if (sig !== this.lastSig) {
      this.lastSig = sig;
      this.render();
    } else {
      this.tickClocks();
    }
  }

  public destroy(): void {
    if (this.tickTimerId !== null && typeof window !== 'undefined' && typeof window.clearInterval === 'function') {
      window.clearInterval(this.tickTimerId);
      this.tickTimerId = null;
    }
  }

  private liveRemainingMs(): { mainMs: number; lightMs: number } {
    const t = this.state?.timing;
    if (!t?.known) return { mainMs: 0, lightMs: 0 };
    const nowPerf = typeof performance !== 'undefined' ? performance.now() : Date.now();
    const elapsed = Math.max(0, nowPerf - this.syncPerfMs);
    return {
      mainMs: Math.max(0, (t.remaining_ms ?? 0) - elapsed),
      lightMs: Math.max(0, (t.light_remaining_ms ?? 0) - elapsed),
    };
  }

  private tickClocks(): void {
    const t = this.state?.timing;
    const clockEl = this.root.querySelector<HTMLElement>('#ss-eh-main-clock');
    const lightEl = this.root.querySelector<HTMLElement>('#ss-eh-light-clock');
    if (!clockEl) return;
    if (!t?.known) {
      clockEl.textContent = '--:--:--';
      if (lightEl) lightEl.textContent = 'Awaiting schedule';
      return;
    }
    const { mainMs, lightMs } = this.liveRemainingMs();
    clockEl.textContent = fmtDuration(mainMs, true);
    if (lightEl) {
      lightEl.textContent = `Next light change in ${fmtDuration(lightMs, false)}`;
    }
  }

  private renderShell(): void {
    this.root.innerHTML = `<div class="ss-eh-shell" id="ss-eh-shell"></div>`;

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      const filterBtn = target.closest<HTMLButtonElement>('[data-eh-ship-filter]');
      if (filterBtn) {
        const next = filterBtn.dataset.ehShipFilter as ShipFilter;
        if (next && next !== this.shipFilter) {
          this.shipFilter = next;
          this.render();
        }
        return;
      }

      const shipBtn = target.closest<HTMLElement>('[data-eh-find-ship]');
      if (shipBtn) {
        const shipName = shipBtn.dataset.ehFindShip ?? '';
        if (shipName) {
          void this.bridge.sendCommand({ action: 'hangar_open_finder', ship_name: shipName });
        }
        return;
      }

      const boardBtn = target.closest<HTMLButtonElement>('[data-eh-board-op]');
      if (boardBtn && !boardBtn.disabled) {
        const op = boardBtn.dataset.ehBoardOp as 'adjust' | 'add_set' | 'use_set' | 'undo_set';
        const index = boardBtn.dataset.ehIndex !== undefined ? Number(boardBtn.dataset.ehIndex) : undefined;
        const delta = boardBtn.dataset.ehDelta !== undefined ? Number(boardBtn.dataset.ehDelta) : undefined;
        void this.bridge.sendCommand({
          action: 'hangar_board_cmd',
          board_op: op,
          index,
          delta,
        });
        return;
      }

      const actBtn = target.closest<HTMLButtonElement>('[data-eh-action]');
      if (!actBtn) return;
      const act = actBtn.dataset.ehAction ?? '';
      if (act === 'open_hud') {
        void this.bridge.sendCommand({ action: 'hangar_open_hud' });
      } else if (act === 'refresh_timing') {
        this.callbacks.onNotice?.('Refreshing PYAM community schedule…');
        void this.bridge.sendCommand({ action: 'hangar_refresh_timing' });
      }
    });

    if (typeof window !== 'undefined' && typeof window.setInterval === 'function' && this.tickTimerId === null) {
      this.tickTimerId = window.setInterval(() => {
        if (!this.root.hidden && this.state?.timing?.known) {
          this.tickClocks();
        }
      }, 250);
    }

    this.render();
  }

  private render(): void {
    const shell = this.root.querySelector<HTMLElement>('#ss-eh-shell');
    if (!shell) return;

    const timing = this.state?.timing;
    const known = Boolean(timing?.known);
    const phase = known ? timing?.phase || 'waiting' : 'waiting';
    const synced = Boolean(known && timing?.community_synced);
    const lights: ('green' | 'red' | 'empty')[] =
      known && Array.isArray(timing?.lights) && timing.lights.length === 5
        ? timing.lights
        : ['empty', 'empty', 'empty', 'empty', 'empty'];
    const greenCount = lights.filter((l) => l === 'green').length;
    const redCount = lights.filter((l) => l === 'red').length;

    const phaseLabel =
      phase === 'open'
        ? 'HANGAR OPEN · DOOR ACTIVE'
        : phase === 'charging'
          ? 'POWER CELLS CHARGING'
          : phase === 'reset'
            ? 'POWER CYCLE RESET'
            : 'AWAITING VERIFIED SCHEDULE';

    const clockLabel =
      phase === 'open'
        ? 'WINDOW CLOSES IN'
        : phase === 'charging'
          ? 'NEXT OPENING IN'
          : phase === 'reset'
            ? 'CHARGING BEGINS IN'
            : 'SCHEDULE STATUS';

    const { mainMs, lightMs } = this.liveRemainingMs();
    const targetEpoch = phase === 'open' || phase === 'reset' ? timing?.closes_ms ?? timing?.event_ms : timing?.next_open_ms ?? timing?.event_ms;
    const targetLocal = known ? fmtLocalTarget(targetEpoch) : '';
    const targetVerb = phase === 'open' ? 'Closes around' : phase === 'charging' ? 'Opens around' : 'Changes around';

    const wallSummary =
      phase === 'open'
        ? `${greenCount} / 5 CELLS ONLINE`
        : phase === 'charging'
          ? `${greenCount} / 5 ONLINE · ${redCount} CHARGING`
          : phase === 'reset'
            ? 'ALL 5 CELLS OFFLINE'
            : '-- / 5 LIGHTS';

    const boards = this.state?.boards;
    const counts = Array.isArray(boards?.counts) && boards.counts.length === 7 ? boards.counts : [0, 0, 0, 0, 0, 0, 0];
    const bReady = Boolean(boards?.ready);
    const pending = Boolean(boards?.pending);
    const completeSets = boards?.complete_sets ?? (bReady ? Math.min(...counts) : 0);
    const minCount = bReady ? Math.min(...counts) : 0;

    const rawShips = this.state?.exec_ships && this.state.exec_ships.length > 0 ? this.state.exec_ships : DEFAULT_EXEC_SHIPS.map((s) => ({ ...s, owned: false, quantity: 0 }));
    const ownedCount = rawShips.filter((s) => Boolean(s.owned)).length;
    const neededCount = rawShips.length - ownedCount;
    const visibleShips = rawShips.filter((s) => {
      if (this.shipFilter === 'owned') return Boolean(s.owned);
      if (this.shipFilter === 'needed') return !s.owned;
      return true;
    });

    shell.innerHTML = `
      <div class="ss-card ss-eh-hero">
        <div class="ss-eh-hero-top">
          <div>
            <div class="ss-srv-eyebrow">PYAM-EXHANG-0-1 · CONTESTED ZONE FLIGHT PLAN</div>
            <div class="ss-eh-title-row">
              <span class="ss-eh-phase-badge is-${esc(phase)}">${esc(phaseLabel)}</span>
              <span class="ss-srv-pill ${synced ? 'is-ok' : 'is-amber'}">${synced ? 'COMMUNITY SYNCED' : 'ESTIMATE · UNVERIFIED'}</span>
              ${timing?.patch ? `<span class="ss-srv-pill is-region">Patch ${esc(timing.patch)}</span>` : ''}
            </div>
          </div>
          <div class="ss-eh-hero-actions">
            <button type="button" class="ss-btn ss-btn-default" data-eh-action="refresh_timing" ${timing?.fetching ? 'disabled' : ''}>
              ${timing?.fetching ? 'Checking…' : 'Refresh Timing'}
            </button>
            <button type="button" class="ss-btn ss-btn-accent" data-eh-action="open_hud">Open Hangars HUD</button>
          </div>
        </div>

        <div class="ss-eh-hero-grid">
          <div class="ss-eh-wall-card">
            <div class="ss-eh-wall-label">IN-GAME BULKHEAD LIGHT ARRAY</div>
            <div class="ss-eh-wall-housing is-${esc(phase)}" aria-label="PYAM bulkhead indicator lights">
              <div class="ss-eh-rects-row">
                ${lights
                  .map(
                    (color, idx) => `
                  <div class="ss-eh-rect-slot">
                    <div class="ss-eh-rect is-${esc(color)} ${synced ? 'is-synced' : 'is-unsynced'}"></div>
                    <span class="ss-eh-rect-num">0${idx + 1}</span>
                  </div>`,
                  )
                  .join('')}
              </div>
              <div class="ss-eh-bulkhead-line is-${esc(phase)}"></div>
            </div>
            <div class="ss-eh-wall-foot">
              <strong>${esc(wallSummary)}</strong>
              <span id="ss-eh-light-clock" class="ss-muted-text">${known ? `Next light change in ${fmtDuration(lightMs, false)}` : 'Awaiting schedule'}</span>
            </div>
          </div>

          <div class="ss-eh-clock-card">
            <div class="ss-eh-clock-label">${esc(clockLabel)}</div>
            <div id="ss-eh-main-clock" class="ss-eh-main-clock is-${esc(phase)}">${known ? fmtDuration(mainMs, true) : '--:--:--'}</div>
            <div class="ss-eh-clock-meta">
              ${targetLocal ? `<span class="ss-srv-pill">${esc(targetVerb)} <strong>${esc(targetLocal)}</strong> local</span>` : ''}
              ${timing?.source_modified ? `<span class="ss-muted-text">Updated ${esc(timing.source_modified)}</span>` : ''}
            </div>
            <div class="ss-eh-cycle-strip">
              <div class="ss-eh-cycle-step ${phase === 'open' ? 'is-active is-open' : ''}">
                <strong>OPEN</strong>
                <span>60m window</span>
              </div>
              <div class="ss-eh-cycle-step ${phase === 'reset' ? 'is-active is-reset' : ''}">
                <strong>RESET</strong>
                <span>5m vent</span>
              </div>
              <div class="ss-eh-cycle-step ${phase === 'charging' ? 'is-active is-charging' : ''}">
                <strong>CHARGING</strong>
                <span>120m cycle</span>
              </div>
            </div>
            <div class="ss-muted-text">${esc(timing?.reason || 'Community timing schedule; unannounced shard resets can shift windows.')}</div>
          </div>
        </div>
      </div>

      <div class="ss-card ss-eh-section">
        <div class="ss-eh-sec-head">
          <div>
            <h2 class="ss-section-heading">COMP-BOARD INVENTORY (DCHS-01 – DCHS-07)</h2>
            <div class="ss-muted-text">
              ${boards?.auto_synced
                ? 'Live counts synced from Knick-Knacks storage — adjust manually below if you stash or spend boards in-game.'
                : 'Track DCHS-01 through DCHS-07 spare boards across Pyro Contested Zones.'}
            </div>
          </div>
          <div class="ss-eh-board-summary">
            <span class="ss-srv-pill ${completeSets > 0 ? 'is-ok' : 'is-amber'}">${completeSets} ${completeSets === 1 ? 'Full Set' : 'Full Sets'} Ready</span>
            <button type="button" class="ss-btn ss-btn-default" data-eh-board-op="add_set" ${!bReady || pending ? 'disabled' : ''}>+1 Full Set</button>
            <button type="button" class="ss-btn ss-btn-default" data-eh-board-op="use_set" ${!bReady || pending || completeSets < 1 ? 'disabled' : ''}>Consume 1 Set</button>
            ${boards?.can_undo ? `<button type="button" class="ss-btn ss-btn-default" data-eh-board-op="undo_set" ${!bReady || pending ? 'disabled' : ''}>Undo Use</button>` : ''}
          </div>
        </div>

        <div class="ss-eh-cz-strip">
          ${CZ_STATIONS.map((st) => {
            const missingHere = st.boards.filter((i) => !bReady || counts[i] <= minCount).length;
            const readyHere = bReady && st.boards.every((i) => counts[i] > 0);
            return `
              <div class="ss-eh-cz-card ${readyHere ? 'is-ready' : ''}">
                <div class="ss-eh-cz-title">
                  <strong>${esc(st.station)}</strong>
                  <span class="ss-srv-pill ${readyHere ? 'is-ok' : 'is-warn'}">${readyHere ? 'All Owned' : `${missingHere} Needed`}</span>
                </div>
                <div class="ss-eh-cz-chips">
                  ${st.boards
                    .map(
                      (i) => `
                    <span class="ss-eh-board-mini ${counts[i] > 0 ? 'is-have' : 'is-miss'}">0${i + 1}: ${bReady ? `${counts[i]}×` : '—'}</span>`,
                    )
                    .join('')}
                </div>
              </div>`;
          }).join('')}
        </div>

        <div class="ss-eh-boards-grid">
          ${COMPBOARD_META.map((meta, i) => {
            const cnt = bReady ? counts[i] : 0;
            const bottleneck = bReady && cnt === minCount;
            return `
              <div class="ss-eh-board-row ${cnt > 0 ? 'is-owned' : 'is-empty'} ${bottleneck ? 'is-bottleneck' : ''}">
                <div class="ss-eh-board-info">
                  <div class="ss-eh-board-code-row">
                    <strong>${esc(meta.code)}</strong>
                    ${bottleneck ? `<span class="ss-srv-pill is-amber">${cnt === 0 ? 'Missing for Set' : 'Set Bottleneck'}</span>` : ''}
                  </div>
                  <span class="ss-muted-text">${esc(meta.location)}</span>
                </div>
                <div class="ss-eh-board-controls">
                  <button type="button" class="ss-btn ss-btn-default ss-eh-step-btn" data-eh-board-op="adjust" data-eh-index="${i}" data-eh-delta="-1" ${!bReady || pending || cnt <= 0 ? 'disabled' : ''}>−</button>
                  <span class="ss-eh-count-pill ${cnt > 0 ? 'is-green' : ''}">${bReady ? `${cnt}×` : '—'}</span>
                  <button type="button" class="ss-btn ss-btn-default ss-eh-step-btn" data-eh-board-op="adjust" data-eh-index="${i}" data-eh-delta="1" ${!bReady || pending ? 'disabled' : ''}>+</button>
                </div>
              </div>`;
          }).join('')}
        </div>
        ${boards?.note ? `<div class="ss-muted-text">${esc(boards.note)}</div>` : ''}
      </div>

      <div class="ss-card ss-eh-section">
        <div class="ss-eh-sec-head">
          <div>
            <h2 class="ss-section-heading">EXECUTIVE HANGAR REWARD SHIPS</h2>
            <div class="ss-muted-text">Auto-detected from your Star Citizen LTP fleet. Click any ship to inspect hardpoints &amp; specs in Finder.</div>
          </div>
          <div class="ss-eh-ships-right">
            <div class="ss-mode-tabs" role="tablist" aria-label="Filter reward ships">
              <button type="button" class="ss-tab ${this.shipFilter === 'all' ? 'is-active' : ''}" data-eh-ship-filter="all">All (${rawShips.length})</button>
              <button type="button" class="ss-tab ${this.shipFilter === 'needed' ? 'is-active' : ''}" data-eh-ship-filter="needed">Needed (${neededCount})</button>
              <button type="button" class="ss-tab ${this.shipFilter === 'owned' ? 'is-active' : ''}" data-eh-ship-filter="owned">Collected (${ownedCount})</button>
            </div>
            <span class="ss-srv-pill ${ownedCount === rawShips.length ? 'is-ok' : 'is-region'}">${ownedCount} / ${rawShips.length} Collected</span>
          </div>
        </div>

        <div class="ss-eh-progress-track">
          <div class="ss-eh-progress-fill" style="width: ${rawShips.length > 0 ? Math.round((ownedCount / rawShips.length) * 100) : 0}%"></div>
        </div>

        <div class="ss-eh-ships-grid">
          ${visibleShips
            .map(
              (s) => `
            <button type="button" class="ss-eh-ship-card ${s.owned ? 'is-owned' : ''}" data-eh-find-ship="${esc(s.name)}">
              <div class="ss-eh-ship-top">
                <strong class="ss-eh-ship-name">${esc(s.name)}</strong>
                <span class="ss-srv-pill ${s.owned ? 'is-ok' : ''}">${s.owned ? ((s.quantity ?? 1) > 1 ? `✓ ${s.quantity}×` : '✓ Collected') : 'Needed'}</span>
              </div>
              <div class="ss-eh-ship-meta">
                <span class="ss-muted-text">${esc(s.role)}</span>
                <span class="ss-eh-inspect-link">Inspect in Finder →</span>
              </div>
            </button>`,
            )
            .join('')}
        </div>
      </div>
    `;
  }
}
