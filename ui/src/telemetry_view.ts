import {
  DesktopBridge,
  TelemetryBucketRow,
  TelemetryCrashEntry,
  GameTelemetrySnapshot,
  TelemetryPoint,
  TelemetryPreferences,
  TelemetrySnapshotEntry,
  TelemetryState,
} from './bridge';

export interface TelemetryViewCallbacks {
  onNotice?: (message: string) => void;
}

type MatrixTab = 'locations' | 'activities' | 'ships' | 'snapshots';
type MatrixScope = 'all' | 'session';
type SortKey = 'samples' | 'avg_fps' | 'avg_1pct_fps' | 'avg_cpu_pct' | 'avg_gpu_pct' | 'avg_vram_mb' | 'avg_ram_mb' | 'avg_rtt_ms';

interface ChannelDef {
  key: 'fps' | 'gpu' | 'cpu' | 'vram_pct' | 'ram_pct' | 'rtt';
  label: string;
  color: string;
  unit: string;
  maxFixed?: number;
}

const CHANNELS: ChannelDef[] = [
  { key: 'fps', label: 'FPS', color: '#62ccff', unit: '' },
  { key: 'gpu', label: 'GPU %', color: '#2de17a', unit: '%', maxFixed: 100 },
  { key: 'cpu', label: 'CPU %', color: '#c19dff', unit: '%', maxFixed: 100 },
  { key: 'vram_pct', label: 'VRAM %', color: '#ffb05a', unit: '%', maxFixed: 100 },
  { key: 'ram_pct', label: 'RAM %', color: '#68a6ff', unit: '%', maxFixed: 100 },
  { key: 'rtt', label: 'Net RTT', color: '#ff6e91', unit: 'ms' },
];

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fmtNum(val: number | null | undefined, digits = 0, suffix = ''): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--';
  return `${val.toFixed(digits)}${suffix}`;
}

function fmtGb(mb: number | null | undefined): string {
  if (mb === null || mb === undefined || !Number.isFinite(mb) || mb <= 0) return '--';
  return `${(mb / 1024).toFixed(1)} GB`;
}

