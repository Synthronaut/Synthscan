import type {
  BookmarkBodyOption,
  BookmarkEntry,
  BookmarksWorkspaceState,
  DesktopBridge,
} from './bridge';

export interface BookmarksViewCallbacks {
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

function compassSvg(bearingDeg: number | null | undefined): string {
  if (bearingDeg === null || bearingDeg === undefined || !Number.isFinite(bearingDeg)) {
    return '';
  }
  const b = ((bearingDeg % 360) + 360) % 360;
  return `
    <svg class="ss-bm-compass" viewBox="0 0 84 84" aria-hidden="true">
      <circle cx="42" cy="42" r="36" fill="none" stroke="rgba(148,176,204,0.22)" stroke-width="2" />
      <text x="42" y="14" text-anchor="middle" class="ss-bm-compass-n">N</text>
      <g transform="rotate(${b.toFixed(1)} 42 42)">
        <polygon points="42,16 48,44 42,39 36,44" fill="#62ccff" />
        <polygon points="42,68 46,44 42,39 38,44" fill="rgba(148,176,204,0.35)" />
      </g>
      <circle cx="42" cy="42" r="3.5" fill="#eef3f7" />
    </svg>
  `;
}

export class BookmarksViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: BookmarksViewCallbacks;

  private state: BookmarksWorkspaceState | null = null;
  private selectedBodyId = '';
  private nameDraft = 'Rock bookmark';
  private standOffDraft = '0';
  private draftDirty = false;
  private lastSignature = '';

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: BookmarksViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderShell();
  }

  public update(ws?: BookmarksWorkspaceState | null): void {
    this.state = ws ?? {};
    const bodies = this.state.bodies ?? [];
    const marks = this.state.marks ?? [];
    const chosen = marks.find((m) => m.id === this.state?.selected);

    if (!this.selectedBodyId || !bodies.some((b) => b.id === this.selectedBodyId)) {
      this.selectedBodyId = chosen?.body_id || bodies[0]?.id || '';
    } else if (chosen && !this.draftDirty) {
      this.selectedBodyId = chosen.body_id;
    }

    const sig = JSON.stringify({
      bodiesCount: bodies.length,
      selected: this.state.selected,
      armed: this.state.armed,
      guidance: this.state.guidance,
      message: this.state.message,
      rev: this.state.revision,
      marks: marks.map((m) => [m.id, m.name, m.body_id, m.rotation_check?.passed, m.imported]),
    });
    if (sig !== this.lastSignature) {
      this.lastSignature = sig;
      this.renderBody();
    } else if (this.state.armed && this.state.capture_until) {
      this.updateCountdown();
    }
  }

  private renderShell(): void {
    this.root.innerHTML = `<div class="ss-bm-shell" id="ss-bm-body"></div>`;

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      const rowBtn = target.closest<HTMLButtonElement>('[data-bm-select]');
      if (rowBtn) {
        const id = rowBtn.dataset.bmSelect ?? '';
        if (id) {
          this.draftDirty = false;
          void this.bridge.sendCommand({ action: 'nav_select', bookmark_id: id });
        }
        return;
      }

      const btn = target.closest<HTMLButtonElement>('[data-bm-action]');
      if (!btn || btn.disabled) return;
      const act = btn.dataset.bmAction ?? '';
      if (act === 'back_tools') {
        void this.bridge.sendCommand({ action: 'navigate', page: 'mining_tools' });
      } else if (act === 'open_diary') {
        void this.bridge.sendCommand({ action: 'navigate', page: 'diary' });
      } else if (act === 'arm_mark' || act === 'arm_check' || act === 'arm_current') {
        const role = act === 'arm_mark' ? 'mark' : act === 'arm_check' ? 'check' : 'current';
        if (!this.selectedBodyId) {
          this.callbacks.onNotice?.('Select a body / coordinate model first.');
          return;
        }
        this.draftDirty = false;
        void this.bridge.sendCommand({
          action: 'nav_arm',
          body_id: this.selectedBodyId,
          role,
          name: this.nameDraft.trim() || 'Rock bookmark',
          stand_off_m: this.standOffDraft.trim() || '0',
        });
      } else if (act === 'cancel_capture') {
        void this.bridge.sendCommand({ action: 'nav_cancel' });
      } else if (act === 'export_mark') {
        void this.bridge.sendCommand({ action: 'nav_export' });
      } else if (act === 'import_mark') {
        void this.bridge.sendCommand({ action: 'nav_import' });
      } else if (act === 'delete_mark') {
        void this.bridge.sendCommand({ action: 'nav_delete' });
      }
    });

    this.root.addEventListener('change', (ev) => {
      const el = ev.target as HTMLSelectElement | null;
      if (el?.id === 'ss-bm-body-select') {
        this.selectedBodyId = el.value;
        this.draftDirty = true;
      }
    });

    this.root.addEventListener('input', (ev) => {
      const el = ev.target as HTMLInputElement | null;
      if (!el) return;
      if (el.id === 'ss-bm-name') {
        this.nameDraft = el.value;
        this.draftDirty = true;
      } else if (el.id === 'ss-bm-standoff') {
        this.standOffDraft = el.value;
        this.draftDirty = true;
      }
    });

    this.renderBody();
  }

  private updateCountdown(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-bm-armed-pill');
    if (!el || !this.state?.capture_until) return;
    const rem = Math.max(0, Math.round(this.state.capture_until - Date.now() / 1000));
    el.textContent = `ARMED · ${rem}s`;
  }

  private renderBody(): void {
    const bodyEl = this.root.querySelector<HTMLElement>('#ss-bm-body');
    if (!bodyEl) return;

    const focusedId = document.activeElement?.id;
    const preserveInputs = focusedId === 'ss-bm-name' || focusedId === 'ss-bm-standoff';

    const s = this.state ?? {};
    const bodies: BookmarkBodyOption[] = s.bodies ?? [];
    const marks: BookmarkEntry[] = s.marks ?? [];
    const selectedMark = marks.find((m) => m.id === s.selected) ?? null;
    const remSec = s.armed && s.capture_until
      ? Math.max(0, Math.round(s.capture_until - Date.now() / 1000))
      : 0;
    const g = s.guidance;

    const nameVal = preserveInputs
      ? (this.root.querySelector<HTMLInputElement>('#ss-bm-name')?.value ?? this.nameDraft)
      : this.nameDraft;
    const standOffVal = preserveInputs
      ? (this.root.querySelector<HTMLInputElement>('#ss-bm-standoff')?.value ?? this.standOffDraft)
      : this.standOffDraft;

    bodyEl.innerHTML = `
      <div class="ss-bm-header-bar">
        <div class="ss-bm-nav-btns">
          <button type="button" class="ss-btn ss-btn-default" data-bm-action="back_tools">← Ore Finder</button>
          <button type="button" class="ss-btn ss-btn-default" data-bm-action="open_diary">Mining Diary →</button>
        </div>
        <span id="ss-bm-armed-pill" class="ss-srv-pill ${s.armed ? 'is-live' : 'is-muted'}">
          ${s.armed ? `ARMED · ${remSec}s` : 'CAPTURE IDLE'}
        </span>
      </div>

      <div class="ss-card ss-bm-arm-card">
        <div class="ss-set-head-row">
          <div>
            <div class="ss-section-heading">ARM POSITION CAPTURE (/SHOWLOCATION)</div>
            <div class="ss-muted-text">Arm an action below, type <code>/showlocation</code> in game chat, and press Enter. Stay parked 30s+ between steps 1 and 2.</div>
          </div>
          ${s.armed ? '<button type="button" class="ss-btn ss-btn-default" data-bm-action="cancel_capture">Cancel capture</button>' : ''}
        </div>

        <div class="ss-bm-form-grid">
          <div class="ss-diary-field">
            <label for="ss-bm-body-select">Body / coordinate model</label>
            <select id="ss-bm-body-select" class="ss-select">
              ${bodies.length === 0 ? '<option value="">Loading bodies…</option>' : ''}
              ${bodies.map((b) => `<option value="${esc(b.id)}" ${b.id === this.selectedBodyId ? 'selected' : ''}>${esc(b.system)} · ${esc(b.name)}</option>`).join('')}
            </select>
          </div>
          <div class="ss-diary-field">
            <label for="ss-bm-name">Bookmark name</label>
            <input id="ss-bm-name" type="text" class="ss-input" value="${esc(nameVal)}" placeholder="Rock / cluster label" />
          </div>
          <div class="ss-diary-field">
            <label for="ss-bm-standoff">Ship-to-rock uncertainty (m)</label>
            <input id="ss-bm-standoff" type="number" min="0" max="100000" class="ss-input" value="${esc(standOffVal)}" />
          </div>
        </div>

        <div class="ss-bm-step-btns">
          <button type="button" class="ss-btn ss-btn-accent" data-bm-action="arm_mark">1. Arm new bookmark</button>
          <button type="button" class="ss-btn ss-btn-default" data-bm-action="arm_check" ${selectedMark ? '' : 'disabled'}>2. Arm stationary check</button>
          <button type="button" class="ss-btn ss-btn-default" data-bm-action="arm_current" ${selectedMark ? '' : 'disabled'}>3. Arm current fix</button>
        </div>

        ${s.message ? `<div class="ss-set-status-banner">${esc(s.message)}</div>` : ''}
      </div>

      <div class="ss-srv-workspace">
        <div class="ss-card ss-srv-list-pane">
          <div class="ss-srv-pane-head">
            <span class="ss-section-heading">SAVED BOOKMARKS (${marks.length})</span>
            <div class="ss-diary-list-actions">
              <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-bm-action="import_mark">Import…</button>
              <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-bm-action="export_mark" ${selectedMark ? '' : 'disabled'}>Export…</button>
              <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn ss-btn-danger" data-bm-action="delete_mark" ${selectedMark ? '' : 'disabled'}>Delete</button>
            </div>
          </div>

          <div class="ss-srv-list-scroll">
            ${marks.length === 0
              ? '<div class="ss-srv-empty">No saved rock bookmarks yet. Arm step 1 above and run <code>/showlocation</code> in game.</div>'
              : marks.map((m) => {
                  const isSel = m.id === s.selected;
                  const passed = m.rotation_check?.passed;
                  const badge = passed === true
                    ? '<span class="ss-srv-pill is-live">Check passed</span>'
                    : passed === false
                      ? '<span class="ss-srv-pill is-warn">Check failed</span>'
                      : m.imported
                        ? '<span class="ss-srv-pill is-amber">Imported</span>'
                        : '<span class="ss-srv-pill is-muted">Needs check</span>';
                  return `
                    <button type="button" class="ss-srv-row ${isSel ? 'is-selected' : ''}" data-bm-select="${esc(m.id)}">
                      <div class="ss-srv-row-top">
                        <span class="ss-srv-row-name">${esc(m.name)}</span>
                        ${badge}
                      </div>
                      <div class="ss-srv-row-mid">
                        <span>${esc(m.body_id)}</span>
                        <span>· Stand-off ${m.stand_off_m ?? 0} m</span>
                      </div>
                      <div class="ss-srv-row-meta">
                        <code>${esc(m.fix?.full_shard_id || 'Unknown shard')}</code>
                      </div>
                    </button>
                  `;
                }).join('')}
          </div>
        </div>

        <div class="ss-card ss-srv-detail-pane">
          ${!selectedMark ? `
            <div class="ss-srv-empty">
              <div class="ss-section-heading">RETURN GUIDANCE</div>
              <p class="ss-muted-text">Space tests measure straight-line range only. Planetary/moon surface bookmarks account for body rotation after a stationary check.</p>
            </div>
          ` : `
            <div class="ss-srv-detail-scroll">
              <div class="ss-srv-detail-head">
                <div>
                  <div class="ss-srv-eyebrow">${esc(selectedMark.body_id)}</div>
                  <h2 class="ss-srv-detail-title">${esc(selectedMark.name)}</h2>
                  <div class="ss-srv-detail-id"><code>${esc(selectedMark.fix?.full_shard_id || '')}</code></div>
                </div>
                ${g && typeof g.bearing_deg === 'number' ? compassSvg(g.bearing_deg) : ''}
              </div>

              <div class="ss-srv-facts-grid">
                <div class="ss-srv-fact">
                  <span class="ss-srv-fact-label">Stand-off Offset</span>
                  <strong>${Number(selectedMark.stand_off_m ?? 0).toFixed(1)} m</strong>
                </div>
                <div class="ss-srv-fact">
                  <span class="ss-srv-fact-label">Stationary Check</span>
                  <strong>${selectedMark.rotation_check ? `${selectedMark.rotation_check.error_m.toFixed(1)} m error` : 'Not run yet'}</strong>
                  <span class="ss-muted-text">${selectedMark.rotation_check ? (selectedMark.rotation_check.passed ? 'Passed' : 'Failed (>25 m)') : 'Arm step 2 after 30s'}</span>
                </div>
              </div>

              ${g ? (
                g.unavailable
                  ? `<div class="ss-set-warn">${esc(g.unavailable)}</div>`
                  : `
                    <div class="ss-srv-subcard ss-bm-guide-card">
                      <div class="ss-srv-subhead">LIVE RETURN VECTOR</div>
                      <div class="ss-srv-facts-grid">
                        <div class="ss-srv-fact">
                          <span class="ss-srv-fact-label">Straight Range</span>
                          <strong>${g.distance_m !== undefined ? `${Math.round(g.distance_m).toLocaleString()} m` : '—'}</strong>
                          ${g.surface_m !== undefined ? `<span class="ss-muted-text">Surface arc: ${Math.round(g.surface_m).toLocaleString()} m</span>` : ''}
                        </div>
                        <div class="ss-srv-fact">
                          <span class="ss-srv-fact-label">Compass Bearing</span>
                          <strong>${typeof g.bearing_deg === 'number' ? `${g.bearing_deg.toFixed(1)}°` : 'Space (no bearing)'}</strong>
                          ${typeof g.target_height_delta_m === 'number' ? `<span class="ss-muted-text">Alt Δ: ${g.target_height_delta_m >= 0 ? '+' : ''}${Math.round(g.target_height_delta_m)} m</span>` : ''}
                        </div>
                        <div class="ss-srv-fact">
                          <span class="ss-srv-fact-label">Fix Age</span>
                          <strong>${g.fix_age_s !== undefined ? `${Math.round(g.fix_age_s)}s` : '0s'}</strong>
                          <span class="ss-muted-text">Fixes expire after 15s</span>
                        </div>
                      </div>
                      ${g.status ? `<div class="ss-muted-text">${esc(g.status)}</div>` : ''}
                    </div>
                  `
              ) : `
                <div class="ss-srv-subcard">
                  <div class="ss-srv-subhead">HOW TO NAVIGATE BACK</div>
                  <div class="ss-muted-text">1. Stay parked 30s+ and run <strong>2. Arm stationary check</strong>.<br/>2. When returning, click <strong>3. Arm current fix</strong> and paste <code>/showlocation</code> in chat for range &amp; compass bearing.</div>
                </div>
              `}
            </div>
          `}
        </div>
      </div>
    `;
  }
}
