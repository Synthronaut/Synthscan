import { metaCosts } from './metamaterials';
import type {
  DesktopBridge,
  DirectoryRowSummary,
  DirectoryShopListing,
  DirectoryWorkspaceState,
} from './bridge';

export interface DirectoryViewCallbacks {
  onNotice?: (message: string) => void;
}

type DirectorySubTab = 'items' | 'vehicles';

const ITEM_KINDS = ['All', 'Blueprint', 'Item', 'Material', 'Component', 'Location', 'Favorites'];
const VEHICLE_KINDS = ['All', 'Ship', 'Vehicle', 'Favorites'];

const PARENT_PLANET_GROUPS: { group: string; tokens: string[] }[] = [
  { group: 'ArcCorp', tokens: ['arccorp', 'area18', 'area 18', 'baijini', 'lyria', 'wala', 'arc l1', 'arc l2', 'arc l3', 'arc l4', 'arc l5'] },
  { group: 'Hurston', tokens: ['hurston', 'lorville', 'everus', 'aberdeen', 'arial', 'ita', 'magda', 'hur l1', 'hur l2', 'hur l3', 'hur l4', 'hur l5'] },
  { group: 'Crusader', tokens: ['crusader', 'orison', 'seraphim', 'grim hex', 'grimhex', 'cellin', 'daymar', 'yela', 'cru l1', 'cru l2', 'cru l3', 'cru l4', 'cru l5'] },
  { group: 'microTech', tokens: ['microtech', 'new babbage', 'port tressler', 'tressler', 'calliope', 'clio', 'euterpe', 'mic l1', 'mic l2', 'mic l3', 'mic l4', 'mic l5'] },
  { group: 'Delamar / Nyx', tokens: ['delamar', 'levski', 'nyx', 'qv breaker'] },
  { group: 'Pyro', tokens: ['checkmate', 'orbituary', 'ruin station', 'gaslight', 'patch city', 'bloom', 'monox', 'terminus', 'pyro'] },
];

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtStat(v: number | undefined | null): string {
  if (v === undefined || v === null || !Number.isFinite(v)) return '—';
  return Number(v.toFixed(2)).toLocaleString('en-US', { maximumFractionDigits: 2 });
}

function fmtPrice(v: number | undefined | null): string {
  if (v === undefined || v === null || !Number.isFinite(v)) return '—';
  return Math.round(v).toLocaleString('en-US');
}

