import type {
  DesktopBridge,
  DiaryEntry,
  DiaryEntryKind,
  DiaryRecordSummary,
  DiaryWorkspaceState,
} from './bridge';

export interface DiaryViewCallbacks {
  onNotice?: (message: string) => void;
}

const KIND_LABELS: [DiaryEntryKind, string][] = [
  ['scanned', 'Rock scanned'],
  ['mined', 'Rock mined · confirmed'],
  ['haul', 'Collected haul · confirmed'],
  ['refined', 'Refined output · confirmed'],
  ['sale', 'Completed sale · confirmed'],
  ['trip', 'Trip / memory'],
];

const SORT_MODES = ['Recent', 'Rock mass', 'Haul SCU', 'Sale proceeds', 'Quality'];

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function nowIsoUtc(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function emptyDraft(): DiaryEntry {
  return {
    id: '',
    kind: 'scanned',
    title: '',
    occurred_at: nowIsoUtc(),
    material: '',
    mass_kg: '',
    quality: '',
    system: '',
    location: '',
    ship: '',
    patch: '',
    scu: '',
    proceeds: '',
    crew: '',
    notes: '',
    screenshot: '',
  };
}

function formatNumVal(v: number | string | null | undefined): string {
  if (v === null || v === undefined || v === '') return '';
  return String(v);
}

export class DiaryViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: DiaryViewCallbacks;

  private state: DiaryWorkspaceState | null = null;
  private query = '';
  private systemFilter = '';
  private patchFilter = '';
  private sortMode = 'Recent';
  private offset = 0;

  private selectedIds = new Set<string>();
  private draft: DiaryEntry = emptyDraft();
  private dirty = false;
  private shareModalOpen = false;
  private lastCommandId = '';
  private lastScreenshotSeq = 0;

  private shareName = '';
  private shareLocation = true;
  private shareCrew = true;
  private shareNotes = true;
  private shareValue = true;
  private shareScreenshot = true;

  private lastSignature = '';

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: DiaryViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderShell();
  }

  public update(ws?: DiaryWorkspaceState | null): void {
    this.state = ws ?? {};
    const diary = this.state.diary;

    if (
      this.state.picked_screenshot_seq &&
      this.state.picked_screenshot_seq !== this.lastScreenshotSeq
    ) {
      this.lastScreenshotSeq = this.state.picked_screenshot_seq;
      if (this.state.picked_screenshot) {
        this.draft.screenshot = this.state.picked_screenshot;
        this.dirty = true;
      }
    }

    const res = this.state.diary_result;
    if (res?.command_id && res.command_id !== this.lastCommandId) {
      this.lastCommandId = res.command_id;
      if (res.note) {
        this.callbacks.onNotice?.(res.note);
      }
      if (!res.error && res.entry?.id) {
        this.draft = { ...res.entry };
        this.dirty = false;
      }
      if (!res.error && this.state.preview_data_url) {
        this.shareModalOpen = true;
      }
    }

    if (!this.dirty && this.draft.id) {
      const updated = (diary?.rows ?? []).find((r) => r.id === this.draft.id)?.entry;
      if (updated) {
        this.draft = { ...updated };
      }
    }

    const sig = JSON.stringify({
      rev: diary?.revision,
      count: diary?.count,
      offset: diary?.offset,
      systems: diary?.systems,
      patches: diary?.patches,
      records: (diary?.records ?? []).map((r) => [r.label, r.value, r.id]),
      rows: (diary?.rows ?? []).map((r) => [r.id, r.name, r.kind, r.category, r.entry?.updated_at]),
      autoLog: this.state.auto_log,
      resultId: res?.command_id,
      resultErr: res?.error,
      preview: Boolean(this.state.preview_data_url),
      note: this.state.note,
    });

    if (sig !== this.lastSignature) {
      this.lastSignature = sig;
      this.renderAll();
    }
  }

  private renderShell(): void {
    this.root.innerHTML = `
      <div class="ss-diary-shell">
        <div id="ss-diary-top"></div>
        <div id="ss-diary-controls"></div>
        <div class="ss-diary-workspace">
          <div id="ss-diary-list-pane" class="ss-card ss-diary-list-pane"></div>
          <div id="ss-diary-editor-pane" class="ss-card ss-diary-editor-pane"></div>
        </div>
        <div id="ss-diary-preview-modal"></div>
      </div>
    `;

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      const checkInput = target.closest<HTMLInputElement>('[data-diary-check]');
      if (checkInput) {
        ev.stopPropagation();
        const id = checkInput.dataset.diaryCheck ?? '';
        if (checkInput.checked) this.selectedIds.add(id);
        else this.selectedIds.delete(id);
        this.updateMergeButton();
        return;
      }

      const recBtn = target.closest<HTMLButtonElement>('[data-diary-record-id]');
      if (recBtn) {
        const id = recBtn.dataset.diaryRecordId ?? '';
        const rec = (this.state?.diary?.records ?? []).find((r) => r.id === id);
        if (rec?.entry) {
          this.loadEntry(rec.entry);
        }
        return;
      }

      const rowEl = target.closest<HTMLElement>('[data-diary-row-id]');
      if (rowEl && !target.closest('input')) {
        const id = rowEl.dataset.diaryRowId ?? '';
        const row = (this.state?.diary?.rows ?? []).find((r) => r.id === id);
        if (row?.entry) {
          this.loadEntry(row.entry);
        }
        return;
      }

      const btn = target.closest<HTMLButtonElement>('[data-diary-action]');
      if (!btn || btn.disabled) return;
      const act = btn.dataset.diaryAction ?? '';
      if (act === 'open_bookmarks') {
        void this.bridge.sendCommand({ action: 'navigate', page: 'bookmarks' });
      } else if (act === 'apply_filters') {
        this.sendView(0);
      } else if (act === 'prev_page') {
        this.sendView(Math.max(0, (this.state?.diary?.offset ?? 0) - 200));
      } else if (act === 'next_page') {
        const off = this.state?.diary?.offset ?? 0;
        const cnt = this.state?.diary?.count ?? 0;
        if (off + 200 < cnt) this.sendView(off + 200);
      } else if (act === 'new_entry') {
        this.draft = emptyDraft();
        this.dirty = false;
        this.renderListPane();
        this.renderEditorPane(true);
      } else if (act === 'merge_scans') {
        const ids = Array.from(this.selectedIds);
        if (ids.length < 2) {
          this.callbacks.onNotice?.('Check at least two scan entries first to merge them.');
          return;
        }
        void this.bridge.sendCommand({ action: 'diary_merge', entry_ids: ids });
        this.selectedIds.clear();
        this.callbacks.onNotice?.('Merging selected scan encounters…');
      } else if (act === 'delete_entry') {
        if (!this.draft.id) return;
        const delId = this.draft.id;
        this.selectedIds.delete(delId);
        this.draft = emptyDraft();
        this.dirty = false;
        void this.bridge.sendCommand({ action: 'diary_delete', entry_id: delId });
        this.renderListPane();
        this.renderEditorPane(true);
      } else if (act === 'save_entry') {
        this.saveDraft();
      } else if (act === 'pick_screenshot') {
        void this.bridge.sendCommand({ action: 'diary_pick_screenshot' });
      } else if (act === 'fill_now_iso') {
        this.draft.occurred_at = nowIsoUtc();
        this.dirty = true;
        this.renderEditorPane(true);
      } else if (act === 'share_preview' || act === 'share_png' || act === 'share_txt') {
        if (!this.draft.id || this.dirty) {
          this.callbacks.onNotice?.('Save the entry before creating a share card.');
          return;
        }
        const fmt = act === 'share_png' ? 'png' : act === 'share_txt' ? 'txt' : 'preview';
        void this.bridge.sendCommand({
          action: 'diary_share',
          entry_id: this.draft.id,
          export_kind: fmt,
          options: {
            name: this.shareName,
            location: this.shareLocation,
            crew: this.shareCrew,
            notes: this.shareNotes,
            value: this.shareValue,
            screenshot: this.shareScreenshot,
          },
        });
      } else if (act === 'close_preview') {
        this.shareModalOpen = false;
        this.renderPreviewModal();
      }
    });

    this.root.addEventListener('change', (ev) => {
      const el = ev.target as HTMLInputElement | HTMLSelectElement | null;
      if (!el) return;
      if (el.id === 'ss-diary-auto-log') {
        void this.bridge.sendCommand({
          action: 'diary_toggle_auto_log',
          enabled: (el as HTMLInputElement).checked,
        });
      } else if (el.id === 'ss-diary-system' || el.id === 'ss-diary-patch' || el.id === 'ss-diary-sort') {
        if (el.id === 'ss-diary-system') this.systemFilter = el.value;
        if (el.id === 'ss-diary-patch') this.patchFilter = el.value;
        if (el.id === 'ss-diary-sort') this.sortMode = el.value;
        this.sendView(0);
      } else if (el.id === 'ss-diary-kind') {
        this.draft.kind = el.value as DiaryEntryKind;
        this.dirty = true;
      } else if (el.dataset.diaryShareOpt) {
        const checked = (el as HTMLInputElement).checked;
        const opt = el.dataset.diaryShareOpt;
        if (opt === 'location') this.shareLocation = checked;
        else if (opt === 'crew') this.shareCrew = checked;
        else if (opt === 'notes') this.shareNotes = checked;
        else if (opt === 'value') this.shareValue = checked;
        else if (opt === 'screenshot') this.shareScreenshot = checked;
      }
    });

    this.root.addEventListener('input', (ev) => {
      const el = ev.target as HTMLInputElement | HTMLTextAreaElement | null;
      if (!el) return;
      if (el.id === 'ss-diary-query') {
        this.query = el.value;
      } else if (el.id === 'ss-diary-share-name') {
        this.shareName = el.value;
      } else if (el.dataset.diaryField) {
        const field = el.dataset.diaryField as keyof DiaryEntry;
        (this.draft as unknown as Record<string, unknown>)[field] = el.value;
        this.dirty = true;
      }
    });

    this.root.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' && (ev.target as HTMLElement)?.id === 'ss-diary-query') {
        ev.preventDefault();
        this.sendView(0);
      }
    });
  }

  private loadEntry(entry: DiaryEntry): void {
    this.draft = { ...entry };
    this.dirty = false;
    this.renderListPane();
    this.renderEditorPane(true);
  }

  private sendView(offset: number): void {
    this.offset = offset;
    void this.bridge.sendCommand({
      action: 'diary_view',
      query: this.query.trim(),
      system: this.systemFilter,
      patch: this.patchFilter,
      mode: this.sortMode,
      offset,
    });
  }

  private saveDraft(): void {
    const payload: DiaryEntry = {
      kind: this.draft.kind || 'scanned',
      title: this.draft.title ?? '',
      occurred_at: this.draft.occurred_at || nowIsoUtc(),
      material: this.draft.material ?? '',
      mass_kg: formatNumVal(this.draft.mass_kg),
      quality: formatNumVal(this.draft.quality),
      system: this.draft.system ?? '',
      location: this.draft.location ?? '',
      ship: this.draft.ship ?? '',
      patch: this.draft.patch ?? '',
      scu: formatNumVal(this.draft.scu),
      proceeds: formatNumVal(this.draft.proceeds),
      crew: this.draft.crew ?? '',
      notes: this.draft.notes ?? '',
      screenshot: this.draft.screenshot ?? '',
    };
    if (this.draft.id) {
      payload.id = this.draft.id;
    }
    void this.bridge.sendCommand({
      action: 'diary_save',
      entry: payload,
    });
    this.callbacks.onNotice?.('Saving mining memory…');
  }

  private renderAll(): void {
    this.renderTop();
    this.renderControls();
    this.renderListPane();
    this.renderEditorPane(false);
    this.renderPreviewModal();
  }

  private renderTop(): void {
    const top = this.root.querySelector<HTMLElement>('#ss-diary-top');
    if (!top) return;
    const records: DiaryRecordSummary[] = this.state?.diary?.records ?? [];
    const autoLog = this.state?.auto_log !== false;

    top.innerHTML = `
      <div class="ss-diary-head-bar">
        <div>
          <div class="ss-section-heading">PERSONAL MINING RECORDS</div>
          <div class="ss-muted-text">Click any record milestone below to inspect or edit that memory. All exports stay local.</div>
        </div>
        <div class="ss-diary-head-actions">
          <label class="ss-checkbox-label">
            <input id="ss-diary-auto-log" type="checkbox" ${autoLog ? 'checked' : ''} />
            <span>Automatically log settled scans</span>
          </label>
          <button type="button" class="ss-btn ss-btn-default" data-diary-action="open_bookmarks">Rock bookmarks →</button>
        </div>
      </div>
      <div class="ss-diary-records-grid">
        ${records.map((rec) => `
          <button type="button" class="ss-diary-record-card ${rec.id ? 'is-populated' : 'is-empty'} ${rec.id && rec.id === this.draft.id ? 'is-selected' : ''}" data-diary-record-id="${esc(rec.id)}" ${rec.id ? '' : 'disabled'}>
            <span class="ss-diary-record-label">${esc(rec.label)}</span>
            <strong class="ss-diary-record-val">${esc(rec.value || 'No record yet')}</strong>
          </button>
        `).join('')}
      </div>
    `;
  }

  private renderControls(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-diary-controls');
    if (!el) return;
    if (document.activeElement?.id === 'ss-diary-query' && el.children.length > 0) return;

    const diary = this.state?.diary;
    const systems = diary?.systems ?? [];
    const patches = diary?.patches ?? [];
    const count = diary?.count ?? 0;
    const rows = diary?.rows ?? [];
    const off = diary?.offset ?? this.offset;

    el.innerHTML = `
      <div class="ss-card ss-diary-controls-card">
        <div class="ss-diary-filter-row">
          <input id="ss-diary-query" type="search" class="ss-input ss-diary-search" placeholder="Search material, site, ship, notes, or date…" value="${esc(this.query)}" />
          <select id="ss-diary-system" class="ss-select">
            <option value="">All systems</option>
            ${systems.map((s) => `<option value="${esc(s)}" ${s === this.systemFilter ? 'selected' : ''}>${esc(s)}</option>`).join('')}
          </select>
          <select id="ss-diary-patch" class="ss-select">
            <option value="">All patches</option>
            ${patches.map((p) => `<option value="${esc(p)}" ${p === this.patchFilter ? 'selected' : ''}>${esc(p)}</option>`).join('')}
          </select>
          <select id="ss-diary-sort" class="ss-select">
            ${SORT_MODES.map((m) => `<option value="${esc(m)}" ${m === this.sortMode ? 'selected' : ''}>${esc(m)}</option>`).join('')}
          </select>
          <button type="button" class="ss-btn ss-btn-accent" data-diary-action="apply_filters">Apply</button>
        </div>
        <div class="ss-diary-pager-row">
          <span class="ss-muted-text">
            <strong>${count}</strong> memor${count === 1 ? 'y' : 'ies'} · showing ${rows.length ? `${off + 1}–${off + rows.length}` : '0'}
            ${this.state?.note ? ` · ${esc(this.state.note)}` : ''}
          </span>
          <div class="ss-diary-pager-btns">
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="prev_page" ${off <= 0 ? 'disabled' : ''}>← Previous</button>
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="next_page" ${off + 200 >= count ? 'disabled' : ''}>Next →</button>
          </div>
        </div>
      </div>
    `;
  }

  private updateMergeButton(): void {
    const mergeBtn = this.root.querySelector<HTMLButtonElement>('[data-diary-action="merge_scans"]');
    if (!mergeBtn) return;
    const count = this.selectedIds.size;
    mergeBtn.disabled = count < 2;
    mergeBtn.textContent = `Merge scans${count >= 2 ? ` (${count})` : ''}`;
  }

  private renderListPane(): void {
    const pane = this.root.querySelector<HTMLElement>('#ss-diary-list-pane');
    if (!pane) return;
    const rows = this.state?.diary?.rows ?? [];
    const mergeCount = this.selectedIds.size;

    const listHtml = rows.length === 0
      ? '<div class="ss-srv-empty">No mining memories recorded yet. Scan rocks in-game with auto-log on, or click "+ New entry" on the right.</div>'
      : rows.map((row) => {
          const e = row.entry;
          const isSelected = e?.id === this.draft.id;
          const isChecked = this.selectedIds.has(row.id);
          const parts = (e?.parts ?? []).filter((p) => !p.inert);
          return `
            <div class="ss-diary-row ${isSelected ? 'is-selected' : ''}" data-diary-row-id="${esc(row.id)}">
              <label class="ss-diary-row-check">
                <input type="checkbox" data-diary-check="${esc(row.id)}" ${isChecked ? 'checked' : ''} />
              </label>
              <div class="ss-diary-row-body">
                <div class="ss-diary-row-top">
                  <strong class="ss-diary-row-title">${esc(row.name)}</strong>
                  <span class="ss-srv-pill ${e?.kind === 'scanned' ? 'is-muted' : 'is-ok'}">${esc(row.kind)}</span>
                </div>
                <div class="ss-diary-row-meta">
                  ${row.category ? `<span>${esc(row.category)}</span>` : ''}
                  ${e?.mass_kg ? `<span>${Number(e.mass_kg).toLocaleString()} kg</span>` : ''}
                  ${e?.scu ? `<span>${e.scu} SCU</span>` : ''}
                  ${e?.quality !== undefined && e?.quality !== null && e?.quality !== '' ? `<span class="ss-diary-q">Q${e.quality}</span>` : ''}
                  ${e?.proceeds ? `<span class="ss-diary-auec">${Number(e.proceeds).toLocaleString()} aUEC</span>` : ''}
                </div>
                ${parts.length > 0 ? `
                  <div class="ss-diary-parts">
                    ${parts.slice(0, 4).map((p) => `<span class="ss-diary-part-chip">${p.percent.toFixed(0)}% ${esc(p.material)}${p.quality !== null && p.quality !== undefined ? ` · Q${p.quality}` : ''}</span>`).join('')}
                  </div>
                ` : ''}
              </div>
            </div>
          `;
        }).join('');

    pane.innerHTML = `
      <div class="ss-diary-list-head">
        <span class="ss-section-heading">MEMORIES</span>
        <div class="ss-diary-list-actions">
          <button type="button" class="ss-btn ss-btn-default" data-diary-action="new_entry">+ New entry</button>
          <button type="button" class="ss-btn ss-btn-default" data-diary-action="merge_scans" ${mergeCount < 2 ? 'disabled' : ''}>Merge scans${mergeCount >= 2 ? ` (${mergeCount})` : ''}</button>
          <button type="button" class="ss-btn ss-btn-default ss-btn-danger" data-diary-action="delete_entry" ${this.draft.id ? '' : 'disabled'}>Delete</button>
        </div>
      </div>
      <div class="ss-diary-list-scroll">${listHtml}</div>
    `;
  }

  private renderEditorPane(force: boolean): void {
    const pane = this.root.querySelector<HTMLElement>('#ss-diary-editor-pane');
    if (!pane) return;
    if (!force && this.root.querySelector('#ss-diary-editor-pane :focus')) {
      return;
    }

    const e = this.draft;
    const parts = e.parts ?? [];

    pane.innerHTML = `
      <div class="ss-diary-editor-scroll">
        <div class="ss-diary-editor-head">
          <div>
            <div class="ss-section-heading">${e.id ? 'EDIT MEMORY' : 'NEW MEMORY'}</div>
            <div class="ss-muted-text">${e.id ? `${esc(e.source || 'Saved record')} · ${esc(e.confirmation || 'Confirmed')}` : 'Rock entries require kg; hauls/refined outputs require SCU.'}</div>
          </div>
          ${this.dirty ? '<span class="ss-srv-pill is-amber">Unsaved edits</span>' : ''}
        </div>

        ${parts.length > 0 || e.identity ? `
          <div class="ss-srv-subcard">
            <div class="ss-srv-subhead">SCAN COMPOSITION &amp; PROVENANCE</div>
            ${parts.length > 0 ? `
              <div class="ss-diary-parts">
                ${parts.map((p) => `<span class="ss-diary-part-chip">${p.percent.toFixed(1)}% ${esc(p.material || 'Inert')}${p.quality !== null && p.quality !== undefined ? ` · Q${p.quality}` : ''}</span>`).join('')}
              </div>
            ` : ''}
            ${e.location_source || e.identity ? `<div class="ss-muted-text ss-diary-prov-note">${esc([e.location_source, e.identity].filter(Boolean).join(' · '))}</div>` : ''}
          </div>
        ` : ''}

        <div class="ss-diary-form-grid">
          <div class="ss-diary-field ss-diary-span2">
            <label>Memory title</label>
            <input type="text" class="ss-input" data-diary-field="title" placeholder="Optional headline (or leave blank to use material)" value="${esc(e.title ?? '')}" />
          </div>
          <div class="ss-diary-field">
            <label>Outcome</label>
            <select id="ss-diary-kind" class="ss-select">
              ${KIND_LABELS.map(([k, lbl]) => `<option value="${k}" ${k === e.kind ? 'selected' : ''}>${esc(lbl)}</option>`).join('')}
            </select>
          </div>
          <div class="ss-diary-field">
            <label>Date / time (ISO with timezone)</label>
            <div class="ss-diary-inline">
              <input type="text" class="ss-input" data-diary-field="occurred_at" value="${esc(e.occurred_at ?? '')}" />
              <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-diary-action="fill_now_iso">Now</button>
            </div>
          </div>
          <div class="ss-diary-field">
            <label>Material / main ore</label>
            <input type="text" class="ss-input" data-diary-field="material" placeholder="e.g. Quantanium" value="${esc(e.material ?? '')}" />
          </div>
          <div class="ss-diary-field">
            <label>Rock mass (kg)</label>
            <input type="text" class="ss-input" data-diary-field="mass_kg" placeholder="kg" value="${esc(formatNumVal(e.mass_kg))}" />
          </div>
          <div class="ss-diary-field">
            <label>Quality (0–1000)</label>
            <input type="text" class="ss-input" data-diary-field="quality" placeholder="0–1000" value="${esc(formatNumVal(e.quality))}" />
          </div>
          <div class="ss-diary-field">
            <label>Haul / output (SCU)</label>
            <input type="text" class="ss-input" data-diary-field="scu" placeholder="SCU" value="${esc(formatNumVal(e.scu))}" />
          </div>
          <div class="ss-diary-field">
            <label>System</label>
            <input type="text" class="ss-input" data-diary-field="system" placeholder="Stanton / Pyro / Nyx" value="${esc(e.system ?? '')}" />
          </div>
          <div class="ss-diary-field">
            <label>Moon / belt / site</label>
            <input type="text" class="ss-input" data-diary-field="location" placeholder="Aaron Halo / Wala / Bloom" value="${esc(e.location ?? '')}" />
          </div>
          <div class="ss-diary-field">
            <label>Ship</label>
            <input type="text" class="ss-input" data-diary-field="ship" placeholder="Prospector / MOLE" value="${esc(e.ship ?? '')}" />
          </div>
          <div class="ss-diary-field">
            <label>Game patch</label>
            <input type="text" class="ss-input" data-diary-field="patch" placeholder="4.10.2" value="${esc(e.patch ?? '')}" />
          </div>
          <div class="ss-diary-field">
            <label>Confirmed sale (aUEC)</label>
            <input type="text" class="ss-input" data-diary-field="proceeds" placeholder="aUEC" value="${esc(formatNumVal(e.proceeds))}" />
          </div>
          <div class="ss-diary-field">
            <label>Crew / shared credit</label>
            <input type="text" class="ss-input" data-diary-field="crew" placeholder="Crew handles or split" value="${esc(e.crew ?? '')}" />
          </div>
          <div class="ss-diary-field ss-diary-span2">
            <label>Your story / notes</label>
            <textarea class="ss-textarea" rows="3" data-diary-field="notes" placeholder="Laser loadout, gadgets used, extraction notes…">${esc(e.notes ?? '')}</textarea>
          </div>
          <div class="ss-diary-field ss-diary-span2">
            <label>Local screenshot (optional)</label>
            <div class="ss-diary-inline">
              <input type="text" class="ss-input" data-diary-field="screenshot" readonly placeholder="No screenshot attached" value="${esc(e.screenshot ?? '')}" />
              <button type="button" class="ss-btn ss-btn-default" data-diary-action="pick_screenshot">Browse…</button>
            </div>
          </div>
        </div>

        <div class="ss-diary-save-bar">
          <button type="button" class="ss-btn ss-btn-accent" data-diary-action="save_entry">Save entry</button>
        </div>

        <div class="ss-srv-subcard ss-diary-share-card">
          <div class="ss-srv-subhead">LOCAL SHARE CARD EXPORT (NEVER UPLOADED)</div>
          <div class="ss-diary-share-row">
            <input id="ss-diary-share-name" type="text" class="ss-input" placeholder="Share as (optional handle)" value="${esc(this.shareName)}" />
            <div class="ss-diary-share-toggles">
              <label class="ss-checkbox-label"><input type="checkbox" data-diary-share-opt="location" ${this.shareLocation ? 'checked' : ''} /><span>Site</span></label>
              <label class="ss-checkbox-label"><input type="checkbox" data-diary-share-opt="crew" ${this.shareCrew ? 'checked' : ''} /><span>Crew</span></label>
              <label class="ss-checkbox-label"><input type="checkbox" data-diary-share-opt="notes" ${this.shareNotes ? 'checked' : ''} /><span>Notes</span></label>
              <label class="ss-checkbox-label"><input type="checkbox" data-diary-share-opt="value" ${this.shareValue ? 'checked' : ''} /><span>Sale value</span></label>
              <label class="ss-checkbox-label"><input type="checkbox" data-diary-share-opt="screenshot" ${this.shareScreenshot ? 'checked' : ''} /><span>Screenshot</span></label>
            </div>
          </div>
          <div class="ss-diary-share-btns">
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="share_preview" ${e.id && !this.dirty ? '' : 'disabled'}>Preview card</button>
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="share_png" ${e.id && !this.dirty ? '' : 'disabled'}>Save PNG…</button>
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="share_txt" ${e.id && !this.dirty ? '' : 'disabled'}>Save text…</button>
          </div>
        </div>
      </div>
    `;
  }

  private renderPreviewModal(): void {
    const host = this.root.querySelector<HTMLElement>('#ss-diary-preview-modal');
    if (!host) return;
    const url = this.state?.preview_data_url;
    if (!this.shareModalOpen || !url) {
      host.innerHTML = '';
      return;
    }
    host.innerHTML = `
      <div class="ss-modal-backdrop" role="dialog" aria-modal="true">
        <div class="ss-modal ss-diary-modal">
          <div class="ss-diary-modal-head">
            <h2 class="ss-modal-title">Share Card Preview · Local Only</h2>
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="close_preview">Close</button>
          </div>
          <div class="ss-diary-modal-img-wrap">
            <img src="${esc(url)}" alt="SynthScan Mining Diary Share Card" class="ss-diary-modal-img" />
          </div>
          <div class="ss-modal-actions">
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="share_png">Save PNG…</button>
            <button type="button" class="ss-btn ss-btn-default" data-diary-action="share_txt">Save text…</button>
            <div class="ss-grow"></div>
            <button type="button" class="ss-btn ss-btn-accent" data-diary-action="close_preview">Done</button>
          </div>
        </div>
      </div>
    `;
  }
}
