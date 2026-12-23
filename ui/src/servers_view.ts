import type {
  DesktopBridge,
  ServerHistoryLocation,
  ServerHistoryRow,
  ServersWorkspaceState,
} from './bridge';

export interface ServersViewCallbacks {
  onNotice?: (message: string) => void;
}

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function statusPillClass(status: string, isActive?: boolean): string {
  if (isActive || status === 'Current session') return 'is-live';
  if (status === 'Exit unknown') return 'is-warn';
  if (status.includes('source')) return 'is-muted';
  return 'is-ok';
}

function formatVisitElapsed(joinedAt?: number | null): string {
  if (!joinedAt || !Number.isFinite(joinedAt)) return '';
  const totalSec = Math.max(0, Math.round(Date.now() / 1000 - joinedAt));
  if (totalSec < 60) return `${totalSec}s`;
  const mins = Math.floor(totalSec / 60);
  if (mins < 60) return `${mins}m`;
  const hrs = Math.floor(mins / 60);
  return `${hrs}h ${mins % 60}m`;
}

export class ServersViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: ServersViewCallbacks;

  private state: ServersWorkspaceState | null = null;
  private selectedId = '';
  private query = '';
  private region = '';
  private dateFrom = '';
  private dateTo = '';
  private filtersHydrated = false;
  private noteDraft = '';
  private noteDirty = false;
  private noteSessionId = '';
  private shardNameDraft = '';
  private shardNameDirty = false;
  private cooldownLabelDraft = '';
  private cooldownMinutesDraft = '60';
  private lastStructureSig = '';

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: ServersViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderShell();
  }

  public update(ws?: ServersWorkspaceState | null): void {
    this.state = ws ?? {};
    const filters = this.state.session_log?.filters;
    if (!this.filtersHydrated && filters) {
      this.query = filters.query ?? '';
      this.region = filters.region ?? '';
      this.dateFrom = filters.date_from ?? '';
      this.dateTo = filters.date_to ?? '';
      this.filtersHydrated = true;
    }

    const rows = this.state.session_rows ?? [];
    if (!this.selectedId || !rows.some((r) => r.id === this.selectedId)) {
      this.selectedId = rows[0]?.id ?? '';
      this.syncNoteForSelection(rows.find((r) => r.id === this.selectedId) ?? null, true);
    } else if (!this.noteDirty) {
      this.syncNoteForSelection(rows.find((r) => r.id === this.selectedId) ?? null, false);
    }

    if (!this.shardNameDirty) {
      this.shardNameDraft = this.state.shard_name && this.state.shard_name !== 'Game closed' && this.state.shard_name !== 'Main menu'
        ? this.state.shard_name
        : '';
    }

    const sig = JSON.stringify({
      connected: Boolean(this.state.session_token),
      full: this.state.full_shard_id,
      shardName: this.state.shard_name,
      gameShardName: this.state.game_shard_name,
      region: this.state.region,
      location: this.state.location,
      hop: this.state.hop,
      cooldowns: this.state.cooldowns,
      obs: this.state.shard_observation,
      log: this.state.session_log,
      rows: rows.map((r) => [
        r.id,
        r.name,
        r.left_local,
        r.duration,
        r.status,
        r.notes,
        r.interdiction_reports,
        r.locations?.length ?? 0,
      ]),
      note: this.state.note,
      storageWarning: this.state.storage_warning,
    });

    if (sig !== this.lastStructureSig) {
      this.lastStructureSig = sig;
      this.renderContent();
    } else {
      this.updateLiveClocks();
    }
    this.renderLiveTelemetry();
  }

  private syncNoteForSelection(row: ServerHistoryRow | null, force: boolean): void {
    const id = row?.id ?? '';
    if (force || id !== this.noteSessionId) {
      this.noteSessionId = id;
      this.noteDraft = row?.notes ?? '';
      this.noteDirty = false;
    } else if (!this.noteDirty) {
      this.noteDraft = row?.notes ?? '';
    }
  }

  private renderShell(): void {
    this.root.innerHTML = `
      <div class="ss-srv-shell">
        <div id="ss-srv-live-banner"></div>
        <div id="ss-srv-telemetry"></div>
        <div id="ss-srv-toolbar"></div>
        <div class="ss-srv-workspace">
          <div id="ss-srv-list-pane" class="ss-card ss-srv-list-pane"></div>
          <div id="ss-srv-detail-pane" class="ss-card ss-srv-detail-pane"></div>
        </div>
      </div>
    `;

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      const rowEl = target.closest<HTMLElement>('[data-srv-select]');
      if (rowEl) {
        const id = rowEl.dataset.srvSelect ?? '';
        if (id && id !== this.selectedId) {
          this.selectedId = id;
          const row = (this.state?.session_rows ?? []).find((r) => r.id === id) ?? null;
          this.syncNoteForSelection(row, true);
          this.renderListPane();
          this.renderDetailPane();
        }
        return;
      }

      const btn = target.closest<HTMLButtonElement>('[data-srv-action]');
      if (!btn || btn.disabled) return;
      const act = btn.dataset.srvAction ?? '';
      if (act === 'apply_filters') {
        this.applyFilters(0);
      } else if (act === 'clear_filters') {
        this.query = '';
        this.region = '';
        this.dateFrom = '';
        this.dateTo = '';
        this.applyFilters(0);
      } else if (act === 'prev_page') {
        const off = this.state?.session_log?.offset ?? 0;
        this.applyFilters(Math.max(0, off - 100));
      } else if (act === 'next_page') {
        const off = this.state?.session_log?.offset ?? 0;
        const count = this.state?.session_log?.count ?? 0;
        if (off + 100 < count) {
          this.applyFilters(off + 100);
        }
      } else if (act === 'export_csv' || act === 'export_json') {
        void this.bridge.sendCommand({
          action: 'session_export',
          format: act === 'export_csv' ? 'csv' : 'json',
          query: this.query.trim(),
          region: this.region,
          date_from: this.dateFrom,
          date_to: this.dateTo,
        });
      } else if (act === 'save_note') {
        if (!this.selectedId) return;
        this.noteDirty = false;
        void this.bridge.sendCommand({
          action: 'session_note',
          session_id: this.selectedId,
          text: this.noteDraft,
        });
        this.callbacks.onNotice?.('Saving session note…');
      } else if (act === 'rename_shard') {
        const trimmed = this.shardNameDraft.trim();
        if (!trimmed) {
          this.callbacks.onNotice?.('Enter a custom shard label first.');
          return;
        }
        this.shardNameDirty = false;
        void this.bridge.sendCommand({
          action: 'server_rename',
          name: trimmed,
        });
        this.callbacks.onNotice?.(`Naming shard "${trimmed}"…`);
      } else if (act === 'set_cooldown') {
        const mins = Number.parseFloat(this.cooldownMinutesDraft);
        if (!Number.isFinite(mins) || mins <= 0) {
          this.callbacks.onNotice?.('Enter cooldown minutes greater than 0.');
          return;
        }
        void this.bridge.sendCommand({
          action: 'server_cooldown',
          label: this.cooldownLabelDraft.trim() || this.shardNameDraft.trim() || 'Shard cooldown',
          minutes: mins,
        });
        this.callbacks.onNotice?.(`Saved ${Math.round(mins)}m cooldown for current shard.`);
      } else if (act === 'preset_cooldown') {
        const mins = btn.dataset.srvMins ?? '60';
        this.cooldownMinutesDraft = mins;
        const minsInput = this.root.querySelector<HTMLInputElement>('#ss-srv-cooldown-mins');
        if (minsInput) minsInput.value = mins;
      }
    });

    this.root.addEventListener('input', (ev) => {
      const el = ev.target as HTMLInputElement | HTMLTextAreaElement | null;
      if (!el) return;
      if (el.id === 'ss-srv-query') {
        this.query = el.value;
      } else if (el.id === 'ss-srv-date-from') {
        this.dateFrom = el.value;
        this.applyFilters(0);
      } else if (el.id === 'ss-srv-date-to') {
        this.dateTo = el.value;
        this.applyFilters(0);
      } else if (el.id === 'ss-srv-note-editor') {
        this.noteDraft = el.value;
        this.noteDirty = true;
      } else if (el.id === 'ss-srv-shard-name') {
        this.shardNameDraft = el.value;
        this.shardNameDirty = true;
      } else if (el.id === 'ss-srv-cooldown-label') {
        this.cooldownLabelDraft = el.value;
      } else if (el.id === 'ss-srv-cooldown-mins') {
        this.cooldownMinutesDraft = el.value;
      }
    });

    this.root.addEventListener('change', (ev) => {
      const el = ev.target as HTMLSelectElement | null;
      if (!el) return;
      if (el.id === 'ss-srv-region') {
        this.region = el.value;
        this.applyFilters(0);
      }
    });

    this.root.addEventListener('keydown', (ev) => {
      const el = ev.target as HTMLElement | null;
      if (ev.key === 'Enter' && el?.id === 'ss-srv-query') {
        ev.preventDefault();
        this.applyFilters(0);
      }
    });
  }

  private applyFilters(offset: number): void {
    void this.bridge.sendCommand({
      action: 'session_view',
      query: this.query.trim(),
      region: this.region,
      date_from: this.dateFrom,
      date_to: this.dateTo,
      offset,
    });
  }

  private updateLiveClocks(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-srv-live-elapsed');
    if (el && this.state?.session_token && this.state.joined_at) {
      el.textContent = formatVisitElapsed(this.state.joined_at);
    }
  }

  private renderContent(): void {
    this.renderLiveBanner();
    this.renderToolbar();
    this.renderListPane();
    this.renderDetailPane();
    this.renderLiveTelemetry();
  }

  private renderLiveBanner(): void {
    const banner = this.root.querySelector<HTMLElement>('#ss-srv-live-banner');
    if (!banner) return;
    const s = this.state ?? {};
    const connected = Boolean(s.session_token && s.full_shard_id);
    const activeFocused = (
      document.activeElement?.id === 'ss-srv-shard-name' ||
      document.activeElement?.id === 'ss-srv-cooldown-label' ||
      document.activeElement?.id === 'ss-srv-cooldown-mins'
    );
    if (activeFocused && banner.children.length > 0) {
      return;
    }

    const cooldowns = s.cooldowns ?? [];
    const obs = s.shard_observation;

    if (!connected) {
      banner.innerHTML = `
        <div class="ss-card ss-srv-live-card is-offline">
          <div class="ss-srv-live-head">
            <div>
              <div class="ss-srv-eyebrow">CURRENT SHARD</div>
              <div class="ss-srv-live-title">Not currently connected to a PU shard</div>
              <div class="ss-muted-text">Join a Star Citizen server to label shards, set cooldown timers, or log live telemetry. Browse all past visits below.</div>
            </div>
            <div class="ss-srv-live-badges">
              <span class="ss-srv-pill is-muted">${esc(s.shard_name || 'Offline')}</span>
              ${s.storage_warning ? '<span class="ss-srv-pill is-warn">Read-only history</span>' : ''}
            </div>
          </div>
        </div>
      `;
      return;
    }

    banner.innerHTML = `
      <div class="ss-card ss-srv-live-card is-online">
        <div class="ss-srv-live-head">
          <div>
            <div class="ss-srv-eyebrow">LIVE SHARD CONNECTION</div>
            <div class="ss-srv-live-title">
              <span>${esc(s.shard_name || s.full_shard_id)}</span>
              <span class="ss-srv-pill is-live">Connected</span>
              ${s.region ? `<span class="ss-srv-pill is-accent">${esc(s.region)}</span>` : ''}
              ${s.hop ? `<span class="ss-srv-pill is-muted">${esc(s.hop)}</span>` : ''}
              <span id="ss-srv-live-elapsed" class="ss-srv-pill is-ok">${esc(formatVisitElapsed(s.joined_at) || 'Just joined')}</span>
            </div>
            <div class="ss-srv-live-sub">
              <code>${esc(s.full_shard_id)}</code>
              ${s.location ? ` · Location: <strong>${esc(s.location)}</strong>` : ''}
              ${obs?.visits ? ` · ${obs.visits} recorded visit${obs.visits === 1 ? '' : 's'} on this PC` : ''}
            </div>
          </div>
          ${cooldowns.length > 0 ? `
            <div class="ss-srv-cooldown-list">
              ${cooldowns.map((cd) => `<span class="ss-srv-pill is-amber">${esc(cd.label || 'Cooldown')}${cd.remaining ? ` · ${esc(cd.remaining)}` : ''}</span>`).join('')}
            </div>
          ` : ''}
        </div>
        <div class="ss-srv-live-actions">
          <div class="ss-srv-inline-group">
            <input id="ss-srv-shard-name" type="text" class="ss-input" placeholder="Custom shard name (e.g. Clean Pyro)" value="${esc(this.shardNameDraft)}" />
            <button type="button" class="ss-btn ss-btn-accent" data-srv-action="rename_shard">Name shard</button>
          </div>
          <div class="ss-srv-inline-group">
            <input id="ss-srv-cooldown-label" type="text" class="ss-input ss-srv-cd-label" placeholder="Cooldown note (optional)" value="${esc(this.cooldownLabelDraft)}" />
            <input id="ss-srv-cooldown-mins" type="number" min="1" max="1440" class="ss-input ss-srv-cd-mins" value="${esc(this.cooldownMinutesDraft)}" />
            <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-srv-action="preset_cooldown" data-srv-mins="30">30m</button>
            <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-srv-action="preset_cooldown" data-srv-mins="60">60m</button>
            <button type="button" class="ss-btn ss-btn-default" data-srv-action="set_cooldown">Set cooldown</button>
          </div>
        </div>
      </div>
    `;
  }

  private renderLiveTelemetry(): void {
    const host = this.root.querySelector<HTMLElement>('#ss-srv-telemetry');
    if (!host) return;
    const telemetry = this.state?.sc_telemetry;
    if (!telemetry?.connected) {
      host.innerHTML = `
        <section class="ss-srv-subcard ss-srv-live-telemetry" aria-label="Live game telemetry">
          <div class="ss-srv-subhead-row"><span class="ss-srv-subhead">LIVE GAME TELEMETRY</span><span class="ss-srv-pill is-muted">Not connected</span></div>
          <div class="ss-muted-text">Enable Game Telemetry in Star Citizen and save its passphrase in SynthScan settings to show live player and vehicle state.</div>
        </section>`;
      return;
    }

    const player = telemetry.player_name ? [
      ['Pilot', telemetry.player_name],
      telemetry.role ? ['Seat role', telemetry.role] : null,
      telemetry.credit_balance != null ? ['Balance', `${Math.round(telemetry.credit_balance).toLocaleString()} aUEC`] : null,
      telemetry.crime_stat != null ? ['CrimeStat', String(telemetry.crime_stat)] : null,
      telemetry.jurisdiction ? ['Jurisdiction', telemetry.jurisdiction] : null,
      telemetry.armistice_zone != null ? ['Armistice', telemetry.armistice_zone ? 'Active' : 'No'] : null,
    ].filter((row): row is string[] => row !== null) : [];
    const vitals = Object.entries(telemetry.vitals ?? {})
      .filter(([, value]) => value && typeof value.current === 'number')
      .map(([key, value]) => [key.replace(/_/g, ' '), `${Number(value.current).toFixed(0)}${typeof value.maximum === 'number' && value.maximum > 0 ? ` / ${Number(value.maximum).toFixed(0)}` : ''}`]);
    const vehicle = telemetry.vehicle;
    const ship = vehicle?.name ? [
      ['Ship', vehicle.name],
      vehicle.mode ? ['Mode', vehicle.mode] : null,
      typeof vehicle.health === 'number' ? ['Health', vehicle.health.toFixed(2)] : null,
      typeof vehicle.shields?.level === 'number' ? ['Shields', vehicle.shields.level.toFixed(2)] : null,
      typeof vehicle.speed === 'number' ? ['Speed', vehicle.speed.toFixed(1)] : null,
      typeof vehicle.altitude === 'number' ? ['Altitude', vehicle.altitude.toFixed(0)] : null,
      typeof vehicle.heading === 'number' ? ['Heading', `${vehicle.heading.toFixed(0)}°`] : null,
      vehicle.quantum ? ['Quantum travel', vehicle.quantum] : null,
      vehicle.destination ? ['Destination', vehicle.destination] : null,
      vehicle.gear ? ['Landing gear', vehicle.gear] : null,
      vehicle.vtol ? ['VTOL', vehicle.vtol] : null,
      ...(vehicle.alerts ?? []).map((alert) => ['Alert', alert]),
    ].filter((row): row is string[] => row !== null) : [];
    const contract = telemetry.contract;
    const facts = (rows: string[][]) => rows.map(([label, value]) => `<div><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join('');
    const sections = [
      player.length ? `<div class="ss-srv-telemetry-group"><span class="ss-srv-telemetry-label">PLAYER</span><div class="ss-srv-telemetry-grid">${facts(player)}</div></div>` : '',
      vitals.length ? `<div class="ss-srv-telemetry-group"><span class="ss-srv-telemetry-label">VITALS</span><div class="ss-srv-telemetry-grid">${facts(vitals)}</div></div>` : '',
      ship.length ? `<div class="ss-srv-telemetry-group"><span class="ss-srv-telemetry-label">VEHICLE</span><div class="ss-srv-telemetry-grid">${facts(ship)}</div></div>` : '',
      contract ? `<div class="ss-srv-telemetry-contract"><span class="ss-srv-telemetry-label">TRACKED CONTRACT</span><strong>${esc(contract.title || 'Active')}</strong>${contract.objective ? `<span>${esc(contract.objective)}</span>` : ''}${contract.total != null ? `<span>${esc(contract.completed ?? 0)} / ${esc(contract.total)} objectives</span>` : ''}</div>` : '',
    ].filter(Boolean).join('');
    host.innerHTML = `
      <section class="ss-srv-subcard ss-srv-live-telemetry" aria-label="Live game telemetry">
        <div class="ss-srv-subhead-row"><span class="ss-srv-subhead">LIVE GAME TELEMETRY</span><span class="ss-srv-pill is-live">Connected · local</span></div>
        ${sections || '<div class="ss-muted-text">Connected; this frame has no player or vehicle fields.</div>'}
        <div class="ss-muted-text">Live fields from the game client. Missing fields are omitted; this is not a shard population or account census.</div>
      </section>`;
  }

  private renderToolbar(): void {
    const toolbar = this.root.querySelector<HTMLElement>('#ss-srv-toolbar');
    if (!toolbar) return;
    if (document.activeElement?.id === 'ss-srv-query' && toolbar.children.length > 0) {
      return;
    }
    const log = this.state?.session_log;
    const regions = log?.regions ?? [];
    const total = log?.total ?? 0;
    const count = log?.count ?? 0;

    toolbar.innerHTML = `
      <div class="ss-card ss-srv-toolbar-card">
        <div class="ss-srv-filter-row">
          <div class="ss-srv-field ss-srv-field-grow">
            <label for="ss-srv-query">Search visits</label>
            <input id="ss-srv-query" type="search" class="ss-input" placeholder="Shard name, ID, location, notes, pilot…" value="${esc(this.query)}" />
          </div>
          <div class="ss-srv-field">
            <label for="ss-srv-region">Region</label>
            <select id="ss-srv-region" class="ss-select">
              <option value="">All regions</option>
              ${regions.map((r) => `<option value="${esc(r)}" ${r.toLowerCase() === this.region.toLowerCase() ? 'selected' : ''}>${esc(r.toUpperCase())}</option>`).join('')}
            </select>
          </div>
          <div class="ss-srv-field">
            <label for="ss-srv-date-from">From</label>
            <input id="ss-srv-date-from" type="date" class="ss-input" value="${esc(this.dateFrom)}" />
          </div>
          <div class="ss-srv-field">
            <label for="ss-srv-date-to">Through</label>
            <input id="ss-srv-date-to" type="date" class="ss-input" value="${esc(this.dateTo)}" />
          </div>
          <div class="ss-srv-filter-btns">
            <button type="button" class="ss-btn ss-btn-accent" data-srv-action="apply_filters">Filter</button>
            <button type="button" class="ss-btn ss-btn-default" data-srv-action="clear_filters">Clear</button>
          </div>
        </div>
        <div class="ss-srv-meta-row">
          <div class="ss-muted-text">
            Showing <strong>${count}</strong> matching visit${count === 1 ? '' : 's'} of <strong>${total}</strong> total
            ${this.state?.note ? ` · <span class="ss-srv-note-status">${esc(this.state.note)}</span>` : ''}
          </div>
          <div class="ss-srv-export-btns">
            <button type="button" class="ss-btn ss-btn-default" data-srv-action="export_csv">Export CSV…</button>
            <button type="button" class="ss-btn ss-btn-default" data-srv-action="export_json">Export JSON…</button>
          </div>
        </div>
      </div>
    `;
  }

  private renderListPane(): void {
    const pane = this.root.querySelector<HTMLElement>('#ss-srv-list-pane');
    if (!pane) return;
    const rows = this.state?.session_rows ?? [];
    const log = this.state?.session_log;
    const offset = log?.offset ?? 0;
    const count = log?.count ?? rows.length;
    const tz = log?.timezone ?? 'Local time';

    const rowsHtml = rows.length === 0
      ? `<div class="ss-srv-empty">No shard visits match these filters. Clear filters or join a Star Citizen shard.</div>`
      : rows.map((row) => {
          const isSelected = row.id === this.selectedId;
          const reports = row.interdiction_reports ?? 0;
          const locs = row.locations?.length ?? 0;
          const hasNote = Boolean(row.notes && row.notes.trim());
          return `
            <button type="button" class="ss-srv-row ${isSelected ? 'is-selected' : ''}" data-srv-select="${esc(row.id)}">
              <div class="ss-srv-row-top">
                <span class="ss-srv-row-name">${esc(row.name)}</span>
                <div class="ss-srv-row-badges">
                  <span class="ss-srv-pill is-region">${esc(row.region || row.kind || 'PU')}</span>
                  <span class="ss-srv-pill ${statusPillClass(row.status, row.is_active)}">${esc(row.status)}</span>
                </div>
              </div>
              <div class="ss-srv-row-mid">
                <span>${esc(row.joined_local)}</span>
                <span>· ${esc(row.duration)}</span>
                <span>· ${esc(row.visit)}</span>
              </div>
              <div class="ss-srv-row-meta">
                <code>Shard ${esc(row.shard_short || row.shard_id)}</code>
                ${locs > 0 ? `<span>${locs} location${locs === 1 ? '' : 's'}</span>` : ''}
                ${reports > 0 ? `<span class="ss-srv-pill is-warn">${reports} interdiction${reports === 1 ? '' : 's'}</span>` : ''}
                ${hasNote ? '<span class="ss-srv-pill is-accent">Note</span>' : ''}
              </div>
            </button>
          `;
        }).join('');

    pane.innerHTML = `
      <div class="ss-srv-pane-head">
        <span class="ss-section-heading">SHARD VISITS</span>
        <span class="ss-muted-text">${rows.length > 0 ? `${offset + 1}–${offset + rows.length} of ${count}` : '0 results'} · ${esc(tz)}</span>
      </div>
      <div class="ss-srv-list-scroll">
        ${rowsHtml}
      </div>
      <div class="ss-srv-pager">
        <button type="button" class="ss-btn ss-btn-default" data-srv-action="prev_page" ${offset <= 0 ? 'disabled' : ''}>← Previous</button>
        <button type="button" class="ss-btn ss-btn-default" data-srv-action="next_page" ${offset + 100 >= count ? 'disabled' : ''}>Next →</button>
      </div>
    `;
  }

  private renderDetailPane(): void {
    const pane = this.root.querySelector<HTMLElement>('#ss-srv-detail-pane');
    if (!pane) return;
    if (document.activeElement?.id === 'ss-srv-note-editor' && pane.children.length > 0) {
      return;
    }

    const row = (this.state?.session_rows ?? []).find((r) => r.id === this.selectedId);
    if (!row) {
      pane.innerHTML = `
        <div class="ss-srv-empty">
          <div class="ss-section-heading">VISIT DETAILS</div>
          <p class="ss-muted-text">Select any shard visit on the left to inspect join/exit times, visited locations, interdiction reports, and session notes.</p>
        </div>
      `;
      return;
    }

    const locations: ServerHistoryLocation[] = row.locations ?? [];
    const encounters = row.encounters ?? [];
    const reminders = row.reminders ?? [];
    const avgFps = row.telemetry?.avg_sfps;
    const fpsSamples = row.telemetry?.sfps_samples ?? 0;
    const liveFps = this.state?.server_fps;
    const liveAvgFps = this.state?.server_fps_avg ?? avgFps;

    pane.innerHTML = `
      <div class="ss-srv-detail-scroll">
        <div class="ss-srv-detail-head">
          <div>
            <div class="ss-srv-eyebrow">${esc(row.region_display || row.region)} · ${esc(row.visit)}</div>
            <h2 class="ss-srv-detail-title">${esc(row.name)}</h2>
            <div class="ss-srv-detail-id"><code>${esc(row.full_shard_id || 'Unknown shard ID')}</code></div>
          </div>
          <span class="ss-srv-pill ${statusPillClass(row.status, row.is_active)}">${esc(row.status)}</span>
        </div>

        ${reminders.length > 0 ? `
          <div class="ss-srv-subcard ss-srv-alert-card">
            <div class="ss-srv-subhead">ACTIVE SHARD REMINDERS</div>
            <div class="ss-srv-chip-row">
              ${reminders.map((r) => `<span class="ss-srv-pill is-amber">${esc(r.label)}</span>`).join('')}
            </div>
          </div>
        ` : ''}

        <div class="ss-srv-facts-grid">
          <div class="ss-srv-fact">
            <span class="ss-srv-fact-label">Joined</span>
            <strong>${esc(row.joined_local)}</strong>
            <span class="ss-muted-text">${esc(row.join_source || 'Observed')}</span>
          </div>
          <div class="ss-srv-fact">
            <span class="ss-srv-fact-label">Left</span>
            <strong>${esc(row.left_local)}</strong>
            <span class="ss-muted-text">${esc(row.leave_source || 'Unknown')}</span>
          </div>
          <div class="ss-srv-fact">
            <span class="ss-srv-fact-label">Duration</span>
            <strong>${esc(row.duration)}</strong>
            <span class="ss-muted-text">${row.end_reason ? `Reason: ${esc(row.end_reason)}` : 'No exit reason'}</span>
          </div>
          <div class="ss-srv-fact">
            <span class="ss-srv-fact-label">PC Observation History</span>
            <strong>${row.observation ? `${row.observation.visits} visit${row.observation.visits === 1 ? '' : 's'}` : `${row.shard_recorded_visits ?? 1} visit`}</strong>
            <span class="ss-muted-text">${row.observation ? `First: ${esc(row.observation.first_recorded_local)}` : 'No earlier history'}</span>
          </div>
        </div>

        <details class="ss-srv-subcard ss-srv-fps-details" open>
          <summary class="ss-srv-subhead-row">
            <span class="ss-srv-subhead">SERVER FPS</span>
            <span class="ss-srv-fps-summary">${liveFps != null ? `Live ${Number(liveFps).toFixed(1)} FPS` : avgFps != null ? `Avg ${Number(avgFps).toFixed(1)} FPS` : 'No samples yet'}</span>
          </summary>
          <div class="ss-srv-fps-grid">
            <div><span>Current</span><strong>${liveFps != null ? `${Number(liveFps).toFixed(1)} FPS` : '—'}</strong></div>
            <div><span>Session average</span><strong>${liveAvgFps != null ? `${Number(liveAvgFps).toFixed(1)} FPS` : '—'}</strong></div>
            <div><span>Samples</span><strong>${fpsSamples.toLocaleString()}</strong></div>
          </div>
          <div class="ss-muted-text">Average covers this recorded shard visit. Live telemetry updates while you remain connected.</div>
        </details>

        ${row.exit_upper_bound_local || row.last_confirmed_local || row.prior_visit ? `
          <div class="ss-srv-subcard">
            <div class="ss-srv-subhead">TIMELINE EVIDENCE</div>
            <div class="ss-srv-kv-list">
              ${row.last_confirmed_local ? `<div><span>Last confirmed active</span><strong>${esc(row.last_confirmed_local)}</strong></div>` : ''}
              ${row.exit_upper_bound_local ? `<div><span>Exited before next join</span><strong>${esc(row.exit_upper_bound_local)}</strong></div>` : ''}
              ${row.prior_visit ? `<div><span>Previous visit to this shard</span><strong>${esc(row.prior_visit.joined_local)} → ${esc(row.prior_visit.left_local)}</strong></div>` : ''}
              ${row.observation?.explanation ? `<div class="ss-srv-note-muted">${esc(row.observation.explanation)}</div>` : ''}
            </div>
          </div>
        ` : ''}

        <div class="ss-srv-subcard">
          <div class="ss-srv-subhead">NAMED LOCATIONS OBSERVED (${locations.length})</div>
          ${locations.length === 0
            ? '<div class="ss-muted-text">No named locations logged during this visit.</div>'
            : `<div class="ss-srv-loc-list">
                ${locations.map((loc) => `
                  <div class="ss-srv-loc-chip">
                    <strong>${esc(loc.name)}</strong>
                    ${loc.observed_local ? `<span>${esc(loc.observed_local.split(' ')[1] || loc.observed_local)}</span>` : ''}
                  </div>
                `).join('')}
              </div>`
          }
        </div>

        ${encounters.length > 0 ? `
          <div class="ss-srv-subcard ss-srv-danger-card">
            <div class="ss-srv-subhead">INTERDICTION REPORTS (${encounters.length})</div>
            <div class="ss-srv-chip-row">
              ${encounters.map((enc) => `<span class="ss-srv-pill is-warn">${esc(enc.target)} · ${esc(enc.observed_local || enc.observed_utc || '')}</span>`).join('')}
            </div>
          </div>
        ` : ''}

        <div class="ss-srv-subcard">
          <div class="ss-srv-subhead-row">
            <span class="ss-srv-subhead">SESSION NOTES</span>
            ${this.noteDirty ? '<span class="ss-srv-pill is-amber">Unsaved edits</span>' : ''}
          </div>
          <textarea id="ss-srv-note-editor" class="ss-textarea ss-srv-note-editor" rows="4" placeholder="Note server health, desync, active haulers, org op details…">${esc(this.noteDraft)}</textarea>
          <div class="ss-srv-note-actions">
            <button type="button" class="ss-btn ss-btn-accent" data-srv-action="save_note">Save session note</button>
          </div>
        </div>
      </div>
    `;
  }
}