function normalizeLoc(raw: string): string {
  return raw
    .toLowerCase()
    .replace(/[-_·]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function matchShopLocation(
  playerLocRaw: string | undefined,
  shopName: string,
  shopPlace: string,
): { tier: 2 | 1 | 0; label: string } {
  const playerNorm = normalizeLoc(playerLocRaw ?? '');
  if (!playerNorm) return { tier: 0, label: '' };

  const hay = normalizeLoc(`${shopPlace} ${shopName}`);
  const lagMatch = playerNorm.match(/\b(hur|cru|arc|mic)\s*l([1-5])\b/);
  if (lagMatch) {
    const code = `${lagMatch[1]} l${lagMatch[2]}`;
    const compact = `${lagMatch[1]}l${lagMatch[2]}`;
    if (hay.includes(code) || hay.includes(compact)) {
      return { tier: 2, label: `YOU ARE HERE · ${lagMatch[1].toUpperCase()}-L${lagMatch[2]}` };
    }
  }

  // Exact place / station token overlap
  const cleanPlayer = playerNorm.replace(/\b(space station|station|rest stop|orbital|outpost)\b/g, '').trim();
  if (cleanPlayer.length >= 4 && hay.includes(cleanPlayer)) {
    return { tier: 2, label: 'YOU ARE HERE' };
  }

  // Check if player location shares a specific hub token inside shopPlace
  const playerTokens = cleanPlayer.split(' ').filter((t) => t.length >= 4);
  if (playerTokens.length > 0 && playerTokens.every((t) => hay.includes(t))) {
    return { tier: 2, label: 'YOU ARE HERE' };
  }

  // Nearby planetary group fallback
  for (const grp of PARENT_PLANET_GROUPS) {
    if (grp.tokens.some((tok) => playerNorm.includes(tok)) && grp.tokens.some((tok) => hay.includes(tok))) {
      return { tier: 1, label: `NEARBY · ${grp.group}` };
    }
  }

  return { tier: 0, label: '' };
}

interface TabDraft {
  query: string;
  kind: string;
  category: string;
  manufacturer: string;
  sortCol: number;
  sortDesc: boolean;
  layout: 'list' | 'cards';
}

function defaultTabDraft(layout: 'list' | 'cards' = 'list'): TabDraft {
  return {
    query: '',
    kind: 'All',
    category: 'All categories',
    manufacturer: 'All manufacturers',
    sortCol: -1,
    sortDesc: false,
    layout,
  };
}

export class DirectoryViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: DirectoryViewCallbacks;

  private state: DirectoryWorkspaceState | null = null;
  private activeTab: DirectorySubTab = 'items';
  private tabDrafts: Record<DirectorySubTab, TabDraft> = {
    items: defaultTabDraft(),
    vehicles: defaultTabDraft('cards'),
  };
  private debounceId: number | null = null;
  private hydrated = false;
  private lastSig = '';
  private forceControlsRender = false;

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: DirectoryViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderShell();
  }

  private get draft(): TabDraft {
    return this.tabDrafts[this.activeTab];
  }

  public update(ws?: DirectoryWorkspaceState | null): void {
    this.state = ws ?? {};
    if (!this.hydrated || this.state.external_sync) {
      if (this.state.tab === 'items' || this.state.tab === 'vehicles') {
        this.activeTab = this.state.tab;
      }
      const d = this.tabDrafts[this.activeTab];
      if (this.state.query !== undefined) d.query = this.state.query;
      if (this.state.kind) d.kind = this.state.kind;
      if (this.state.category) d.category = this.state.category;
      if (this.state.manufacturer) d.manufacturer = this.state.manufacturer;
      if (typeof this.state.sort_col === 'number') d.sortCol = this.state.sort_col;
      if (typeof this.state.sort_desc === 'boolean') d.sortDesc = this.state.sort_desc;
      if (this.state.external_sync) this.forceControlsRender = true;
      this.hydrated = true;
    }

    const sig = JSON.stringify({
      tab: this.state.tab,
      q: this.state.query,
      k: this.state.kind,
      c: this.state.category,
      cats: this.state.categories,
      m: this.state.manufacturer,
      mfgs: this.state.manufacturers,
      sc: this.state.sort_col,
      sd: this.state.sort_desc,
      matched: this.state.matched,
      favDef: this.state.favorites_only_default,
      loc: this.state.player_location,
      selId: this.state.selected_id,
      fav: this.state.selected_item?.favorite,
      owned: this.state.selected_item?.manual_owned,
      rows: (this.state.rows ?? []).map((r) => [r.id, r.favorite, r.manufacturer, r.manual_owned]),
      shops: this.state.shops,
      itemDetail: this.state.selected_item?.name,
    });

    if (sig !== this.lastSig || this.forceControlsRender) {
      this.lastSig = sig;
      this.renderControls();
      this.renderResults();
      this.renderDetail();
      this.forceControlsRender = false;
    }
  }

  private sendView(selectedId?: string): void {
    const d = this.draft;
    void this.bridge.sendCommand({
      action: 'directory_view',
      mode: this.activeTab,
      query: d.query,
      kind_filter: d.kind,
      category: d.category,
      manufacturer: this.activeTab === 'vehicles' ? d.manufacturer : 'All manufacturers',
      sort_col: d.sortCol,
      sort_desc: d.sortDesc,
      selected_id: selectedId ?? this.state?.selected_id ?? '',
    });
  }

  private renderShell(): void {
    this.root.innerHTML = `
      <div class="ss-dir-shell">
        <div id="ss-dir-controls"></div>
        <div id="ss-dir-results" class="ss-card ss-dir-results-pane"></div>
        <div id="ss-dir-detail" class="ss-card ss-dir-detail-pane"></div>
      </div>
    `;

    this.root.addEventListener('input', (ev) => {
      const el = ev.target as HTMLInputElement | null;
      if (el?.id !== 'ss-dir-search') return;
      this.draft.query = el.value;
      if (this.debounceId !== null) clearTimeout(this.debounceId);
      this.debounceId = window.setTimeout(() => {
        this.debounceId = null;
        this.sendView();
      }, 140);
    });

    this.root.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' && (ev.target as HTMLElement)?.id === 'ss-dir-search') {
        ev.preventDefault();
        if (this.debounceId !== null) {
          clearTimeout(this.debounceId);
          this.debounceId = null;
        }
        this.sendView();
      } else if ((ev.key === 'Enter' || ev.key === ' ') && (ev.target as HTMLElement)?.matches('[data-dir-row]')) {
        ev.preventDefault();
        const row = ev.target as HTMLElement;
        const id = row?.dataset.dirRow ?? '';
        if (id && id !== this.state?.selected_id) this.sendView(id);
      }
    });

    this.root.addEventListener('change', (ev) => {
      const el = ev.target as HTMLSelectElement | null;
      if (!el) return;
      if (el.id === 'ss-dir-kind') {
        this.draft.kind = el.value;
        this.draft.category = 'All categories';
        this.sendView('');
      } else if (el.id === 'ss-dir-category') {
        this.draft.category = el.value;
        this.sendView('');
      } else if (el.id === 'ss-dir-manufacturer') {
        this.draft.manufacturer = el.value;
        this.sendView('');
      }
    });

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      const tabBtn = target.closest<HTMLButtonElement>('[data-dir-tab]');
      if (tabBtn) {
        const next = tabBtn.dataset.dirTab as DirectorySubTab;
        if (next && next !== this.activeTab) {
          if (this.debounceId !== null) {
            clearTimeout(this.debounceId);
            this.debounceId = null;
          }
          this.activeTab = next;
          this.forceControlsRender = true;
          this.renderControls();
          void this.bridge.sendCommand({
            action: 'directory_view',
            mode: next,
            switch_tab: true,
          });
        }
        return;
      }

      const favBtn = target.closest<HTMLButtonElement>('[data-dir-fav]');
      if (favBtn) {
        ev.stopPropagation();
        const id = favBtn.dataset.dirFav ?? '';
        if (id) {
          void this.bridge.sendCommand({ action: 'directory_toggle_favorite', entry_id: id });
        }
        return;
      }

      const manualOwnedBtn = target.closest<HTMLButtonElement>('[data-dir-manual-owned]');
      if (manualOwnedBtn) {
        ev.stopPropagation();
        const id = manualOwnedBtn.dataset.dirManualOwned ?? '';
        if (id) void this.bridge.sendCommand({ action: 'directory_toggle_manual_ship', entry_id: id });
        return;
      }

      const sortBtn = target.closest<HTMLButtonElement>('[data-dir-sort]');
      if (sortBtn) {
        const col = Number.parseInt(sortBtn.dataset.dirSort ?? '-1', 10);
        if (col >= 0 && col <= 3) {
          this.draft.sortDesc = col === this.draft.sortCol ? !this.draft.sortDesc : false;
          this.draft.sortCol = col;
          this.sendView();
        }
        return;
      }

      const layoutBtn = target.closest<HTMLButtonElement>('[data-dir-layout]');
      if (layoutBtn) {
        const layout = layoutBtn.dataset.dirLayout;
        if (layout === 'list' || layout === 'cards') {
          this.draft.layout = layout;
          this.renderControls();
          this.renderResults();
        }
        return;
      }

      const searchBtn = target.closest<HTMLButtonElement>('[data-dir-action="search"]');
      if (searchBtn) {
        if (this.debounceId !== null) {
          clearTimeout(this.debounceId);
          this.debounceId = null;
        }
        this.sendView();
        return;
      }

      const rowBtn = target.closest<HTMLElement>('[data-dir-row]');
      if (rowBtn) {
        const id = rowBtn.dataset.dirRow ?? '';
        if (id && id !== this.state?.selected_id) {
          this.sendView(id);
        }
        return;
      }

      const actBtn = target.closest<HTMLButtonElement>('[data-dir-action]');
      if (!actBtn) return;
      const act = actBtn.dataset.dirAction ?? '';
      if (act === 'open_blueprint') {
        const bpName = actBtn.dataset.dirBp ?? '';
        if (bpName) {
          void this.bridge.sendCommand({ action: 'open_blueprint', blueprint: bpName });
        }
      } else if (act === 'clear_search') {
        const layout = this.draft.layout;
        this.tabDrafts[this.activeTab] = defaultTabDraft(layout);
        this.forceControlsRender = true;
        this.renderControls();
        this.sendView('');
      }
    });

    this.renderControls();
    this.renderResults();
    this.renderDetail();
  }

  private renderControls(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-dir-controls');
    if (!el) return;
    if (!this.forceControlsRender && document.activeElement?.id === 'ss-dir-search' && el.children.length > 0) return;

    const d = this.draft;
    const isVeh = this.activeTab === 'vehicles';
    const kindOpts = isVeh ? VEHICLE_KINDS : ITEM_KINDS;
    const cats = this.state?.categories ?? [];
    const mfgs = this.state?.manufacturers ?? [];
    const matched = this.state?.matched ?? 0;
    const shown = (this.state?.rows ?? []).length;
    const favDefault = Boolean(this.state?.favorites_only_default);

    el.innerHTML = `
      <div class="ss-dir-top-bar">
        <div class="ss-mode-tabs" role="tablist" aria-label="Finder section">
          <button type="button" class="ss-tab ${!isVeh ? 'is-active' : ''}" role="tab" aria-selected="${!isVeh ? 'true' : 'false'}" data-dir-tab="items">Items &amp; Gear</button>
          <button type="button" class="ss-tab ${isVeh ? 'is-active' : ''}" role="tab" aria-selected="${isVeh ? 'true' : 'false'}" data-dir-tab="vehicles">Ships &amp; Vehicles</button>
        </div>
      </div>

      <div class="ss-card ss-diary-controls-card ss-dir-controls-card">
        <div class="ss-diary-filter-row">
          <div class="ss-dir-search-wrap">
            <input id="ss-dir-search" type="search" class="ss-input ss-diary-search" placeholder="${isVeh ? 'Search ships, ground vehicles, Wikelo barters…' : 'Search weapons, missiles, armor, components, blueprints…'}" value="${esc(d.query)}" />
            <button type="button" class="ss-btn ss-btn-accent ss-dir-search-btn" data-dir-action="search" aria-label="Search finder">
              <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5"></circle><path d="m13 13 4 4"></path></svg><span>Search</span>
            </button>
          </div>
          ${isVeh ? `
            <select id="ss-dir-manufacturer" class="ss-select" aria-label="Manufacturer">
              <option value="All manufacturers" ${d.manufacturer === 'All manufacturers' ? 'selected' : ''}>All manufacturers</option>
              ${mfgs.map((m) => `<option value="${esc(m)}" ${m === d.manufacturer ? 'selected' : ''}>${esc(m)}</option>`).join('')}
            </select>
          ` : ''}
          <select id="ss-dir-kind" class="ss-select" aria-label="Item type">
            ${kindOpts.map((k) => `<option value="${esc(k)}" ${k === d.kind ? 'selected' : ''}>${esc(k)}</option>`).join('')}
          </select>
          <select id="ss-dir-category" class="ss-select" aria-label="Category">
            <option value="All categories" ${d.category === 'All categories' ? 'selected' : ''}>All categories</option>
            ${cats.map((c) => `<option value="${esc(c)}" ${c === d.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}
          </select>
          <button type="button" class="ss-btn ss-btn-default" data-dir-action="clear_search">Reset</button>
        </div>
        <div class="ss-muted-text">
          ${favDefault
            ? `Showing your <strong>${shown}</strong> starred ${isVeh ? 'ships &amp; vehicles' : 'items'} · type in search or pick a filter to browse all`
            : `Showing <strong>${shown}</strong> of <strong>${matched.toLocaleString()}</strong> matches${matched > shown ? ' · Narrow your search for exact results' : ''}`}
        </div>
      </div>
    `;
  }

  private renderResults(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-dir-results');
    if (!el) return;
    const isVeh = this.activeTab === 'vehicles';
    const d = this.draft;
    const rows: DirectoryRowSummary[] = this.state?.rows ?? [];
    const selectedId = this.state?.selected_id ?? '';
    const favDefault = Boolean(this.state?.favorites_only_default);
    const arrow = (col: number) => (d.sortCol === col ? (d.sortDesc ? ' ▼' : ' ▲') : '');

    el.innerHTML = `
      <div class="ss-dir-pane-head">
        <div class="ss-dir-sort-bar ${isVeh ? 'is-veh' : ''}">
          <button type="button" class="ss-dir-sort-btn ${d.sortCol === 0 ? 'is-active' : ''}" data-dir-sort="0">${favDefault ? '★ Starred' : 'Name'}${arrow(0)}</button>
          <button type="button" class="ss-dir-sort-btn ${d.sortCol === 1 ? 'is-active' : ''}" data-dir-sort="1">Type${arrow(1)}</button>
          <button type="button" class="ss-dir-sort-btn ${d.sortCol === 2 ? 'is-active' : ''}" data-dir-sort="2">${isVeh ? 'Role' : 'Category'}${arrow(2)}</button>
          ${isVeh ? `<button type="button" class="ss-dir-sort-btn ${d.sortCol === 3 ? 'is-active' : ''}" data-dir-sort="3">Manufacturer${arrow(3)}</button>` : ''}
        </div>
        ${isVeh ? `<div class="ss-dir-layout-switch" role="group" aria-label="Ship result layout">
          <button type="button" class="ss-dir-sort-btn ${d.layout === 'list' ? 'is-active' : ''}" data-dir-layout="list" aria-pressed="${d.layout === 'list'}">List</button>
          <button type="button" class="ss-dir-sort-btn ${d.layout === 'cards' ? 'is-active' : ''}" data-dir-layout="cards" aria-pressed="${d.layout === 'cards'}">Cards</button>
        </div>` : ''}
      </div>
      <div class="ss-dir-list-scroll ${isVeh && d.layout === 'cards' ? 'is-card-grid' : ''}">
        ${rows.length === 0
          ? `<div class="ss-srv-empty">${favDefault
              ? `No starred ${isVeh ? 'ships or vehicles' : 'items'} yet. Search above and click ☆ to pin your favorites here.`
              : 'No matching entries. Adjust your search or filters.'}</div>`
          : rows.map((row) => `
                  <div class="ss-dir-row ${row.id === selectedId ? 'is-selected' : ''} ${isVeh && d.layout === 'cards' ? 'is-ship-card' : ''}" data-dir-row="${esc(row.id)}" role="group" tabindex="0" aria-label="Select ${esc(row.name)}">
                <div class="ss-dir-row-main">
                  <strong class="ss-srv-row-name">${esc(row.name)}</strong>
                  <div class="ss-srv-row-meta">
                    <span class="ss-srv-pill is-region">${esc(row.kind || 'Item')}</span>
                    ${row.manufacturer ? `<span class="ss-srv-pill">${esc(row.manufacturer)}</span>` : ''}
                    ${row.category ? `<span>${esc(row.category)}</span>` : ''}
                  </div>
                  ${row.manual_inventory ? `<span class="ss-dir-manual-state ${row.manual_owned ? 'is-owned' : ''}">${row.manual_owned ? 'In your manual inventory' : 'Manual inventory · unmarked'}</span>` : ''}
                </div>
                ${row.manual_inventory ? `<button type="button" class="ss-dir-manual-btn ${row.manual_owned ? 'is-owned' : ''}" data-dir-manual-owned="${esc(row.id)}" aria-pressed="${row.manual_owned ? 'true' : 'false'}">${row.manual_owned ? '✓ Owned' : '+ Mark owned'}</button>` : ''}
                <button type="button" class="ss-dir-fav-btn ${row.favorite ? 'is-fav' : ''}" data-dir-fav="${esc(row.id)}" title="Toggle favorite">
                  ${row.favorite ? '★' : '☆'}
                </button>
              </div>
            `).join('')}
      </div>
    `;
  }

  private renderDetail(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-dir-detail');
    if (!el) return;
    const item = this.state?.selected_item;
    if (!item || !item.name) {
      el.innerHTML = `
        <div class="ss-srv-empty">
          <div class="ss-section-heading">ITEM &amp; SHIP DOSSIER</div>
          <p class="ss-muted-text">Star your go-to items with ☆ or search above to see specs, hardpoints, Wikelo barters, and UEX shop prices prioritized for your current station.</p>
        </div>
      `;
      return;
    }

    const wikelo = item.wikelo_turnin;
    const isWikelo = Boolean(
      (wikelo && wikelo.task) ||
        item.category?.includes('Wikelo') ||
        item.id?.startsWith('wikelo-'),
    );
    const kindBadge = isWikelo
      ? item.category === 'Wikelo Barter Ships'
        ? 'WIKELO SHIP'
        : item.category === 'Wikelo Weapons'
          ? 'WIKELO WEAPON'
          : item.category === 'Wikelo Armor'
            ? 'WIKELO ARMOR'
            : 'WIKELO ITEM'
      : (item.kind || 'ITEM').toUpperCase();

    const isShipOrVehicle = item.kind === 'Ship' || item.kind === 'Vehicle';
    const ship = item.ship_stats;
    const ov = item.ship_overview;
    const hangar = item.hangar_info;

    let shipHtml = '';
    if (isShipOrVehicle) {
      const groups = ship?.hardpoints?.groups ?? [];
      const role = ship?.role || item.category || 'Vessel';
      const lenStr = ov?.length !== undefined ? `${fmtStat(ov.length)} m` : '—';
      const hangarVal = hangar?.hangar || '—';

      const hullHp = ship?.hull_hp ?? ship?.body_hp;
      const hullSub =
        ship?.hull_hp !== undefined && ship?.body_hp !== undefined && ship.hull_hp !== ship.body_hp
          ? `total · body ${fmtStat(ship.body_hp)}`
          : ship?.hull_hp !== undefined
            ? 'total hull HP'
            : 'vital hull section';
      const qtStr = ship?.quantum_fuel_scu !== undefined ? `${fmtStat(ship.quantum_fuel_scu)} SCU` : '—';
      const qtSub = ship?.quantum_fuel_tanks
        ? `${ship.quantum_fuel_tanks} ${ship.quantum_fuel_tanks === 1 ? 'tank' : 'tanks'} · game files`
        : 'tank capacity';
      const balDefl = ship?.armor_deflection_physical !== undefined ? `${fmtStat(ship.armor_deflection_physical)} pts` : '—';
      const lasDefl = ship?.armor_deflection_energy !== undefined ? `${fmtStat(ship.armor_deflection_energy)} pts` : '—';

      shipHtml = `
        <div class="ss-srv-subcard">
          <div class="ss-srv-subhead-row">
            <span class="ss-srv-subhead">STOCK SHIP OVERVIEW</span>
            <span class="ss-srv-pill is-accent">${esc(role)}${ov?.concept ? ' · CONCEPT' : ''}${hangar?.hangar ? ` · ${esc(hangar.hangar)} Hangar` : ''}</span>
          </div>
          <div class="ss-dir-kpi-grid">
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Hull HP</span><strong>${fmtStat(hullHp)}</strong><span class="ss-muted-text">${hullSub}</span></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Stock Shields</span><strong>${fmtStat(ship?.shield_hp)}</strong></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Quantum Fuel</span><strong>${qtStr}</strong><span class="ss-muted-text">${qtSub}</span></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Ballistic Deflect</span><strong>${balDefl}</strong><span class="ss-muted-text">dmg taken ×${fmtStat(ship?.armor_physical)}</span></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Laser Deflect</span><strong>${lasDefl}</strong><span class="ss-muted-text">dmg taken ×${fmtStat(ship?.armor_energy)}</span></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Cargo</span><strong>${fmtStat(ov?.scu)}</strong><span class="ss-muted-text">SCU · UEX</span></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Crew</span><strong>${esc(ov?.crew || '—')}</strong></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Length</span><strong>${esc(lenStr)}</strong></div>
            <div class="ss-srv-fact"><span class="ss-srv-fact-label">Hangar</span><strong>${esc(hangarVal)}</strong><span class="ss-muted-text">${esc(hangar?.size_label || 'landing bay')}</span></div>
          </div>
          <div class="ss-muted-text">
            Dimensions: ${fmtStat(ov?.length)}m (L) × ${fmtStat(ov?.width)}m (W) × ${fmtStat(ov?.height)}m (H)
          </div>
          ${groups.length > 0 ? `
            <div class="ss-srv-subhead">COMPONENT SLOTS &amp; WEAPON MOUNTS</div>
            <div class="ss-dir-mount-grid">
              ${groups.map((grp) => {
                const mn = Math.max(1, Math.round(grp.minimum ?? 1));
                const mx = Math.round(grp.maximum ?? mn);
                const lim = mn === mx ? `S${mx}` : `S${mn}–S${mx}`;
                return `
                  <div class="ss-srv-fact">
                    <span class="ss-srv-fact-label">${esc(grp.label)}</span>
                    <strong class="ss-dir-mount-val">${Math.round(grp.count)} × ${lim}</strong>
                  </div>
                `;
              }).join('')}
            </div>
          ` : ''}
        </div>
      `;
    }

    let weaponHtml = '';
    const modes = item.weapon_stats?.modes ?? [];
    if (item.weapon_stats?.status && modes.length > 0) {
      weaponHtml = `
        <div class="ss-srv-subcard">
          <div class="ss-srv-subhead">STOCK WEAPON PERFORMANCE · GAME FILES</div>
          ${modes.map((m) => `
            <div class="ss-dir-weapon-mode">
              <div class="ss-dir-mode-name">${esc(m.name || 'Primary')} · direct-hit stock burst</div>
              <div class="ss-dir-kpi-grid">
                <div class="ss-srv-fact"><span class="ss-srv-fact-label">Alpha / Shot</span><strong>${fmtStat(m.alpha)}</strong></div>
                <div class="ss-srv-fact"><span class="ss-srv-fact-label">Burst DPS</span><strong>${fmtStat(m.burst_dps)}</strong></div>
                <div class="ss-srv-fact"><span class="ss-srv-fact-label">Fire Rate</span><strong>${fmtStat(m.rpm)} RPM</strong></div>
                <div class="ss-srv-fact"><span class="ss-srv-fact-label">Velocity</span><strong>${fmtStat(m.projectile_speed)} m/s</strong></div>
              </div>
              ${(m.distortion_alpha ?? 0) > 0 ? `<div class="ss-muted-text">Distortion: ${fmtStat(m.distortion_alpha)} / shot · ${fmtStat(m.distortion_dps)} DPS</div>` : ''}
            </div>
          `).join('')}
        </div>
      `;
    }

    let wikeloHtml = '';
    if (isWikelo) {
      const favors = Number(wikelo?.favors ?? 0);
      const reqItems = wikelo?.items ?? [];
      wikeloHtml = `
        <div class="ss-srv-subcard ss-dir-wikelo-card">
          <div class="ss-srv-subhead-row">
            <span class="ss-srv-subhead">WIKELO TURN-IN REQUIREMENTS</span>
            <span class="ss-srv-pill is-ok">NO aUEC COST · BARTER ONLY</span>
          </div>
          <div class="ss-dir-wikelo-contract">
            <strong>CONTRACT: &ldquo;${esc(wikelo?.task || 'Wikelo Barter Turn-in')}&rdquo;</strong>
            <span class="ss-muted-text">Deliver required Favors and components via station freight elevator.</span>
          </div>
          ${favors > 0 ? `
            <div class="ss-dir-wikelo-favors">
              <strong>${esc(wikelo?.favors_label || `${favors} × Wikelo Favors`)}</strong>
              <span class="ss-muted-text">1 Favor per turn-in: 50× MG Scrip · 50× Council Scrip · 50× Carinite · 12× Irradiated Valakkar Pearls (AA)</span>
            </div>
          ` : ''}
          ${reqItems.length > 0 ? `
            <div class="ss-srv-subhead">REQUIRED TURN-IN ITEMS</div>
            <div class="ss-srv-loc-list">
              ${reqItems.map((req) => {
                const reqName = String(req.name || req.label || '');
                const qtyMatch = String(req.label || req.name || '').match(/^(\d+)\s*[×x]/i);
                const qty = Math.max(1, Number((req as { amount?: number }).amount ?? (qtyMatch ? qtyMatch[1] : 1)));
                const matchKey = Object.keys(metaCosts).find((k) => reqName.toLowerCase().includes(k.toLowerCase()));
                if (matchKey) {
                  const detail = (qty > 1 ? `Total for ${qty}: ` : 'Craft: ') + metaCosts[matchKey](qty);
                  return `<button type="button" class="ss-srv-loc-chip is-clickable" data-dir-action="open_blueprint" data-dir-bp="${esc(matchKey)}" title="Click to view ${esc(matchKey)} blueprint"><strong>${esc(req.label || req.name)}</strong><span>${esc(detail)} · Click for blueprint</span></button>`;
                }
                return `<div class="ss-srv-loc-chip"><strong>${esc(req.label || req.name)}</strong>${req.detail ? `<span>${esc(req.detail)}</span>` : ''}</div>`;
              }).join('')}
            </div>
          ` : ''}
          <div class="ss-muted-text">
            ${esc(wikelo?.locations || 'Wikelo Emporiums: Dasi Station (Hurston) · Selo Station (Crusader) · Kinga Station (microTech)')}<br/>
            ${esc(wikelo?.prerequisite || 'Prerequisite: Complete "Wikelo Arrive to System" contract')}
          </div>
        </div>
      `;
    }

    let shopsHtml = '';
    if (!isWikelo && item.kind !== 'Blueprint' && item.item_id) {
      const shops = this.state?.shops;
      const playerLoc = this.state?.player_location;
      const annotated: (DirectoryShopListing & { locTier: 2 | 1 | 0; locLabel: string })[] = (shops?.rows ?? [])
        .map((r) => {
          const m = matchShopLocation(playerLoc, r.shop, r.place);
          return { ...r, locTier: m.tier, locLabel: m.label };
        })
        .sort((a, b) => {
          if (a.locTier !== b.locTier) return b.locTier - a.locTier;
          return (a.price ?? 0) - (b.price ?? 0);
        });

      shopsHtml = `
        <div class="ss-srv-subcard">
          <div class="ss-srv-subhead-row">
            <span class="ss-srv-subhead">WHERE TO BUY (UEX IN-GAME SHOPS)</span>
            ${shops?.checked_label ? `<span class="ss-muted-text">Checked ${esc(shops.checked_label)}</span>` : ''}
          </div>
          ${annotated.length === 0
            ? `<div class="ss-muted-text">${shops?.loading ? 'Checking live shop prices…' : shops?.error ? 'Shop lookup unavailable. Retrying automatically.' : 'No retail UEX listings reported for this item.'}</div>`
            : `<div class="ss-dir-shop-list">
                ${annotated.map((s) => `
                  <div class="ss-dir-shop-row ${s.locTier === 2 ? 'is-here' : s.locTier === 1 ? 'is-nearby' : ''}">
                    <div class="ss-dir-shop-info">
                      <div class="ss-dir-shop-title-row">
                        <strong>${esc(s.shop)}</strong>
                        ${s.locTier === 2 ? `<span class="ss-srv-pill is-amber">${esc(s.locLabel)}</span>` : s.locTier === 1 ? `<span class="ss-srv-pill is-accent">${esc(s.locLabel)}</span>` : ''}
                      </div>
                      <div class="ss-muted-text">${esc(s.place)}${s.reported_label ? ` · ${esc(s.reported_label)}` : ''}${s.patch_label ? ` · ${esc(s.patch_label)}` : ''}</div>
                    </div>
                    <div class="ss-dir-shop-price">
                      <strong class="${s.deal === 'lowest' ? 'is-lowest' : s.deal === 'higher' ? 'is-higher' : ''}">${fmtPrice(s.price)} aUEC</strong>
                      ${s.deal === 'lowest' ? '<span class="ss-srv-pill is-live">Lowest</span>' : s.delta_vs_lowest ? `<span class="ss-srv-pill is-warn">+${fmtPrice(s.delta_vs_lowest)}</span>` : ''}
                    </div>
                  </div>
                `).join('')}
              </div>`}
        </div>
      `;
    }

    el.innerHTML = `
      <div class="ss-dir-detail-inner">
        <div class="ss-srv-detail-head">
          <div>
            <div class="ss-srv-eyebrow">${esc(kindBadge)}${item.manufacturer ? ` · ${esc(item.manufacturer.toUpperCase())}` : ''}${item.category ? ` · ${esc(item.category)}` : ''}</div>
            <h2 class="ss-srv-detail-title">${esc(item.name)}</h2>
          </div>
          <div class="ss-diary-list-actions">
            ${item.kind === 'Blueprint' ? `<button type="button" class="ss-btn ss-btn-accent" data-dir-action="open_blueprint" data-dir-bp="${esc(item.name)}">Open in Blueprints →</button>` : ''}
            ${item.manual_inventory ? `<button type="button" class="ss-dir-manual-btn ${item.manual_owned ? 'is-owned' : ''}" data-dir-manual-owned="${esc(item.id)}" aria-pressed="${item.manual_owned ? 'true' : 'false'}">${item.manual_owned ? '✓ Owned' : '+ Mark owned'}</button>` : ''}
            <button type="button" class="ss-btn ss-btn-default" data-dir-fav="${esc(item.id)}">
              ${item.favorite ? '★ Favorited' : '☆ Favorite'}
            </button>
          </div>
        </div>

        ${shipHtml}
        ${weaponHtml}
        ${wikeloHtml}
        ${shopsHtml}

        ${item.detail ? `
          <div class="ss-srv-subcard">
            <div class="ss-srv-subhead">${item.kind === 'Blueprint' ? 'CRAFTING & ACQUISITION NOTES' : 'ITEM DETAILS'}</div>
            <pre class="ss-dir-detail-text">${esc(item.detail)}</pre>
          </div>
        ` : ''}
      </div>
    `;
  }
}