function fmtDuration(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const r = s % 60;
  if (m < 60) return `${m}m ${r}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

function fmtTime(ts: number): string {
  if (!ts) return '--:--';
  const d = new Date(ts * 1000);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function bottleneckClass(bn: string | undefined): string {
  const v = (bn || '').toLowerCase();
  if (v.includes('gpu')) return 'is-gpu';
  if (v.includes('cpu')) return 'is-cpu';
  if (v.includes('vram') || v.includes('ram')) return 'is-mem';
  if (v.includes('idle')) return 'is-idle';
  return 'is-bal';
}

function gaugeArcSvg(pct: number | null | undefined, color: string, labelText: string, subText: string): string {
  const clamped = pct === null || pct === undefined || !Number.isFinite(pct)
    ? 0
    : Math.max(0, Math.min(100, pct));
  const r = 34;
  const cx = 44;
  const cy = 44;
  const startAngle = 135;
  const sweep = 270;
  const circ = 2 * Math.PI * r;
  const arcLen = circ * (sweep / 360);
  const fillLen = arcLen * (clamped / 100);
  return `
    <svg class="ss-telem-arc" viewBox="0 0 88 78" aria-hidden="true">
      <defs>
        <filter id="ss-glow-${esc(color.replace(/[^a-z0-9]/gi, ''))}" x="-25%" y="-25%" width="150%" height="150%">
          <feGaussianBlur stdDeviation="2.2" result="blur"/>
          <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
        </filter>
      </defs>
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="rgba(148,176,204,0.14)"
              stroke-width="7" stroke-linecap="round"
              stroke-dasharray="${arcLen.toFixed(2)} ${circ.toFixed(2)}"
              transform="rotate(${startAngle} ${cx} ${cy})" />
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${color}"
              stroke-width="7" stroke-linecap="round"
              stroke-dasharray="${fillLen.toFixed(2)} ${circ.toFixed(2)}"
              transform="rotate(${startAngle} ${cx} ${cy})"
              style="transition: stroke-dasharray 0.35s ease; filter: drop-shadow(0 0 5px ${color}66);" />
      <text x="${cx}" y="${cy + 1}" text-anchor="middle" class="ss-telem-arc-val">${esc(labelText)}</text>
      <text x="${cx}" y="${cy + 15}" text-anchor="middle" class="ss-telem-arc-sub">${esc(subText)}</text>
    </svg>
  `;
}

export class TelemetryViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: TelemetryViewCallbacks;

  private state: TelemetryState | null = null;
  private gameState: GameTelemetrySnapshot | null = null;
  private matrixTab: MatrixTab = 'locations';
  private matrixScope: MatrixScope = 'all';
  private sortKey: SortKey = 'samples';
  private sortDesc = true;
  private activeChannels = new Set<ChannelDef['key']>(['fps', 'gpu', 'cpu', 'vram_pct']);
  private hoverIdx: number | null = null;
  private compareA = '';
  private compareB = '';
  private resetConfirmUntil = 0;
  private clearCrashesConfirmUntil = 0;
  private localPrefs: TelemetryPreferences | null = null;

  private deckHeaderEl!: HTMLElement;
  private controlsBarEl!: HTMLElement;
  private permissionBannerEl!: HTMLElement;
  private gaugeGridEl!: HTMLElement;
  private scopeBodyEl!: HTMLElement;
  private channelBarEl!: HTMLElement;
  private scopeTooltipEl!: HTMLElement;
  private crashListEl!: HTMLElement;
  private crashBadgeEl!: HTMLElement;
  private comparatorBodyEl!: HTMLElement;
  private matrixBodyEl!: HTMLElement;
  private snapshotInputEl!: HTMLInputElement;
  private statusNoteEl!: HTMLElement;

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: TelemetryViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderSkeleton();
  }

  private getPrefs(): { show_hud_fps: boolean; show_hud_net_rtt: boolean; visible_cards: Record<string, boolean> } {
    const p = this.localPrefs ?? this.state?.preferences ?? {};
    const vc = p.visible_cards ?? {};
    return {
      show_hud_fps: p.show_hud_fps ?? true,
      show_hud_net_rtt: p.show_hud_net_rtt ?? true,
      visible_cards: {
        fps: vc.fps ?? true,
        gpu: vc.gpu ?? true,
        vram: vc.vram ?? true,
        cpu: vc.cpu ?? true,
        ram: vc.ram ?? true,
        net_io: vc.net_io ?? true,
      },
    };
  }

  private renderSkeleton(): void {
    this.root.innerHTML = `
      <div class="ss-telem-deck">
        <nav class="ss-telem-page-tabs" role="tablist" aria-label="Telemetry sections">
          <button type="button" class="ss-telem-page-tab is-active" data-telem-page="hardware" role="tab" aria-selected="true">Hardware Monitor</button>
          <button type="button" class="ss-telem-page-tab" data-telem-page="game" role="tab" aria-selected="false">Game Telemetry</button>
          <button type="button" class="ss-telem-page-tab" data-telem-page="changes" role="tab" aria-selected="false">Changes &amp; Results</button>
        </nav>
        <div class="ss-telem-page" data-telem-page-content="hardware" role="tabpanel">
        <div class="ss-telem-scanline" aria-hidden="true"></div>

        <!-- Hardware Monitor Header -->
        <section id="ss-telem-header" class="ss-telem-hero"></section>

        <!-- Sensor Visibility & Status HUD Controls -->
        <section id="ss-telem-controls" class="ss-telem-controls"></section>

        <!-- Automatic Permission / Sensor Health Strip -->
        <section id="ss-telem-perm-banner" class="ss-telem-perm" hidden></section>

        <!-- 6 MFD Radial Gauges -->
        <section id="ss-telem-gauges" class="ss-telem-gauges"></section>

        <!-- Multi-Channel Oscilloscope -->
        <section class="ss-telem-panel ss-telem-scope-panel">
          <div class="ss-telem-panel-head">
            <div>
              <div class="ss-telem-kicker">LIVE SIGNAL OSCILLOSCOPE // 5-MIN FLIGHT RECORDER</div>
              <h3 class="ss-telem-panel-title">Frame Drive &amp; Hardware Monitor</h3>
            </div>
            <div id="ss-telem-channel-bar" class="ss-telem-channels"></div>
          </div>
          <div class="ss-telem-scope-wrap">
            <div id="ss-telem-scope-body" class="ss-telem-scope-svg-host"></div>
            <div id="ss-telem-scope-tooltip" class="ss-telem-scope-tip" hidden></div>
          </div>
        </section>

        <!-- Star Citizen Crash Log & Plain-Language Diagnostics -->
        <section class="ss-telem-panel ss-telem-crash-panel">
          <div class="ss-telem-panel-head">
            <div>
              <div class="ss-telem-kicker">FAULT RECORDER // PLAIN-LANGUAGE CRASH DIAGNOSIS</div>
              <h3 class="ss-telem-panel-title">
                Star Citizen Crash Log
                <span id="ss-telem-crash-badge" class="ss-telem-mini-pill">0 RECORDED</span>
              </h3>
            </div>
            <div class="ss-telem-actions-bar">
              <button id="ss-telem-rescan-crashes-btn" type="button" class="ss-btn">Rescan Crash Logs</button>
              <button id="ss-telem-clear-crashes-btn" type="button" class="ss-btn ss-btn-danger">Clear Crash Log</button>
            </div>
          </div>
          <div id="ss-telem-crash-list" class="ss-telem-crash-list"></div>
        </section>

        <!-- Side-by-Side A vs B Sector / Activity Comparator -->
        <section class="ss-telem-panel">
          <div class="ss-telem-panel-head">
            <div>
              <div class="ss-telem-kicker">DIFFERENTIAL DIAGNOSTICS</div>
              <h3 class="ss-telem-panel-title">Sector &amp; Activity A vs B Comparator</h3>
            </div>
            <span class="ss-telem-muted">Compare FPS, thermals, and memory pressure between any two areas or flight modes</span>
          </div>
          <div id="ss-telem-comparator-body"></div>
        </section>

        <!-- Comparison Matrix & Pinned Benchmark Snapshots -->
        <section class="ss-telem-panel ss-telem-matrix-panel">
          <div class="ss-telem-panel-head ss-telem-matrix-head">
            <div>
              <div class="ss-telem-kicker">TELEMETRY ARCHIVE // PERFORMANCE MATRIX</div>
              <h3 class="ss-telem-panel-title">Area, Activity &amp; Ship Breakdown</h3>
            </div>
            <div class="ss-telem-toolbar">
              <div class="ss-telem-seg" role="tablist">
                <button type="button" class="ss-telem-seg-btn is-active" data-matrix-tab="locations">By Location</button>
                <button type="button" class="ss-telem-seg-btn" data-matrix-tab="activities">By Activity</button>
                <button type="button" class="ss-telem-seg-btn" data-matrix-tab="ships">By Ship</button>
                <button type="button" class="ss-telem-seg-btn" data-matrix-tab="snapshots">Snapshots</button>
              </div>
              <div class="ss-telem-seg">
                <button type="button" class="ss-telem-seg-btn is-active" data-matrix-scope="all">All-Time</button>
                <button type="button" class="ss-telem-seg-btn" data-matrix-scope="session">This Session</button>
              </div>
            </div>
          </div>

          <div class="ss-telem-actions-bar">
            <input id="ss-telem-snap-label" type="text" class="ss-input ss-telem-snap-input" maxlength="80"
                   placeholder="Snapshot label (e.g. Orison Volumetric High)" />
            <button id="ss-telem-pin-btn" type="button" class="ss-btn ss-btn-accent">Pin Current Snapshot</button>
            <button id="ss-telem-export-btn" type="button" class="ss-btn">Export CSV…</button>
            <button id="ss-telem-reset-btn" type="button" class="ss-btn ss-btn-danger">Reset Stats</button>
            <span id="ss-telem-action-note" class="ss-telem-action-note"></span>
          </div>

          <div id="ss-telem-matrix-body" class="ss-telem-matrix-body"></div>
        </section>
        </div>
        <div class="ss-telem-page" data-telem-page-content="game" role="tabpanel" hidden>
          <section id="ss-telem-game-state" class="ss-telem-panel" aria-label="Live Star Citizen game state"></section>
        </div>
        <div class="ss-telem-page" data-telem-page-content="changes" role="tabpanel" hidden>
          <section class="ss-telem-panel">
            <div class="ss-telem-panel-head"><div><div class="ss-telem-kicker">CONFIGURATION JOURNAL</div><h3 class="ss-telem-panel-title">Log a Game Change</h3></div></div>
            <div class="ss-telem-change-form">
              <label>Setting<select id="ss-telem-change-setting" class="ss-select"><option>Graphics renderer</option><option>Graphics preset</option><option>Resolution</option><option>Upscaling</option><option>Driver</option><option>Game patch</option><option>Other</option></select></label>
              <label>Before<input id="ss-telem-change-before" class="ss-input" maxlength="80" placeholder="Vulkan" /></label>
              <label>After<input id="ss-telem-change-after" class="ss-input" maxlength="80" placeholder="DirectX 11" /></label>
              <label class="ss-telem-change-note-field">Note<input id="ss-telem-change-note" class="ss-input" maxlength="240" placeholder="Optional context" /></label>
              <button id="ss-telem-log-change-btn" type="button" class="ss-btn ss-btn-accent">Log Change</button>
            </div>
            <p class="ss-telem-change-caveat">Results show observed performance and crash counts for each period. They cannot prove a setting caused the difference; patch, driver, location and play conditions can also affect results.</p>
          </section>
          <section class="ss-telem-panel"><div class="ss-telem-panel-head"><div><div class="ss-telem-kicker">OBSERVATION WINDOWS</div><h3 class="ss-telem-panel-title">Performance &amp; Crash Comparison</h3></div></div><div id="ss-telem-change-results"></div></section>
          <section class="ss-telem-panel"><div class="ss-telem-panel-head"><div><div class="ss-telem-kicker">LOCAL HISTORY</div><h3 class="ss-telem-panel-title">Logged Changes</h3></div></div><div id="ss-telem-change-list" class="ss-telem-change-list"></div></section>
        </div>
      </div>
    `;

    this.deckHeaderEl = this.root.querySelector('#ss-telem-header')!;
    this.controlsBarEl = this.root.querySelector('#ss-telem-controls')!;
    this.permissionBannerEl = this.root.querySelector('#ss-telem-perm-banner')!;
    this.gaugeGridEl = this.root.querySelector('#ss-telem-gauges')!;
    this.scopeBodyEl = this.root.querySelector('#ss-telem-scope-body')!;
    this.channelBarEl = this.root.querySelector('#ss-telem-channel-bar')!;
    this.scopeTooltipEl = this.root.querySelector('#ss-telem-scope-tooltip')!;
    this.crashBadgeEl = this.root.querySelector('#ss-telem-crash-badge')!;
    this.crashListEl = this.root.querySelector('#ss-telem-crash-list')!;
    this.comparatorBodyEl = this.root.querySelector('#ss-telem-comparator-body')!;
    this.matrixBodyEl = this.root.querySelector('#ss-telem-matrix-body')!;
    this.snapshotInputEl = this.root.querySelector('#ss-telem-snap-label')!;
    this.statusNoteEl = this.root.querySelector('#ss-telem-action-note')!;

    this.renderChannelButtons();
    this.renderControls();

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      const pageBtn = target.closest<HTMLButtonElement>('[data-telem-page]');
      if (pageBtn) {
        const page = pageBtn.dataset.telemPage;
        this.root.querySelectorAll<HTMLButtonElement>('[data-telem-page]').forEach((button) => {
          const active = button === pageBtn;
          button.classList.toggle('is-active', active);
          button.setAttribute('aria-selected', String(active));
        });
        this.root.querySelectorAll<HTMLElement>('[data-telem-page-content]').forEach((panel) => {
          panel.hidden = panel.dataset.telemPageContent !== page;
        });
        return;
      }
      if (target.closest('#ss-telem-log-change-btn')) {
        const setting = this.root.querySelector<HTMLSelectElement>('#ss-telem-change-setting')?.value || '';
        const before = this.root.querySelector<HTMLInputElement>('#ss-telem-change-before')?.value.trim() || '';
        const after = this.root.querySelector<HTMLInputElement>('#ss-telem-change-after')?.value.trim() || '';
        const note = this.root.querySelector<HTMLInputElement>('#ss-telem-change-note')?.value.trim() || '';
        if (!after) { this.callbacks.onNotice?.('Enter the new setting value before logging the change.'); return; }
        void this.send({ action: 'telemetry_log_change', setting, before, after, note }, 'Logging change and starting a new measurement period…');
        return;
      }

      const tabBtn = target.closest<HTMLButtonElement>('[data-matrix-tab]');
      if (tabBtn) {
        this.matrixTab = tabBtn.dataset.matrixTab as MatrixTab;
        this.root.querySelectorAll('[data-matrix-tab]').forEach((b) =>
          b.classList.toggle('is-active', b === tabBtn),
        );
        this.renderMatrix();
        return;
      }

      const scopeBtn = target.closest<HTMLButtonElement>('[data-matrix-scope]');
      if (scopeBtn) {
        this.matrixScope = scopeBtn.dataset.matrixScope as MatrixScope;
        this.root.querySelectorAll('[data-matrix-scope]').forEach((b) =>
          b.classList.toggle('is-active', b === scopeBtn),
        );
        this.renderComparator();
        this.renderMatrix();
        return;
      }

      const chanBtn = target.closest<HTMLButtonElement>('[data-channel]');
      if (chanBtn) {
        const key = chanBtn.dataset.channel as ChannelDef['key'];
        if (this.activeChannels.has(key)) {
          if (this.activeChannels.size > 1) this.activeChannels.delete(key);
        } else {
          this.activeChannels.add(key);
        }
        this.renderChannelButtons();
        this.renderOscilloscope();
        return;
      }

      const sortTh = target.closest<HTMLElement>('[data-sort-key]');
      if (sortTh) {
        const key = sortTh.dataset.sortKey as SortKey;
        if (this.sortKey === key) this.sortDesc = !this.sortDesc;
        else {
          this.sortKey = key;
          this.sortDesc = true;
        }
        this.renderMatrix();
        return;
      }

      if (target.closest('#ss-telem-setup-auto-btn')) {
        void this.send({ action: 'telemetry_setup_auto' }, 'Requesting one-time automatic FPS & Network setup…');
        return;
      }
      if (target.closest('#ss-telem-start-session-btn')) {
        void this.send({ action: 'telemetry_start_session' }, 'Starting FPS & Network telemetry helper…');
        return;
      }
      if (target.closest('#ss-telem-stop-helper-btn')) {
        void this.send({ action: 'telemetry_stop_helper' }, 'Stopping FPS & Net RTT helper for this session…');
        return;
      }
      const prefBtn = target.closest<HTMLButtonElement>('[data-pref-key]');
      if (prefBtn) {
        const key = prefBtn.dataset.prefKey!;
        const prefs = this.getPrefs();
        let nextVal = true;
        if (key === 'show_hud_fps') nextVal = !prefs.show_hud_fps;
        else if (key === 'show_hud_net_rtt') nextVal = !prefs.show_hud_net_rtt;
        else if (key.startsWith('card_')) {
          const card = key.slice(5);
          nextVal = !(prefs.visible_cards[card] ?? true);
          prefs.visible_cards[card] = nextVal;
          if (card === 'net_io' && !nextVal) this.activeChannels.delete('rtt');
          else if (card === 'net_io' && nextVal) this.activeChannels.add('rtt');
          if (card === 'fps' && !nextVal) this.activeChannels.delete('fps');
        }
        if (key === 'show_hud_fps') prefs.show_hud_fps = nextVal;
        if (key === 'show_hud_net_rtt') prefs.show_hud_net_rtt = nextVal;
        this.localPrefs = prefs;
        this.renderHeader();
        this.renderControls();
        this.renderChannelButtons();
        this.renderGauges();
        this.renderOscilloscope();
        this.renderMatrix();
        void this.send({ action: 'telemetry_set_pref', key, value: nextVal });
        return;
      }
      if (target.closest('#ss-telem-rescan-crashes-btn')) {
        void this.send({ action: 'telemetry_rescan_crashes' }, 'Scanning Star Citizen crash logs…');
        return;
      }
      if (target.closest('#ss-telem-clear-crashes-btn')) {
        const nowMs = Date.now();
        const btn = this.root.querySelector<HTMLButtonElement>('#ss-telem-clear-crashes-btn')!;
        if (nowMs > this.clearCrashesConfirmUntil) {
          this.clearCrashesConfirmUntil = nowMs + 4000;
          btn.textContent = 'Confirm Clear?';
          btn.classList.add('is-armed');
          window.setTimeout(() => {
            if (Date.now() > this.clearCrashesConfirmUntil && btn) {
              btn.textContent = 'Clear Crash Log';
              btn.classList.remove('is-armed');
            }
          }, 4100);
          return;
        }
        this.clearCrashesConfirmUntil = 0;
        btn.textContent = 'Clear Crash Log';
        btn.classList.remove('is-armed');
        void this.send({ action: 'telemetry_clear_crashes' }, 'Crash log cleared.');
        return;
      }
      if (target.closest('#ss-telem-pin-btn')) {
        const label = this.snapshotInputEl.value.trim();
        this.snapshotInputEl.value = '';
        void this.send({ action: 'telemetry_snapshot', label }, 'Benchmark snapshot pinned.');
        return;
      }
      if (target.closest('#ss-telem-export-btn')) {
        void this.send({ action: 'telemetry_export' }, 'Opening export dialog…');
        return;
      }
      if (target.closest('#ss-telem-reset-btn')) {
        const nowMs = Date.now();
        const btn = this.root.querySelector<HTMLButtonElement>('#ss-telem-reset-btn')!;
        if (nowMs > this.resetConfirmUntil) {
          this.resetConfirmUntil = nowMs + 4000;
          btn.textContent = 'Confirm Reset?';
          btn.classList.add('is-armed');
          window.setTimeout(() => {
            if (Date.now() > this.resetConfirmUntil && btn) {
              btn.textContent = 'Reset Stats';
              btn.classList.remove('is-armed');
            }
          }, 4100);
          return;
        }
        this.resetConfirmUntil = 0;
        btn.textContent = 'Reset Stats';
        btn.classList.remove('is-armed');
        void this.send({ action: 'telemetry_reset' }, 'Telemetry archive cleared.');
      }
    });

    this.root.addEventListener('change', (ev) => {
      const target = ev.target as HTMLSelectElement | null;
      if (!target) return;
      if (target.id === 'ss-telem-cmp-a') {
        this.compareA = target.value;
        this.renderComparator(true);
      } else if (target.id === 'ss-telem-cmp-b') {
        this.compareB = target.value;
        this.renderComparator(true);
      }
    });

    this.scopeBodyEl.addEventListener('mousemove', (ev) => {
      const pts = this.state?.timeline ?? [];
      if (pts.length < 2) return;
      const rect = this.scopeBodyEl.getBoundingClientRect();
      const relX = Math.max(0, Math.min(1, (ev.clientX - rect.left) / Math.max(1, rect.width)));
      const idx = Math.round(relX * (pts.length - 1));
      if (idx !== this.hoverIdx) {
        this.hoverIdx = idx;
        this.renderScopeTooltip(pts[idx], relX);
      }
    });
    this.scopeBodyEl.addEventListener('mouseleave', () => {
      this.hoverIdx = null;
      this.scopeTooltipEl.hidden = true;
    });
  }

  private async send(cmd: Parameters<DesktopBridge['sendCommand']>[0], notice?: string): Promise<void> {
    if (notice) {
      this.statusNoteEl.textContent = notice;
      this.callbacks.onNotice?.(notice);
    }
    try {
      await this.bridge.sendCommand(cmd);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      this.statusNoteEl.textContent = msg;
    }
  }

  public updateFromTelemetryState(telemetry: TelemetryState | undefined, gameState?: GameTelemetrySnapshot): void {
    this.gameState = gameState ?? null;
    this.renderGameState();
    if (!telemetry || typeof telemetry !== 'object') return;
    this.state = telemetry;
    if (telemetry.preferences) {
      this.localPrefs = null;
    }
    this.renderHeader();
    this.renderControls();
    this.renderPermissionBanner();
    this.renderGauges();
    this.renderOscilloscope();
    this.renderCrashLog();
    this.renderChangeJournal();
    this.renderComparator();
    this.renderMatrix();
    if (telemetry.sources?.action_note) {
      this.statusNoteEl.textContent = telemetry.sources.action_note;
    }
  }

  private renderChangeJournal(): void {
    const resultHost = this.root.querySelector<HTMLElement>('#ss-telem-change-results');
    const listHost = this.root.querySelector<HTMLElement>('#ss-telem-change-list');
    if (!resultHost || !listHost) return;
    const comparison = this.state?.comparison;
    const configs = comparison?.configurations ?? [];
    const changes = comparison?.changes ?? [];
    const metric = (v: number | null | undefined, suffix = '') => v == null || !Number.isFinite(v) ? '—' : `${v.toFixed(1)}${suffix}`;
    resultHost.innerHTML = configs.length ? `<div class="ss-telem-config-grid">${configs.map((c) => `
      <article class="ss-telem-config-card ${c.active ? 'is-active' : ''}">
        <div class="ss-telem-config-name">${esc(c.label)}${c.active ? ' <span>ACTIVE</span>' : ''}</div>
        <div class="ss-telem-config-meta">${fmtDuration(c.duration_s || 0)} observed · ${esc(c.samples || 0)} samples${c.patch ? ` · Patch ${esc(c.patch)}` : ''}</div>
        <div class="ss-telem-config-metrics">
          <div><span>Avg FPS</span><strong>${metric(c.avg_fps)}</strong></div><div><span>Avg 1% low</span><strong>${metric(c.avg_1pct_fps)}</strong></div>
          <div><span>Avg frame time</span><strong>${metric(c.avg_frametime_ms, ' ms')}</strong></div><div><span>Avg RTT</span><strong>${metric(c.avg_rtt_ms, ' ms')}</strong></div>
          <div><span>Crashes recorded</span><strong>${esc(c.crashes ?? 0)}</strong></div><div><span>Crash rate</span><strong>${c.crashes_per_hour == null ? 'Needs 1h exposure' : metric(c.crashes_per_hour, ' / h')}</strong></div>
        </div>
      </article>`).join('')}</div>` : '<div class="ss-telem-empty">Performance periods begin when you launch the game. Log a change to start a new period; later sessions build the comparison.</div>';
    listHost.innerHTML = changes.length ? changes.map((c) => `<article class="ss-telem-change-row"><time>${esc(new Date(c.at * 1000).toLocaleString())}</time><strong>${esc(c.setting)}:</strong><span>${esc(c.before || 'Unknown')} → ${esc(c.after)}</span>${c.patch ? `<span>Patch ${esc(c.patch)}</span>` : ''}${c.note ? `<p>${esc(c.note)}</p>` : ''}</article>`).join('') : '<div class="ss-telem-empty">No changes logged yet. Record renderer, graphics, resolution, driver or patch changes here.</div>';
  }

  private renderGameState(): void {
    const host = this.root.querySelector<HTMLElement>('#ss-telem-game-state');
    if (!host) return;
    const telemetry = this.gameState;
    if (!telemetry?.connected) {
      host.innerHTML = `
        <div class="ss-telem-panel-head">
          <div><div class="ss-telem-kicker">GAME TELEMETRY // CURRENT SESSION</div><h3 class="ss-telem-panel-title">Player &amp; Vehicle State</h3></div>
          <span class="ss-telem-mini-pill">Not connected</span>
        </div>
        <div class="ss-telem-empty">Connect Star Citizen Game Telemetry in SynthScan settings to show the current player, vitals, vehicle, and tracked contract state.</div>`;
      return;
    }

    const groups: Array<[string, Array<[string, string]>]> = [];
    const player: Array<[string, string]> = [];
    if (telemetry.player_name) player.push(['Pilot', telemetry.player_name]);
    if (telemetry.role) player.push(['Seat role', telemetry.role]);
    if (telemetry.credit_balance != null) player.push(['Balance', `${Math.round(telemetry.credit_balance).toLocaleString()} aUEC`]);
    if (telemetry.crime_stat != null) player.push(['CrimeStat', String(telemetry.crime_stat)]);
    if (telemetry.jurisdiction) player.push(['Jurisdiction', telemetry.jurisdiction]);
    if (telemetry.armistice_zone != null) player.push(['Armistice', telemetry.armistice_zone ? 'Active' : 'No']);
    if (player.length) groups.push(['PLAYER', player]);
    const vitals = Object.entries(telemetry.vitals ?? {}).flatMap(([key, value]): Array<[string, string]> =>
      typeof value?.current === 'number'
        ? [[key.replace(/_/g, ' '), `${value.current.toFixed(0)}${typeof value.maximum === 'number' && value.maximum > 0 ? ` / ${value.maximum.toFixed(0)}` : ''}`]]
        : [],
    );
    if (vitals.length) groups.push(['VITALS', vitals]);
    const vehicle = telemetry.vehicle;
    const ship: Array<[string, string]> = [];
    if (vehicle?.name) ship.push(['Ship', vehicle.name]);
    if (vehicle?.mode) ship.push(['Mode', vehicle.mode]);
    if (typeof vehicle?.health === 'number') ship.push(['Health', vehicle.health.toFixed(2)]);
    if (typeof vehicle?.shields?.level === 'number') ship.push(['Shields', vehicle.shields.level.toFixed(2)]);
    if (typeof vehicle?.speed === 'number') ship.push(['Speed', vehicle.speed.toFixed(1)]);
    if (typeof vehicle?.altitude === 'number') ship.push(['Altitude', vehicle.altitude.toFixed(0)]);
    if (typeof vehicle?.heading === 'number') ship.push(['Heading', `${vehicle.heading.toFixed(0)}°`]);
    if (vehicle?.quantum) ship.push(['Quantum travel', vehicle.quantum]);
    if (vehicle?.destination) ship.push(['Destination', vehicle.destination]);
    if (vehicle?.gear) ship.push(['Landing gear', vehicle.gear]);
    if (vehicle?.vtol) ship.push(['VTOL', vehicle.vtol]);
    for (const alert of vehicle?.alerts ?? []) ship.push(['Alert', alert]);
    if (ship.length) groups.push(['VEHICLE', ship]);
    const facts = (rows: Array<[string, string]>) => rows.map(([label, value]) => `<div><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join('');
    const groupHtml = groups.map(([label, rows]) => `<div class="ss-telem-game-group"><span class="ss-telem-game-label">${esc(label)}</span><div class="ss-telem-game-grid">${facts(rows)}</div></div>`).join('');
    const contract = telemetry.contract;
    host.innerHTML = `
      <div class="ss-telem-panel-head">
        <div><div class="ss-telem-kicker">GAME TELEMETRY // CURRENT SESSION</div><h3 class="ss-telem-panel-title">Player &amp; Vehicle State</h3></div>
        <span class="ss-telem-mini-pill is-ok">Connected · local</span>
      </div>
      ${groupHtml || '<div class="ss-telem-empty">Connected; this frame has no player or vehicle fields.</div>'}
      ${contract ? `<div class="ss-telem-game-contract"><span class="ss-telem-game-label">TRACKED CONTRACT</span><strong>${esc(contract.title || 'Active')}</strong>${contract.objective ? `<span>${esc(contract.objective)}</span>` : ''}${contract.total != null ? `<span>${esc(contract.completed ?? 0)} / ${esc(contract.total)} objectives</span>` : ''}</div>` : ''}
      <div class="ss-telem-muted">Live values are from the local game client; missing fields are omitted.</div>`;
  }

  private renderControls(): void {
    const prefs = this.getPrefs();
    const vc = prefs.visible_cards;
    const togglePill = (key: string, label: string, on: boolean) => `
      <button type="button" class="ss-telem-toggle-pill ${on ? 'is-on' : ''}" data-pref-key="${esc(key)}" aria-pressed="${on ? 'true' : 'false'}">
        <span class="ss-telem-chan-dot"></span>${esc(label)}
      </button>
    `;
    const helperRunning =
      this.state?.sources?.presentmon === 'capturing' ||
      this.state?.sources?.network_rtt === 'capturing' ||
      this.state?.sources?.presentmon === 'waiting_for_game' ||
      this.state?.sources?.network_rtt === 'waiting_for_game';
    this.controlsBarEl.innerHTML = `
      <div class="ss-telem-ctrl-group">
        <span class="ss-telem-ctrl-label">SENSORS &amp; CARDS</span>
        ${togglePill('card_fps', 'Frame Drive', vc.fps)}
        ${togglePill('card_gpu', 'GPU', vc.gpu)}
        ${togglePill('card_vram', 'VRAM', vc.vram)}
        ${togglePill('card_cpu', 'CPU', vc.cpu)}
        ${togglePill('card_ram', 'RAM', vc.ram)}
        ${togglePill('card_net_io', 'Net RTT & I/O', vc.net_io)}
      </div>
      <div class="ss-telem-ctrl-group">
        <span class="ss-telem-ctrl-label">IN-GAME STATUS HUD</span>
        ${togglePill('show_hud_fps', 'Player FPS', prefs.show_hud_fps)}
        ${togglePill('show_hud_net_rtt', 'Net RTT', prefs.show_hud_net_rtt)}
        ${helperRunning ? `<button id="ss-telem-stop-helper-btn" type="button" class="ss-btn ss-btn-sm">Stop Helper</button>` : ''}
      </div>
    `;
  }

  private renderCrashLog(): void {
    const crashes: TelemetryCrashEntry[] = [...(this.state?.crashes ?? [])].sort((a, b) => (Number(b.at) || 0) - (Number(a.at) || 0)).slice(0, 30);
    this.crashBadgeEl.textContent = crashes.length === 0 ? '0 RECORDED' : `${crashes.length} RECORDED`;
    this.crashBadgeEl.className = `ss-telem-mini-pill ${crashes.length > 0 ? 'is-mem' : ''}`;
    if (crashes.length === 0) {
      this.crashListEl.innerHTML = `
        <div class="ss-telem-empty">
          No Star Citizen crashes logged yet. SynthScan watches Star Citizen crash reports, logbackups, and unexpected exits automatically and explains what happened in plain language.
        </div>
      `;
      return;
    }

    const fmtAt = (ts: number) => {
      if (!ts) return '--';
      const d = new Date(ts * 1000);
      return `${d.toLocaleDateString()} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
    };

    this.crashListEl.innerHTML = crashes
      .map((c) => {
        const ctx = c.context ?? {};
        const tips = c.suggestions ?? [];
        const badges: string[] = [];
        if (ctx.location && ctx.location !== '--' && ctx.location !== 'Game Closed') badges.push(`Area: ${ctx.location}`);
        if (ctx.fps !== null && ctx.fps !== undefined) badges.push(`Last FPS: ${ctx.fps.toFixed(0)}`);
        if (ctx.gpu_temp_c !== null && ctx.gpu_temp_c !== undefined) badges.push(`GPU: ${ctx.gpu_temp_c}°C`);
        if (ctx.vram_pct !== null && ctx.vram_pct !== undefined) badges.push(`VRAM: ${ctx.vram_pct.toFixed(0)}%`);
        if (ctx.sc_commit_mb) badges.push(`Game Commit: ${(ctx.sc_commit_mb / 1024).toFixed(1)} GB`);
        else if (c.process_commit_mb) badges.push(`Game Commit: ${(c.process_commit_mb / 1024).toFixed(1)} GB`);
        if (ctx.rtt_ms !== null && ctx.rtt_ms !== undefined) badges.push(`Net RTT: ${ctx.rtt_ms.toFixed(0)} ms`);

        const techPairs: Array<[string, string]> = [];
        if (c.exception_name || c.exception_code) techPairs.push(['Exception', `${c.exception_name || ''} ${c.exception_code || ''}`.trim()]);
        if (c.crash_owner) techPairs.push(['Subsystem', c.crash_owner]);
        if (c.renderer) techPairs.push(['Renderer', c.renderer]);
        if (c.driver_version) techPairs.push(['GPU Driver', c.driver_version]);
        if (c.uptime) techPairs.push(['Uptime', c.uptime]);
        if (c.version || c.changelist) techPairs.push(['Build', `${c.version || ''} (${c.changelist || ''})`.trim()]);
        if (c.digest) techPairs.push(['Crash Digest', c.digest]);
        if (c.fault_module) techPairs.push(['Fault Module', c.fault_module]);
        if (c.fatal_message) techPairs.push(['Engine Note', c.fatal_message]);
        if (c.source_file) techPairs.push(['Source File', c.source_file]);

        return `
          <article class="ss-telem-crash-card">
            <div class="ss-telem-crash-top">
              <div class="ss-telem-crash-title-wrap">
                <span class="ss-telem-crash-cat">${esc(c.category)}</span>
                <strong class="ss-telem-crash-title">${esc(c.title)}</strong>
              </div>
              <span class="ss-telem-crash-time">${esc(fmtAt(c.at))}${c.renderer ? ` · ${esc(c.renderer)}` : ''}</span>
            </div>
            <p class="ss-telem-crash-reason">${esc(c.reason)}</p>
            ${
              badges.length > 0
                ? `<div class="ss-telem-crash-stats">${badges.map((b) => `<span>${esc(b)}</span>`).join('')}</div>`
                : ''
            }
            ${
              tips.length > 0
                ? `<ul class="ss-telem-crash-tips">${tips.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`
                : ''
            }
            ${
              techPairs.length > 0
                ? `<details class="ss-telem-crash-tech">
                    <summary>Technical crash details</summary>
                    <div class="ss-telem-crash-tech-grid">
                      ${techPairs.map(([k, v]) => `<div><span>${esc(k)}</span><code>${esc(v)}</code></div>`).join('')}
                    </div>
                  </details>`
                : ''
            }
          </article>
        `;
      })
      .join('');
  }

  private renderChannelButtons(): void {
    this.channelBarEl.innerHTML = CHANNELS.map((c) => {
      const on = this.activeChannels.has(c.key);
      return `
        <button type="button" class="ss-telem-chan-pill ${on ? 'is-on' : ''}" data-channel="${c.key}"
                style="--chan-color: ${c.color};">
          <span class="ss-telem-chan-dot"></span>${esc(c.label)}
        </button>
      `;
    }).join('');
  }

  private renderHeader(): void {
    const s = this.state;
    const ctx = s?.context ?? {};
    const live = s?.live ?? {};
    const src = s?.sources ?? {};
    const running = Boolean(s?.game_running);
    const activity = ctx.activity || (running ? 'In Verse' : 'Game Closed');
    const location = ctx.location || '--';
    const shard = ctx.shard_name && ctx.shard_name !== '--'
      ? `${ctx.shard_name}${ctx.region && ctx.region !== '--' ? ` · ${ctx.region}` : ''}`
      : 'No Shard Joined';
    const members = ctx.shard_group_members;
    const pmState = src.presentmon || 'needs_permission';
    const netState = src.network_rtt || 'needs_permission';

    const statusBadge = running
      ? (ctx.is_loading ? 'WARPING / LOADING' : activity.toUpperCase())
      : 'STANDBY // GAME CLOSED';
    const pulseClass = running ? 'is-live' : 'is-standby';

    const pill = (label: string, st: string) => {
      const ok = st === 'capturing' || st === 'live';
      const wait = st === 'waiting_for_game' || st === 'waiting_for_join' || st === 'ready' || st === 'starting';
      const cls = ok ? 'is-ok' : wait ? 'is-wait' : 'is-warn';
      const txt = st === 'capturing' ? 'LIVE' : st === 'live' ? 'LIVE' : st === 'ready' ? 'ARMED' : st === 'waiting_for_game' ? 'WAITING GAME' : st === 'waiting_for_join' ? 'WAITING SHARD' : 'SETUP NEEDED';
      return `<span class="ss-telem-src-pill ${cls}"><i></i>${esc(label)}: ${esc(txt)}</span>`;
    };

    this.deckHeaderEl.innerHTML = `
      <div class="ss-telem-hero-left">
        <div class="ss-telem-reactor-badge ${pulseClass}">
          <span class="ss-telem-pulse-ring"></span>
          <span>${esc(statusBadge)}</span>
        </div>
        <div class="ss-telem-hero-title-row">
          <h2 class="ss-telem-hero-sector">${esc(location)}</h2>
          ${ctx.jurisdiction && ctx.jurisdiction !== '--' ? `<span class="ss-telem-juris">${esc(ctx.jurisdiction)}</span>` : ''}
        </div>
        <div class="ss-telem-hero-meta">
          <span><strong>SHARD:</strong> ${esc(shard)}</span>
          ${members !== null && members !== undefined ? `<span><strong>SHARD GROUP:</strong> ${esc(members)} pilots</span>` : ''}
          ${live.gpu_name ? `<span><strong>GPU:</strong> ${esc(live.gpu_name)}</span>` : ''}
        </div>
      </div>
      <div class="ss-telem-hero-right">
        <div class="ss-telem-src-row">
          ${pill('Hardware', src.hardware || 'live')}
          ${this.getPrefs().visible_cards.fps ? pill('PresentMon FPS', pmState) : ''}
          ${this.getPrefs().visible_cards.net_io ? pill('Net RTT', netState) : ''}
        </div>
        <div class="ss-telem-bn-box ${bottleneckClass(live.bottleneck)}">
          <span class="ss-telem-bn-kicker">SYSTEM BALANCE</span>
          <strong class="ss-telem-bn-val">${esc(live.bottleneck || 'Balanced')}</strong>
        </div>
      </div>
    `;
  }

  private renderPermissionBanner(): void {
    const src = this.state?.sources;
    if (!src) {
      this.permissionBannerEl.hidden = true;
      return;
    }
    const pmNeeds = src.presentmon === 'needs_permission' || src.presentmon === 'error';
    const netNeeds = src.network_rtt === 'needs_permission' || src.network_rtt === 'error';
    if (!pmNeeds && !netNeeds && src.auto_task_installed) {
      this.permissionBannerEl.hidden = true;
      return;
    }
    if (!pmNeeds && !netNeeds) {
      this.permissionBannerEl.hidden = true;
      return;
    }
    this.permissionBannerEl.hidden = false;
    this.permissionBannerEl.innerHTML = `
      <div class="ss-telem-perm-copy">
        <div class="ss-telem-perm-title">
          <span class="ss-telem-amber-dot"></span>
          <strong>Automatic Frame Drive (PresentMon FPS) &amp; Network RTT Setup</strong>
        </div>
        <p class="ss-telem-perm-desc">
          Hardware sensors (CPU, GPU, VRAM, RAM, I/O) are already streaming automatically.
          Windows requires permission once for PresentMon ETW frame timing and passive UDP ping/pong.
          Approve once to auto-start silently on every future launch.
        </p>
      </div>
      <div class="ss-telem-perm-actions">
        <button id="ss-telem-setup-auto-btn" type="button" class="ss-btn ss-btn-accent">
          Enable Auto FPS &amp; Net RTT (1-Time)
        </button>
        <button id="ss-telem-start-session-btn" type="button" class="ss-btn">
          Start This Session (UAC)
        </button>
      </div>
    `;
  }

  private renderGauges(): void {
    const live = this.state?.live ?? {};
    const ctx = this.state?.context ?? {};
    const vis = this.getPrefs().visible_cards;

    // 1. Frame Drive
    const fps = live.fps;
    const fpsPct = fps ? Math.min(100, (fps / 144) * 100) : 0;
    const ft = live.frametime_avg_ms;
    const gpuBusy = live.gpu_busy_ms;
    const gpuShare = ft && gpuBusy && ft > 0 ? Math.min(100, Math.round((gpuBusy / ft) * 100)) : null;

    // 2. GPU Thruster
    const gpuPct = live.gpu_pct;
    const temp = live.gpu_temp_c;
    const clk = live.gpu_clock_mhz;
    const pwr = live.gpu_power_w;
    const pwrLim = live.gpu_power_limit_w;

    // 3. VRAM
    const vramPct = live.vram_pct;
    const vramUsed = live.vram_used_mb;
    const vramTotal = live.vram_total_mb;
    const scVram = live.sc_vram_mb;

    // 4. CPU
    const cpuPct = live.cpu_pct;
    const scCpu = live.sc_cpu_pct;

    // 5. RAM
    const ramPct = live.ram_pct;
    const ramUsed = live.ram_used_mb;
    const ramTotal = live.ram_total_mb;
    const scRam = live.sc_ram_mb;
    const scCommit = live.sc_commit_mb;

    // 6. Network & Disk I/O
    const rtt = live.rtt_ms;
    const rttPct = rtt !== null && rtt !== undefined ? Math.min(100, (rtt / 250) * 100) : 0;
    const rttColor = rtt === null || rtt === undefined ? '#62ccff' : rtt < 80 ? '#2de17a' : rtt < 160 ? '#ffb05a' : '#ff6b6b';
    const ioRead = live.sc_io_read_mb_s;

    const cardFps = vis.fps ? `
      <article class="ss-telem-card">
        <div class="ss-telem-card-top">
          <span class="ss-telem-card-tag">FRAME DRIVE</span>
          <span class="ss-telem-mini-pill ${bottleneckClass(live.bottleneck)}">${esc(live.bottleneck || 'Balanced')}</span>
        </div>
        <div class="ss-telem-card-body">
          ${gaugeArcSvg(fps ? fpsPct : null, '#62ccff', fmtNum(fps, 0), 'FPS')}
          <div class="ss-telem-stats">
            <div class="ss-telem-kv"><span>1% Low</span><strong>${fmtNum(live.fps_1pct, 0, ' FPS')}</strong></div>
            <div class="ss-telem-kv"><span>Frame Time</span><strong>${fmtNum(ft, 1, ' ms')}</strong></div>
            <div class="ss-telem-kv"><span>GPU Work</span><strong>${fmtNum(gpuBusy, 1, ' ms')}${gpuShare !== null ? ` (${gpuShare}%)` : ''}</strong></div>
          </div>
        </div>
      </article>` : '';

    const cardGpu = vis.gpu ? `
      <article class="ss-telem-card">
        <div class="ss-telem-card-top">
          <span class="ss-telem-card-tag">GPU THRUSTER</span>
          <span class="ss-telem-mini-pill ${temp && temp >= 83 ? 'is-mem' : 'is-bal'}">${temp !== null && temp !== undefined ? `${temp}°C` : '--°C'}</span>
        </div>
        <div class="ss-telem-card-body">
          ${gaugeArcSvg(gpuPct, '#2de17a', fmtNum(gpuPct, 0, '%'), '3D LOAD')}
          <div class="ss-telem-stats">
            <div class="ss-telem-kv"><span>Game 3D</span><strong>${fmtNum(live.sc_gpu_pct, 1, '%')}</strong></div>
            <div class="ss-telem-kv"><span>Clock</span><strong>${clk ? `${clk} MHz` : '--'}</strong></div>
            <div class="ss-telem-kv"><span>Power</span><strong>${pwr !== null && pwr !== undefined ? `${pwr.toFixed(0)}W${pwrLim ? ` / ${pwrLim.toFixed(0)}W` : ''}` : '--'}</strong></div>
          </div>
        </div>
      </article>` : '';

    const cardVram = vis.vram ? `
      <article class="ss-telem-card">
        <div class="ss-telem-card-top">
          <span class="ss-telem-card-tag">VRAM CAPACITOR</span>
          <span class="ss-telem-mini-pill">${vramTotal ? fmtGb(vramTotal) : 'VRAM'}</span>
        </div>
        <div class="ss-telem-card-body">
          ${gaugeArcSvg(vramPct, '#ffb05a', fmtNum(vramPct, 0, '%'), 'USED')}
          <div class="ss-telem-stats">
            <div class="ss-telem-kv"><span>System VRAM</span><strong>${fmtGb(vramUsed)} / ${fmtGb(vramTotal)}</strong></div>
            <div class="ss-telem-kv"><span>Star Citizen</span><strong>${fmtGb(scVram)}</strong></div>
            <div class="ss-telem-kv"><span>Shared Pool</span><strong>${fmtGb(live.vram_shared_mb)}</strong></div>
          </div>
        </div>
      </article>` : '';

    const cardCpu = vis.cpu ? `
      <article class="ss-telem-card">
        <div class="ss-telem-card-top">
          <span class="ss-telem-card-tag">CPU REACTOR</span>
          <span class="ss-telem-mini-pill">${live.cpu_cores ? `${live.cpu_cores} Threads` : 'CPU'}</span>
        </div>
        <div class="ss-telem-card-body">
          ${gaugeArcSvg(cpuPct, '#c19dff', fmtNum(cpuPct, 0, '%'), 'TOTAL')}
          <div class="ss-telem-stats">
            <div class="ss-telem-kv"><span>Star Citizen</span><strong>${fmtNum(scCpu, 1, '%')}</strong></div>
            <div class="ss-telem-kv"><span>Activity</span><strong>${esc(ctx.activity || '--')}</strong></div>
            <div class="ss-telem-kv ss-telem-cpu-model"><span>Chip</span><strong title="${esc(live.cpu_name || '')}">${esc((live.cpu_name || '--').replace(/\(R\)|\(TM\)|Processor|CPU/gi, '').trim())}</strong></div>
          </div>
        </div>
      </article>` : '';

    const cardRam = vis.ram ? `
      <article class="ss-telem-card">
        <div class="ss-telem-card-top">
          <span class="ss-telem-card-tag">MEMORY CORE</span>
          <span class="ss-telem-mini-pill">${ramTotal ? fmtGb(ramTotal) : 'RAM'}</span>
        </div>
        <div class="ss-telem-card-body">
          ${gaugeArcSvg(ramPct, '#68a6ff', fmtNum(ramPct, 0, '%'), 'RAM')}
          <div class="ss-telem-stats">
            <div class="ss-telem-kv"><span>System Used</span><strong>${fmtGb(ramUsed)} / ${fmtGb(ramTotal)}</strong></div>
            <div class="ss-telem-kv"><span>Game Working</span><strong>${fmtGb(scRam)}</strong></div>
            <div class="ss-telem-kv"><span>Game Commit</span><strong>${fmtGb(scCommit)}</strong></div>
          </div>
        </div>
      </article>` : '';

    const cardNet = vis.net_io ? `
      <article class="ss-telem-card">
        <div class="ss-telem-card-top">
          <span class="ss-telem-card-tag">QUANTUM LINK &amp; I/O</span>
          <span class="ss-telem-mini-pill">${esc(ctx.region && ctx.region !== '--' ? ctx.region : 'LINK')}</span>
        </div>
        <div class="ss-telem-card-body">
          ${gaugeArcSvg(rtt !== null && rtt !== undefined ? rttPct : null, rttColor, fmtNum(rtt, 0), 'NET MS')}
          <div class="ss-telem-stats">
            <div class="ss-telem-kv"><span>Disk Read</span><strong>${ioRead !== null && ioRead !== undefined ? `${ioRead.toFixed(1)} MB/s` : '--'}</strong></div>
            <div class="ss-telem-kv"><span>Disk Write</span><strong>${live.sc_io_write_mb_s !== null && live.sc_io_write_mb_s !== undefined ? `${live.sc_io_write_mb_s.toFixed(1)} MB/s` : '--'}</strong></div>
            <div class="ss-telem-kv"><span>Shard Group</span><strong>${ctx.shard_group_members !== null && ctx.shard_group_members !== undefined ? `${ctx.shard_group_members} pilots` : '--'}</strong></div>
          </div>
        </div>
      </article>` : '';

    this.gaugeGridEl.innerHTML = [cardFps, cardGpu, cardVram, cardCpu, cardRam, cardNet].filter(Boolean).join('');
  }

  private renderOscilloscope(): void {
    const pts = this.state?.timeline ?? [];
    const events = this.state?.events ?? [];
    if (pts.length < 2) {
      this.scopeBodyEl.innerHTML = `<div class="ss-telem-empty">Collecting live telemetry samples…</div>`;
      return;
    }

    const W = 900;
    const H = 196;
    const padL = 36;
    const padR = 14;
    const padT = 14;
    const padB = 26;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const minT = pts[0].t;
    const maxT = pts[pts.length - 1].t;
    const spanT = Math.max(1, maxT - minT);

    const gridLines = [0, 0.25, 0.5, 0.75, 1]
      .map((f) => {
        const y = padT + plotH * (1 - f);
        return `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="rgba(167,194,219,0.1)" stroke-dasharray="3 4"/>`;
      })
      .join('');

    const seriesSvg = CHANNELS.filter((c) => this.activeChannels.has(c.key))
      .map((chan) => {
        const vals = pts
          .map((p) => p[chan.key])
          .filter((v): v is number => v !== null && v !== undefined && Number.isFinite(v));
        if (vals.length < 2) return '';
        const maxVal = chan.maxFixed ?? Math.max(10, Math.ceil(Math.max(...vals) * 1.18));
        const segments: string[] = [];
        let current: string[] = [];
        pts.forEach((p, idx) => {
          const val = p[chan.key];
          if (val === null || val === undefined || !Number.isFinite(val)) {
            if (current.length > 1) segments.push(current.join(' '));
            current = [];
            return;
          }
          const x = padL + (idx / Math.max(1, pts.length - 1)) * plotW;
          const norm = Math.max(0, Math.min(1, val / maxVal));
          const y = padT + plotH * (1 - norm);
          current.push(`${current.length === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`);
        });
        if (current.length > 1) segments.push(current.join(' '));
        return segments
          .map(
            (d) =>
              `<path d="${d}" fill="none" stroke="${chan.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" style="filter: drop-shadow(0 0 4px ${chan.color}55);" />`,
          )
          .join('');
      })
      .join('');

    const eventMarkers = events
      .filter((ev) => ev.t >= minT && ev.t <= maxT)
      .slice(-12)
      .map((ev) => {
        const x = padL + ((ev.t - minT) / spanT) * plotW;
        return `
          <g class="ss-telem-ev-mark">
            <line x1="${x.toFixed(1)}" y1="${padT}" x2="${x.toFixed(1)}" y2="${H - padB}" stroke="rgba(255,176,90,0.45)" stroke-dasharray="2 3" />
            <circle cx="${x.toFixed(1)}" cy="${H - padB}" r="3" fill="#ffb05a" />
            <title>${esc(`${fmtTime(ev.t)} · ${ev.label}`)}</title>
          </g>
        `;
      })
      .join('');

    this.scopeBodyEl.innerHTML = `
      <svg class="ss-telem-scope-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
        ${gridLines}
        ${eventMarkers}
        ${seriesSvg}
        <text x="${padL}" y="${H - 7}" class="ss-telem-axis-lbl">${esc(fmtTime(minT))}</text>
        <text x="${W - padR}" y="${H - 7}" text-anchor="end" class="ss-telem-axis-lbl">${esc(fmtTime(maxT))} · ${pts.length}s window</text>
      </svg>
    `;
  }

  private renderScopeTooltip(pt: TelemetryPoint, relX: number): void {
    const leftPct = Math.max(8, Math.min(76, relX * 100));
    this.scopeTooltipEl.hidden = false;
    this.scopeTooltipEl.style.left = `${leftPct}%`;
    this.scopeTooltipEl.innerHTML = `
      <div class="ss-telem-tip-head">${esc(fmtTime(pt.t))} · ${esc(pt.loc || '--')}</div>
      <div class="ss-telem-tip-sub">${esc(pt.act || '--')}${pt.ship ? ` · ${esc(pt.ship)}` : ''}</div>
      <div class="ss-telem-tip-grid">
        <span>FPS: <b>${fmtNum(pt.fps, 0)}</b></span>
        <span>GPU: <b>${fmtNum(pt.gpu, 0, '%')}</b></span>
        <span>CPU: <b>${fmtNum(pt.cpu, 0, '%')}</b></span>
        <span>VRAM: <b>${fmtGb(pt.vram_mb)}</b></span>
        <span>RAM: <b>${fmtGb(pt.sc_ram_mb)}</b></span>
        <span>RTT: <b>${fmtNum(pt.rtt, 0, 'ms')}</b></span>
      </div>
    `;
  }

  private activeRows(): TelemetryBucketRow[] {
    const src = this.matrixScope === 'session' ? this.state?.session_comparison : this.state?.comparison;
    if (!src) return [];
    if (this.matrixTab === 'activities') return src.activities ?? [];
    if (this.matrixTab === 'ships') return src.ships ?? [];
    return src.locations ?? [];
  }

  private comparatorRows(): TelemetryBucketRow[] {
    const src = this.matrixScope === 'session' ? this.state?.session_comparison : this.state?.comparison;
    if (!src) return [];
    if (this.matrixTab === 'activities') return src.activities ?? [];
    if (this.matrixTab === 'ships') return src.ships ?? [];
    return src.locations ?? [];
  }

  private renderComparator(force = false): void {
    const active = document.activeElement;
    if (!force && active && (active.id === 'ss-telem-cmp-a' || active.id === 'ss-telem-cmp-b')) {
      return;
    }
    const rows = this.comparatorRows();
    if (rows.length < 2) {
      this.comparatorBodyEl.innerHTML = `<div class="ss-telem-empty">Visit at least 2 areas or activities while SynthScan is running to unlock A vs B differential comparison.</div>`;
      return;
    }

    const names = rows.map((r) => r.name);
    if (!this.compareA || !names.includes(this.compareA)) this.compareA = names[0];
    if (!this.compareB || !names.includes(this.compareB) || this.compareB === this.compareA) {
      this.compareB = names.find((n) => n !== this.compareA) || names[0];
    }

    const rowA = rows.find((r) => r.name === this.compareA) || rows[0];
    const rowB = rows.find((r) => r.name === this.compareB) || rows[1];

    const opts = (selected: string) =>
      rows.map((r) => `<option value="${esc(r.name)}" ${r.name === selected ? 'selected' : ''}>${esc(r.name)} (${fmtDuration(r.duration_s)})</option>`).join('');

    const deltaCard = (
      title: string,
      valA: number | null | undefined,
      valB: number | null | undefined,
      digits: number,
      unit: string,
      higherIsBetter: boolean,
    ) => {
      const hasBoth = valA !== null && valA !== undefined && valB !== null && valB !== undefined;
      const diff = hasBoth ? valB! - valA! : null;
      const cls =
        diff === null || Math.abs(diff) < 0.05
          ? 'is-flat'
          : (diff > 0) === higherIsBetter
            ? 'is-gain'
            : 'is-drop';
      const sign = diff !== null && diff > 0 ? '+' : '';
      return `
        <div class="ss-telem-cmp-metric">
          <span class="ss-telem-cmp-k">${esc(title)}</span>
          <div class="ss-telem-cmp-vals">
            <span>${fmtNum(valA, digits, unit)}</span>
            <span class="ss-telem-cmp-arrow">→</span>
            <span>${fmtNum(valB, digits, unit)}</span>
          </div>
          <strong class="ss-telem-cmp-delta ${cls}">${diff !== null ? `${sign}${diff.toFixed(digits)}${unit}` : '--'}</strong>
        </div>
      `;
    };

    this.comparatorBodyEl.innerHTML = `
      <div class="ss-telem-cmp-controls">
        <label class="ss-telem-cmp-pick">
          <span>BASELINE (A)</span>
          <select id="ss-telem-cmp-a" class="ss-select">${opts(rowA.name)}</select>
        </label>
        <div class="ss-telem-cmp-vs">VS</div>
        <label class="ss-telem-cmp-pick">
          <span>TARGET (B)</span>
          <select id="ss-telem-cmp-b" class="ss-select">${opts(rowB.name)}</select>
        </label>
      </div>
      <div class="ss-telem-cmp-grid">
        ${deltaCard('Avg FPS', rowA.avg_fps, rowB.avg_fps, 1, ' FPS', true)}
        ${deltaCard('1% Low FPS', rowA.avg_1pct_fps, rowB.avg_1pct_fps, 1, ' FPS', true)}
        ${deltaCard('GPU Load', rowA.avg_gpu_pct, rowB.avg_gpu_pct, 1, '%', false)}
        ${deltaCard('CPU Load', rowA.avg_cpu_pct, rowB.avg_cpu_pct, 1, '%', false)}
        ${deltaCard('VRAM (GB)', rowA.avg_vram_mb ? rowA.avg_vram_mb / 1024 : null, rowB.avg_vram_mb ? rowB.avg_vram_mb / 1024 : null, 2, ' GB', false)}
        ${deltaCard('Game RAM (GB)', rowA.avg_sc_ram_mb ? rowA.avg_sc_ram_mb / 1024 : null, rowB.avg_sc_ram_mb ? rowB.avg_sc_ram_mb / 1024 : null, 2, ' GB', false)}
      </div>
    `;
  }

  private renderMatrix(): void {
    if (this.matrixTab === 'snapshots') {
      const snaps: TelemetrySnapshotEntry[] = this.state?.comparison?.snapshots ?? [];
      if (snaps.length === 0) {
        this.matrixBodyEl.innerHTML = `<div class="ss-telem-empty">No pinned snapshots yet. Enter a label above and click <b>Pin Current Snapshot</b> during a flight or landing-zone test.</div>`;
        return;
      }
      this.matrixBodyEl.innerHTML = `
        <div class="ss-table-scroll ss-telem-table-wrap">
          <table class="ss-table ss-telem-table">
            <thead>
              <tr>
                <th>Snapshot Label</th>
                <th>Location</th>
                <th>Activity</th>
                <th>FPS</th>
                <th>1% Low</th>
                <th>GPU %</th>
                <th>CPU %</th>
                <th>VRAM</th>
                <th>Game RAM</th>
                <th>Net RTT</th>
                <th>Bottleneck</th>
                <th>Recorded</th>
              </tr>
            </thead>
            <tbody>
              ${snaps
                .map(
                  (sn) => `
                <tr>
                  <td><strong>${esc(sn.label)}</strong></td>
                  <td>${esc(sn.loc)}</td>
                  <td>${esc(sn.act)}</td>
                  <td class="is-num">${fmtNum(sn.fps, 1)}</td>
                  <td class="is-num">${fmtNum(sn.fps_1pct, 1)}</td>
                  <td class="is-num">${fmtNum(sn.gpu, 1, '%')}</td>
                  <td class="is-num">${fmtNum(sn.cpu, 1, '%')}</td>
                  <td class="is-num">${fmtGb(sn.vram_mb)}</td>
                  <td class="is-num">${fmtGb(sn.sc_ram_mb)}</td>
                  <td class="is-num">${fmtNum(sn.rtt, 1, ' ms')}</td>
                  <td><span class="ss-telem-mini-pill ${bottleneckClass(sn.bottleneck)}">${esc(sn.bottleneck || 'Balanced')}</span></td>
                  <td class="ss-telem-muted">${esc(fmtTime(sn.at))}</td>
                </tr>`,
                )
                .join('')}
            </tbody>
          </table>
        </div>
      `;
      return;
    }

    const rows = [...this.activeRows()];
    if (rows.length === 0) {
      this.matrixBodyEl.innerHTML = `<div class="ss-telem-empty">Waiting for Star Citizen telemetry in this category. Launch Star Citizen to populate live area, activity, and ship comparisons.</div>`;
      return;
    }

    rows.sort((a, b) => {
      const av = (a[this.sortKey] ?? -1) as number;
      const bv = (b[this.sortKey] ?? -1) as number;
      return this.sortDesc ? bv - av : av - bv;
    });

    const maxFps = Math.max(60, ...rows.map((r) => r.avg_fps ?? 0));
    const th = (key: SortKey, label: string) => {
      const active = this.sortKey === key;
      const arrow = active ? (this.sortDesc ? ' ↓' : ' ↑') : '';
      return `<th class="is-sortable ${active ? 'is-sorted' : ''}" data-sort-key="${key}">${esc(label)}${arrow}</th>`;
    };

    const nameTitle = this.matrixTab === 'activities' ? 'Activity' : this.matrixTab === 'ships' ? 'Vessel Hull' : 'Location / Sector';

    const showNetCol = this.getPrefs().visible_cards.net_io;
    this.matrixBodyEl.innerHTML = `
      <div class="ss-table-scroll ss-telem-table-wrap">
        <table class="ss-table ss-telem-table">
          <thead>
            <tr>
              <th>${esc(nameTitle)}</th>
              ${th('samples', 'Time')}
              ${th('avg_fps', 'Avg FPS')}
              ${th('avg_1pct_fps', '1% Low')}
              ${th('avg_gpu_pct', 'GPU %')}
              ${th('avg_cpu_pct', 'CPU %')}
              ${th('avg_vram_mb', 'VRAM')}
              ${th('avg_ram_mb', 'Game RAM')}
              ${showNetCol ? th('avg_rtt_ms', 'Net RTT') : ''}
              <th>Bottleneck</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map((r) => {
                const fpsBar = r.avg_fps ? Math.min(100, Math.round((r.avg_fps / maxFps) * 100)) : 0;
                return `
                <tr>
                  <td>
                    <div class="ss-telem-row-name">${esc(r.name)}</div>
                    ${r.last_patch ? `<small class="ss-telem-muted">Patch ${esc(r.last_patch)}</small>` : ''}
                  </td>
                  <td class="is-num">${esc(fmtDuration(r.duration_s))}</td>
                  <td class="is-num">
                    <div class="ss-telem-bar-cell">
                      <strong>${fmtNum(r.avg_fps, 1)}</strong>
                      <span class="ss-telem-microbar"><i style="width:${fpsBar}%"></i></span>
                    </div>
                  </td>
                  <td class="is-num">${fmtNum(r.avg_1pct_fps, 1)}</td>
                  <td class="is-num">${fmtNum(r.avg_gpu_pct, 1, '%')}</td>
                  <td class="is-num">${fmtNum(r.avg_cpu_pct, 1, '%')}</td>
                  <td class="is-num">${fmtGb(r.avg_vram_mb)}</td>
                  <td class="is-num">${fmtGb(r.avg_sc_ram_mb)}</td>
                  ${showNetCol ? `<td class="is-num">${fmtNum(r.avg_rtt_ms, 1, ' ms')}</td>` : ''}
                  <td><span class="ss-telem-mini-pill ${bottleneckClass(r.bottleneck)}">${esc(r.bottleneck || 'Balanced')}</span></td>
                </tr>`;
              })
              .join('')}
          </tbody>
        </table>
      </div>
    `;
  }

  public destroy(): void {
    this.root.innerHTML = '';
  }
}
