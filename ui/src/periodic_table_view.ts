import type { DesktopBridge, KnickKnackItem, KnickKnacksState } from './bridge';
import rawPeriodicCatalog from '../../data/periodic_table.json';

export type PeriodicTargetColor = 'cyan' | 'red';

export type PeriodicFilterKey =
  | 'all'
  | 'owned'
  | 'targeted'
  | 'ship_ore'
  | 'roc_ore'
  | 'fps_ore'
  | 'harvestable'
  | 'crafting'
  | 'wikelo';

export interface PeriodicLocationEntry {
  location: string;
  system: string;
  kind: string;
  chance: number | null;
  family?: string;
}

export interface PeriodicRefineryEntry {
  station: string;
  system: string;
  bonus_pct: number;
}

export interface PeriodicBlueprintSample {
  name: string;
  type: string;
  slot: string;
}

export interface PeriodicWikeloTrade {
  reward: string;
  mission: string;
  recipe_item: string;
  is_ship: boolean;
}

export interface PeriodicRigAdvisor {
  verdict_badge: string;
  verdict_tone: string;
  recommended_ship: string;
  why_this_rig: string;
  avoid_warning: string;
  recommended_lasers: string[];
  recommended_modules: string[];
  recommended_gadget: string;
  crack_notes: string;
}

export interface PeriodicMaterialEntry {
  number: number;
  symbol: string;
  name: string;
  aliases: string[];
  family: 'ship_ore' | 'roc_ore' | 'fps_ore' | 'harvestable';
  families: string[];
  sub_family: string;
  rarity: string;
  grid_row: number;
  grid_col: number;
  instability: number;
  resistance: number;
  optimal_window_midpoint: number;
  optimal_window_thinness: number;
  est_window_pct: number;
  explosion_multiplier: number;
  cluster_factor: number;
  density_g_cm3: number | null;
  volatile: boolean;
  health_decay_per_sec: number | null;
  base_signature: number | null;
  max_cluster: number | null;
  systems: string[];
  quality_bands: number[];
  description: string;
  harvest_method?: string;
  locations: PeriodicLocationEntry[];
  refineries: PeriodicRefineryEntry[];
  crafting: {
    blueprint_count: number;
    top_stats: string[];
    samples: PeriodicBlueprintSample[];
  };
  wikelo: {
    trade_count: number;
    trades: PeriodicWikeloTrade[];
  };
  rig_advisor: PeriodicRigAdvisor;
}

interface PeriodicCatalogPayload {
  schema: number;
  game_version: string;
  counts: Record<string, number>;
  elements: PeriodicMaterialEntry[];
}

export interface OwnedMaterialSummary {
  totalUnits: number;
  totalScu: number;
  isCargoScu: boolean;
  maxQuality: number | null;
  minQuality: number | null;
  stacks: KnickKnackItem[];
  locations: string[];
}

const CATALOG = rawPeriodicCatalog as unknown as PeriodicCatalogPayload;

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatScu(scu: number): string {
  if (scu >= 10) return scu.toFixed(1).replace(/\.0$/, '');
  if (scu >= 1) return scu.toFixed(2).replace(/\.?0+$/, '');
  return scu.toFixed(3).replace(/\.?0+$/, '');
}

export function normalizeMaterialKey(name: string): string {
  return String(name || '')
    .replace(/\s*\((?:ore|raw)\)\s*$/i, '')
    .replace(/^raw\s+/i, '')
    .replace(/aluminium/gi, 'aluminum')
    .replace(/quantanium/gi, 'quantainium')
    .replace(/pressurized\s+ice/gi, 'ice')
    .replace(/[^a-z0-9]/gi, '')
    .toLowerCase();
}

/**
 * Smoothly interpolates an element's radial back-glow RGB color from
 * cool blue (0 instability) through amber (500) to volatile crimson red (1000).
 * Harvestables return distinct calm organic hues so they read cleanly on the bottom strip.
 */
export function computeInstabilityGlowRgb(
  instability: number,
  family: string,
  subFamily: string,
): { rgb: string; hex: string; label: string } {
  if (family === 'harvestable') {
    if (subFamily === 'fauna') {
      return { rgb: '245, 158, 11', hex: '#f59e0b', label: 'Fauna Trophy' };
    }
    if (subFamily === 'fungus') {
      return { rgb: '20, 184, 166', hex: '#14b8a6', label: 'Cavern Fungus' };
    }
    return { rgb: '34, 197, 94', hex: '#22c55e', label: 'Wild Flora' };
  }

  const t = Math.max(0, Math.min(1, Number(instability || 0) / 1000));
  const stops: Array<{ at: number; r: number; g: number; b: number }> = [
    { at: 0.0, r: 56, g: 189, b: 248 },   // Cool Blue (0)
    { at: 0.28, r: 59, g: 130, b: 246 },  // Cobalt Blue (280)
    { at: 0.50, r: 245, g: 158, b: 11 },  // Amber Gold (500)
    { at: 0.72, r: 249, g: 115, b: 22 },  // Deep Orange (720)
    { at: 1.0, r: 239, g: 68, b: 68 },    // Volatile Crimson Red (1000)
  ];

  let lo = stops[0];
  let hi = stops[stops.length - 1];
  for (let i = 0; i < stops.length - 1; i++) {
    if (t >= stops[i].at && t <= stops[i + 1].at) {
      lo = stops[i];
      hi = stops[i + 1];
      break;
    }
  }
  const span = Math.max(0.0001, hi.at - lo.at);
  const f = (t - lo.at) / span;
  const r = Math.round(lo.r + (hi.r - lo.r) * f);
  const g = Math.round(lo.g + (hi.g - lo.g) * f);
  const b = Math.round(lo.b + (hi.b - lo.b) * f);
  const hex = `#${[r, g, b].map((c) => c.toString(16).padStart(2, '0')).join('')}`;

  let label = 'Calm';
  if (instability >= 850) label = 'Extreme Volatile';
  else if (instability >= 600) label = 'High Instability';
  else if (instability >= 350) label = 'Moderate Instability';
  else if (instability >= 100) label = 'Low Instability';
  return { rgb: `${r}, ${g}, ${b}`, hex, label };
}

export function getExtractionTag(el: PeriodicMaterialEntry): { text: string; cls: string } {
  if (el.family === 'ship_ore') return { text: 'SHIP', cls: 'is-ship' };
  if (el.sub_family === 'roc_fps') return { text: 'ROC+HAND', cls: 'is-roc-fps' };
  if (el.family === 'roc_ore') return { text: 'ROC', cls: 'is-roc' };
  if (el.family === 'fps_ore') return { text: 'HAND', cls: 'is-fps' };
  if (el.sub_family === 'fauna') return { text: 'FAUNA', cls: 'is-fauna' };
  if (el.sub_family === 'fungus') return { text: 'FUNGUS', cls: 'is-fungus' };
  return { text: 'FLORA', cls: 'is-flora' };
}

export function buildOwnedMaterialIndex(
  items: KnickKnackItem[],
  elements: PeriodicMaterialEntry[],
): Map<string, OwnedMaterialSummary> {
  const aliasToSymbol = new Map<string, string>();
  for (const el of elements) {
    aliasToSymbol.set(normalizeMaterialKey(el.name), el.symbol);
    for (const al of el.aliases ?? []) {
      aliasToSymbol.set(normalizeMaterialKey(al), el.symbol);
    }
  }

  const bySymbol = new Map<string, OwnedMaterialSummary>();
  for (const item of items) {
    const low = item.name.toLowerCase();
    // Skip processed bottles/juices even if name overlaps
    if (item.sub_type === 'Drink' || item.sub_type === 'Food' || low.includes('water bottle') || low.includes('fruit juice')) {
      continue;
    }
    const key = normalizeMaterialKey(item.name);
    let sym = aliasToSymbol.get(key);
    // Match trophy/pearl grade variants cleanly (e.g. "Irradiated Kopion Horn", "Irradiated Valakkar Pearl (Grade AA)")
    if (!sym) {
      if (low.includes('valakkar pearl')) sym = 'Vp';
      else if (low.includes('valakkar fang')) sym = 'Vf';
      else if (low.includes('kopion horn')) sym = 'Kh';
      else if (low.includes('quasi grazer egg')) sym = 'Qe';
      else if (low.includes('quasi grazer tongue')) sym = 'Qt';
      else if (low.includes('yormandi eye')) sym = 'Ye';
      else if (low.includes('yormandi tongue')) sym = 'Yt';
    }
    if (!sym) continue;

    let entry = bySymbol.get(sym);
    if (!entry) {
      entry = {
        totalUnits: 0,
        totalScu: 0,
        isCargoScu: false,
        maxQuality: null,
        minQuality: null,
        stacks: [],
        locations: [],
      };
      bySymbol.set(sym, entry);
    }
    entry.totalUnits += item.quantity;
    if (item.total_scu && item.total_scu > 0) {
      entry.totalScu += item.total_scu;
      if (item.is_cargo_scu) entry.isCargoScu = true;
    }
    if (typeof item.max_quality === 'number') {
      entry.maxQuality = entry.maxQuality === null ? item.max_quality : Math.max(entry.maxQuality, item.max_quality);
    }
    if (typeof item.min_quality === 'number') {
      entry.minQuality = entry.minQuality === null ? item.min_quality : Math.min(entry.minQuality, item.min_quality);
    }
    if (item.location_name && !entry.locations.includes(item.location_name)) {
      entry.locations.push(item.location_name);
    }
    entry.stacks.push(item);
  }
  return bySymbol;
}

export function matchesPeriodicFilter(
  el: PeriodicMaterialEntry,
  filter: PeriodicFilterKey,
  query: string,
  ownedMap: Map<string, OwnedMaterialSummary>,
  targets?: Map<string, PeriodicTargetColor>,
): boolean {
  const owned = ownedMap.get(el.symbol);
  if (filter === 'owned' && (!owned || owned.totalUnits <= 0)) return false;
  if (filter === 'targeted' && !targets?.has(el.symbol)) return false;
  if (filter === 'ship_ore' && el.family !== 'ship_ore') return false;
  if (filter === 'roc_ore' && el.family !== 'roc_ore' && !el.families.includes('roc_ore')) return false;
  if (filter === 'fps_ore' && el.family !== 'fps_ore' && !el.families.includes('fps_ore')) return false;
  if (filter === 'harvestable' && el.family !== 'harvestable') return false;
  if (filter === 'crafting' && el.crafting.blueprint_count <= 0) return false;
  if (filter === 'wikelo' && el.wikelo.trade_count <= 0) return false;

  const q = query.trim().toLowerCase();
  if (!q) return true;
  const hay = [
    el.name,
    el.symbol,
    el.rarity,
    el.family,
    el.sub_family,
    el.description,
    el.rig_advisor.verdict_badge,
    el.rig_advisor.recommended_ship,
    ...el.aliases,
    ...el.systems,
    ...el.locations.map((l) => l.location),
    ...el.crafting.samples.map((s) => s.name),
    ...el.wikelo.trades.map((w) => w.reward),
  ]
    .join(' ')
    .toLowerCase();
  return hay.includes(q);
}

export class PeriodicTableController {
  private static readonly TARGETS_STORAGE_KEY = 'synthscan.periodic_targets.v1';
  private readonly root: HTMLElement;
  private readonly bridge?: DesktopBridge;
  private elements: PeriodicMaterialEntry[] = CATALOG.elements;
  private selectedSymbol = 'Lr';
  private filter: PeriodicFilterKey = 'all';
  private query = '';
  private ownedMap = new Map<string, OwnedMaterialSummary>();
  private targets = new Map<string, PeriodicTargetColor>();
  private state: KnickKnacksState | null = null;
  private readonly keyToSymbol = new Map<string, string>();
  private pendingTargetUntil = new Map<string, number>();

  constructor(root: HTMLElement, bridge?: DesktopBridge) {
    this.root = root;
    this.bridge = bridge;
    for (const el of this.elements) {
      this.keyToSymbol.set(normalizeMaterialKey(el.name), el.symbol);
    }
    for (const el of this.elements) {
      for (const al of el.aliases ?? []) {
        const k = normalizeMaterialKey(al);
        if (!this.keyToSymbol.has(k)) {
          this.keyToSymbol.set(k, el.symbol);
        }
      }
    }
    this.loadTargets();
  }

  private resolveSymbolForTargetName(name: string): string | undefined {
    const k = normalizeMaterialKey(name);
    if (!k) return undefined;
    const direct = this.keyToSymbol.get(k);
    if (direct) return direct;
    const low = name.toLowerCase();
    if (low.includes('valakkar pearl')) return 'Vp';
    if (low.includes('valakkar fang')) return 'Vf';
    if (low.includes('kopion horn')) return 'Kh';
    if (low.includes('quasi grazer egg')) return 'Qe';
    return undefined;
  }

  private loadTargets(): void {
    try {
      const raw = globalThis.localStorage?.getItem(PeriodicTableController.TARGETS_STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as Record<string, unknown>;
      for (const [sym, col] of Object.entries(parsed)) {
        if ((col === 'cyan' || col === 'red') && this.elements.some((e) => e.symbol === sym)) {
          this.targets.set(sym, col);
        }
      }
    } catch {
      // Ignore storage failures in sandboxed/test environments
    }
  }

  private saveTargets(): void {
    try {
      const obj: Record<string, PeriodicTargetColor> = {};
      for (const [sym, col] of this.targets.entries()) {
        obj[sym] = col;
      }
      globalThis.localStorage?.setItem(
        PeriodicTableController.TARGETS_STORAGE_KEY,
        JSON.stringify(obj),
      );
    } catch {
      // Ignore storage failures in sandboxed/test environments
    }
  }

  private syncTargetsFromState(state: KnickKnacksState | null): void {
    if (!state?.synth_targets) return;
    const now = Date.now();
    const fromBackend = new Map<string, PeriodicTargetColor>();
    for (const name of state.synth_targets.cyan ?? []) {
      const sym = this.resolveSymbolForTargetName(name);
      if (sym) fromBackend.set(sym, 'cyan');
    }
    for (const name of state.synth_targets.red ?? []) {
      const sym = this.resolveSymbolForTargetName(name);
      if (sym) fromBackend.set(sym, 'red');
    }

    const next = new Map<string, PeriodicTargetColor>();
    for (const el of this.elements) {
      const pendingUntil = this.pendingTargetUntil.get(el.symbol) ?? 0;
      if (now < pendingUntil) {
        const localChoice = this.targets.get(el.symbol);
        if (localChoice) next.set(el.symbol, localChoice);
      } else {
        this.pendingTargetUntil.delete(el.symbol);
        const backendChoice = fromBackend.get(el.symbol);
        if (backendChoice) next.set(el.symbol, backendChoice);
      }
    }
    this.targets = next;
    this.saveTargets();
  }

  public getTarget(symbol: string): PeriodicTargetColor | null {
    return this.targets.get(symbol) ?? null;
  }

  public setTarget(symbol: string, color: PeriodicTargetColor | null): void {
    const el = this.elements.find((e) => e.symbol === symbol);
    if (!el) return;
    if (color === null) {
      this.targets.delete(symbol);
    } else {
      this.targets.set(symbol, color);
    }
    this.pendingTargetUntil.set(symbol, Date.now() + 1200);
    this.saveTargets();
    this.render();
    if (this.bridge) {
      void this.bridge.sendCommand({
        action: 'knick_knacks_set_target',
        material: el.name,
        target: color ?? 'clear',
      });
    }
  }

  public cycleTarget(symbol: string): PeriodicTargetColor | null {
    const cur = this.targets.get(symbol) ?? null;
    const next: PeriodicTargetColor | null = cur === null ? 'cyan' : cur === 'cyan' ? 'red' : null;
    this.setTarget(symbol, next);
    return next;
  }

  public getMaterialCount(): number {
    return this.elements.length;
  }

  public getOwnedCount(state: KnickKnacksState | null): number {
    if (!state) return 0;
    return buildOwnedMaterialIndex(state.items ?? [], this.elements).size;
  }

  public setState(state: KnickKnacksState | null, query: string): void {
    this.state = state;
    this.query = query;
    this.ownedMap = buildOwnedMaterialIndex(state?.items ?? [], this.elements);
    this.syncTargetsFromState(state);
    // Ensure selected element remains valid
    if (!this.elements.some((e) => e.symbol === this.selectedSymbol)) {
      this.selectedSymbol = this.elements[0]?.symbol ?? 'Lr';
    }
    this.render();
  }

  public setFilter(filter: PeriodicFilterKey): void {
    this.filter = filter;
    this.render();
  }

  public selectSymbol(symbol: string): void {
    if (this.elements.some((e) => e.symbol === symbol)) {
      this.selectedSymbol = symbol;
      this.render();
    }
  }

  public render(): void {
    const mineables = this.elements.filter((e) => e.family !== 'harvestable');
    const harvestables = this.elements.filter((e) => e.family === 'harvestable');
    const q = this.query.trim();
    const matchCount = this.elements.filter((e) =>
      matchesPeriodicFilter(e, this.filter, q, this.ownedMap, this.targets),
    ).length;

    const filterDefs: Array<{ key: PeriodicFilterKey; label: string; count: number }> = [
      { key: 'all', label: 'All Elements', count: this.elements.length },
      { key: 'targeted', label: 'Targeted', count: this.targets.size },
      { key: 'owned', label: 'In My Storage', count: this.ownedMap.size },
      { key: 'ship_ore', label: 'Ship Ores', count: mineables.filter((e) => e.family === 'ship_ore').length },
      { key: 'roc_ore', label: 'ROC / Vehicle', count: mineables.filter((e) => e.families.includes('roc_ore')).length },
      { key: 'fps_ore', label: 'Hand (FPS)', count: mineables.filter((e) => e.families.includes('fps_ore')).length },
      { key: 'harvestable', label: 'Harvestables', count: harvestables.length },
      { key: 'crafting', label: 'Crafting Uses', count: this.elements.filter((e) => e.crafting.blueprint_count > 0).length },
      { key: 'wikelo', label: 'Wikelo Trades', count: this.elements.filter((e) => e.wikelo.trade_count > 0).length },
    ];

    const filterHtml = filterDefs
      .map(
        (d) =>
          `<button type="button" class="ss-kk-cat-btn${this.filter === d.key ? ' is-active' : ''}" data-pt-filter="${d.key}">${esc(d.label)} <span class="ss-kk-cat-count ss-mono">${d.count}</span></button>`,
      )
      .join('');

    const showMineablesBlock = this.filter !== 'harvestable';
    const showHarvestablesBlock =
      this.filter === 'all' ||
      this.filter === 'harvestable' ||
      this.filter === 'owned' ||
      this.filter === 'targeted' ||
      this.filter === 'crafting' ||
      this.filter === 'wikelo' ||
      q.length > 0;

    // Split Ship Ores (rows 1..3) and ROC+FPS Gems (rows 4..5)
    const shipOres = mineables.filter((e) => e.family === 'ship_ore');
    const groundFpsOres = mineables.filter((e) => e.family !== 'ship_ore');

    const renderTile = (el: PeriodicMaterialEntry, inGrid: boolean): string => {
      const matched = matchesPeriodicFilter(el, this.filter, q, this.ownedMap, this.targets);
      if ((this.filter !== 'all' || q.length > 0) && !matched && !inGrid) {
        return '';
      }
      const dimmed = (this.filter !== 'all' || q.length > 0) && !matched;
      const glow = computeInstabilityGlowRgb(el.instability, el.family, el.sub_family);
      const tag = getExtractionTag(el);
      const owned = this.ownedMap.get(el.symbol);
      const targetColor = this.targets.get(el.symbol) ?? null;
      const isSelected = el.symbol === this.selectedSymbol;
      const gridPosStyle = inGrid ? `grid-row:${el.grid_row};grid-column:${el.grid_col};` : '';
      const style = `${gridPosStyle}--pt-glow:${glow.rgb};`;

      let ownedBadge = '';
      if (owned && owned.totalUnits > 0) {
        const amtLabel =
          owned.isCargoScu && owned.totalScu > 0
            ? `${formatScu(owned.totalScu)} SCU`
            : `${owned.totalUnits.toLocaleString()}×`;
        const qTag = owned.maxQuality !== null ? ` Q${owned.maxQuality}` : '';
        ownedBadge = `<span class="ss-pt-owned ss-mono">${esc(amtLabel + qTag)}</span>`;
      } else {
        const subStat =
          el.family === 'harvestable'
            ? el.rarity
            : `${Math.round(el.instability)} INST`;
        ownedBadge = `<span class="ss-pt-substat ss-mono">${esc(subStat)}</span>`;
      }

      const volatileCls = el.volatile || el.instability >= 850 ? ' is-volatile' : '';
      const targetCls = targetColor ? ` is-target-${targetColor}` : '';
      const targetAttr = targetColor ? ` data-pt-target="${targetColor}"` : '';
      const targetPip = targetColor
        ? `<span class="ss-pt-target-pip is-${targetColor}" title="${targetColor === 'cyan' ? 'Cyan Target' : 'Red Target'}"></span>`
        : '';

      return `
        <button
          type="button"
          class="ss-pt-cell${isSelected ? ' is-selected' : ''}${dimmed ? ' is-dimmed' : ''}${owned ? ' is-owned' : ''}${volatileCls}${targetCls}"
          data-pt-symbol="${esc(el.symbol)}"${targetAttr}
          style="${style}"
          title="${esc(el.name)} (${esc(el.symbol)}) — ${esc(tag.text)} · Instability ${Math.round(el.instability)} · Right-click to target"
        >
          ${targetPip}
          <div class="ss-pt-cell-top">
            <span class="ss-pt-num ss-mono">${el.number}</span>
            <span class="ss-pt-kind ${tag.cls}">${esc(tag.text)}</span>
          </div>
          <div class="ss-pt-sym">${esc(el.symbol)}</div>
          <div class="ss-pt-name">${esc(el.name)}</div>
          <div class="ss-pt-cell-bot">${ownedBadge}</div>
        </button>
      `;
    };

    // Legend card occupies the classic Periodic gap in Row 1 Cols 4..6!
    const periodGapLegend =
      this.filter === 'all' && !q
        ? `
        <div class="ss-pt-legend-bridge" style="grid-row:1;grid-column:4 / span 3;">
          <div class="ss-pt-legend-title">Instability Back-Glow Spectrum</div>
          <div class="ss-pt-legend-bar" aria-hidden="true"></div>
          <div class="ss-pt-legend-labels ss-mono">
            <span>0 Calm (Blue)</span>
            <span>500 Amber</span>
            <span>1000 Volatile (Red)</span>
          </div>
          <div class="ss-pt-legend-badges">
            <span class="ss-pt-kind is-ship">SHIP LASER</span>
            <span class="ss-pt-kind is-roc">ROC VEHICLE</span>
            <span class="ss-pt-kind is-fps">HAND OREBIT</span>
            <span class="ss-pt-kind is-flora">HARVESTABLE</span>
          </div>
        </div>`
        : '';

    const shipGridHtml =
      showMineablesBlock && this.filter !== 'roc_ore' && this.filter !== 'fps_ore'
        ? `
        <div class="ss-pt-section-head">
          <span>Ship Mineable Periodic Table</span>
          <span class="ss-pt-section-hint">Click for Data.p4k advisor · Right-click any tile to mark target (Cyan → Red → Clear)</span>
        </div>
        <div class="ss-pt-grid" id="ss-pt-ship-grid">
          ${periodGapLegend}
          ${shipOres.map((e) => renderTile(e, this.filter === 'all' && !q)).join('')}
        </div>`
        : '';

    const groundFpsHtml =
      showMineablesBlock
        ? `
        <div class="ss-pt-section-head ss-pt-subhead">
          <span>ROC &amp; Hand (FPS) Mineables</span>
          <span class="ss-pt-section-hint">Surface gems &amp; cave crystals — calibrated for ATLS GEO / ROC / Multi-Tool OreBit</span>
        </div>
        <div class="ss-pt-strip-grid" id="ss-pt-gem-grid">
          ${groundFpsOres
            .map((e) => renderTile(e, false))
            .join('')}
        </div>`
        : '';

    const harvestGridHtml = showHarvestablesBlock
      ? `
        <div class="ss-pt-section-head ss-pt-harvest-head">
          <span>Harvestables Strip — Flora, Fungi &amp; Fauna Gatherables</span>
          <span class="ss-pt-section-hint">Biome foraging &amp; creature trophies — separate from rock mining</span>
        </div>
        <div class="ss-pt-strip-grid ss-pt-harvest-grid" id="ss-pt-harvest-grid">
          ${harvestables
            .map((e) => renderTile(e, false))
            .join('')}
        </div>`
      : '';

    const selected = this.elements.find((e) => e.symbol === this.selectedSymbol) ?? this.elements[0];
    const dossierHtml = selected ? this.renderDossier(selected) : '';

    this.root.innerHTML = `
      <div class="ss-pt-toolbar">
        <div class="ss-pt-filter-pills">${filterHtml}</div>
        <div class="ss-pt-match-count ss-mono">${matchCount} / ${this.elements.length} shown</div>
      </div>
      <div class="ss-pt-board-card">
        ${shipGridHtml}
        ${groundFpsHtml}
        ${harvestGridHtml}
      </div>
      <div class="ss-pt-dossier-wrap" id="ss-pt-dossier">
        ${dossierHtml}
      </div>
    `;

    this.root.querySelectorAll<HTMLButtonElement>('[data-pt-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = (btn.dataset.ptFilter ?? 'all') as PeriodicFilterKey;
        this.setFilter(key);
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>('[data-pt-symbol]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const sym = btn.dataset.ptSymbol ?? '';
        this.selectSymbol(sym);
      });
      btn.addEventListener('contextmenu', (ev) => {
        ev.preventDefault();
        const sym = btn.dataset.ptSymbol ?? '';
        this.cycleTarget(sym);
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>('[data-pt-set-target]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const sym = btn.dataset.ptTargetSymbol ?? '';
        const mode = btn.dataset.ptSetTarget ?? 'clear';
        const color: PeriodicTargetColor | null = mode === 'cyan' || mode === 'red' ? mode : null;
        this.setTarget(sym, color);
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>('[data-pt-open-blueprint]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const blueprint = btn.dataset.ptOpenBlueprint ?? '';
        if (blueprint) void this.bridge?.sendCommand({ action: 'open_blueprint', blueprint });
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>('[data-pt-open-material]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const material = btn.dataset.ptOpenMaterial ?? '';
        if (material) void this.bridge?.sendCommand({ action: 'open_blueprints_material', material });
      });
    });
  }

  private renderDossier(el: PeriodicMaterialEntry): string {
    const glow = computeInstabilityGlowRgb(el.instability, el.family, el.sub_family);
    const tag = getExtractionTag(el);
    const owned = this.ownedMap.get(el.symbol);
    const resPct = Math.round(el.resistance * 100);
    const instPct = Math.max(0, Math.min(100, Math.round((el.instability / 1000) * 100)));
    const adv = el.rig_advisor;

    const systemsBadges = (el.systems ?? [])
      .map((s) => `<span class="ss-kk-sys-tag">${esc(s)}</span>`)
      .join(' ');

    const volatileBanner = el.volatile
      ? `<div class="ss-pt-volatile-alert">VOLATILE CARGO — Quantainium decays continuously (${el.health_decay_per_sec ?? 0.0675}/sec HP decay) and detonates if timer expires before refining/storing.</div>`
      : '';

    const statsBlock =
      el.family === 'harvestable'
        ? `
          <div class="ss-pt-metric"><span>Category</span><strong>${esc(el.sub_family.toUpperCase())}</strong></div>
          <div class="ss-pt-metric"><span>Rarity</span><strong>${esc(el.rarity)}</strong></div>
          <div class="ss-pt-metric"><span>Method</span><strong>${esc(el.rig_advisor.verdict_badge)}</strong></div>
          <div class="ss-pt-metric"><span>Quality Bands</span><strong class="ss-mono">${el.quality_bands.length ? `Q${el.quality_bands[0]}–Q${el.quality_bands[el.quality_bands.length - 1]}` : '1–1000'}</strong></div>
        `
        : `
          <div class="ss-pt-metric"><span>Instability</span><strong class="ss-mono" style="color:${glow.hex};">${Math.round(el.instability)} / 1000 (${esc(glow.label)})</strong></div>
          <div class="ss-pt-metric"><span>Resistance</span><strong class="ss-mono">${resPct > 0 ? `+${resPct}%` : `${resPct}%`}</strong></div>
          <div class="ss-pt-metric"><span>Optimal Window</span><strong class="ss-mono">~${el.est_window_pct}% width (Thin ${el.optimal_window_thinness})</strong></div>
          <div class="ss-pt-metric"><span>Explosion Mult</span><strong class="ss-mono">x${Math.round(el.explosion_multiplier)}</strong></div>
          <div class="ss-pt-metric"><span>Radar Base Sig</span><strong class="ss-mono">${el.base_signature ? `${el.base_signature.toLocaleString()} (max ${el.max_cluster})` : '—'}</strong></div>
          <div class="ss-pt-metric"><span>Density</span><strong class="ss-mono">${el.density_g_cm3 ? `${el.density_g_cm3} g/cm³` : '—'}</strong></div>
        `;

    const locationsHtml = el.locations.length
      ? el.locations
          .slice(0, 6)
          .map(
            (l) =>
              `<div class="ss-pt-list-row"><span>${esc(l.location)} <span class="ss-kk-sys-tag">${esc(l.system)}</span></span><span class="ss-mono">${l.chance !== null ? `${l.chance}%` : esc(l.kind)}</span></div>`,
          )
          .join('')
      : '<div class="ss-pt-empty-note">Check regional caves, outposts, or mission drops.</div>';

    const refineriesHtml = el.refineries.length
      ? el.refineries
          .slice(0, 6)
          .map((r) => {
            const cls = r.bonus_pct > 0 ? 'ss-text-ok' : r.bonus_pct < 0 ? 'ss-text-bad' : '';
            const sign = r.bonus_pct > 0 ? `+${r.bonus_pct}%` : `${r.bonus_pct}%`;
            return `<div class="ss-pt-list-row"><span>${esc(r.station)} <span class="ss-kk-sys-tag">${esc(r.system)}</span></span><strong class="ss-mono ${cls}">${sign}</strong></div>`;
          })
          .join('')
      : `<div class="ss-pt-empty-note">${el.family === 'ship_ore' ? 'Neutral 0% modifier across stations.' : 'Not refined — sold direct, bartered, or crafted raw.'}</div>`;

    const craftingHtml =
      el.crafting.blueprint_count > 0
        ? `
          <div class="ss-pt-subnote">Used in <strong class="ss-mono">${el.crafting.blueprint_count.toLocaleString()}</strong> crafting blueprints${el.crafting.top_stats.length ? ` · Boosts: <strong>${esc(el.crafting.top_stats.slice(0, 3).join(', '))}</strong>` : ''}</div>
          <div class="ss-pt-chips">
            ${el.crafting.samples
              .slice(0, 8)
              .map(
                (s) =>
                  `<button type="button" class="ss-kk-tier-chip is-clickable" data-pt-open-blueprint="${esc(s.name)}" title="Open ${esc(s.name)} in Blueprint Library">${esc(s.name)} <span class="ss-pt-chip-sub">(${esc(s.slot)})</span> <span class="ss-pt-chip-go">↗</span></button>`,
              )
              .join('')}
          </div>
        `
        : '<div class="ss-pt-empty-note">No direct crafting blueprint ingredient match recorded in current 4.10 catalog.</div>';

    const wikeloHtml =
      el.wikelo.trade_count > 0
        ? `
          <div class="ss-pt-subnote"><strong class="ss-mono">${el.wikelo.trade_count}</strong> Wikelo Emporium barter contracts accept this material:</div>
          <div class="ss-pt-chips">
            ${el.wikelo.trades
              .slice(0, 6)
              .map(
                (t) =>
                  `<span class="ss-kk-tier-chip${t.is_ship ? ' is-ship-reward' : ''}"><strong>${esc(t.reward)}</strong> <span class="ss-pt-chip-sub">(${esc(t.recipe_item)})</span></span>`,
              )
              .join('')}
          </div>
        `
        : '<div class="ss-pt-empty-note">No active Wikelo Emporium barter contract uses this directly.</div>';

    let ownedHtml = '<div class="ss-pt-empty-note">None currently in synced Knick-Knacks station storage.</div>';
    if (owned && owned.stacks.length > 0) {
      const stackRows = owned.stacks
        .slice(0, 8)
        .map((st) => {
          const qtyStr =
            st.is_cargo_scu && typeof st.total_scu === 'number' && st.total_scu > 0
              ? `${formatScu(st.total_scu)} SCU`
              : `${st.quantity.toLocaleString()}×`;
          const qStr = typeof st.max_quality === 'number' ? `Q${st.max_quality}` : 'Unrated';
          return `<div class="ss-pt-list-row"><span>${esc(st.name)} · <strong>${esc(st.location_name)}</strong> <span class="ss-pt-chip-sub">(${esc(st.container)})</span></span><span class="ss-mono">${esc(qtyStr)} · ${esc(qStr)}</span></div>`;
        })
        .join('');
      const summaryQty =
        owned.isCargoScu && owned.totalScu > 0
          ? `${formatScu(owned.totalScu)} SCU (${owned.totalUnits} boxes)`
          : `${owned.totalUnits.toLocaleString()} units`;
      ownedHtml = `
        <div class="ss-pt-owned-summary">In Storage: <strong class="ss-mono ss-text-ok">${esc(summaryQty)}</strong> across ${owned.locations.length} location(s)${owned.maxQuality !== null ? ` · Best <strong class="ss-mono">Q${owned.maxQuality}</strong>` : ''}</div>
        ${stackRows}
      `;
    }

    return `
      <div class="ss-pt-dossier" style="--pt-glow:${glow.rgb};">
        <div class="ss-pt-dossier-top">
          <div class="ss-pt-hero-tile" style="--pt-glow:${glow.rgb};">
            <span class="ss-pt-num ss-mono">${el.number}</span>
            <span class="ss-pt-hero-sym">${esc(el.symbol)}</span>
            <span class="ss-pt-kind ${tag.cls}">${esc(tag.text)}</span>
          </div>
          <div class="ss-pt-hero-info">
            <div class="ss-pt-hero-title-row">
              <h3>${esc(el.name)}</h3>
              <span class="ss-pt-rarity-pill">${esc(el.rarity)}</span>
              ${systemsBadges}
              <span class="ss-pt-verdict-pill tone-${esc(adv.verdict_tone)}">${esc(adv.verdict_badge)}</span>
              <span class="ss-pt-target-controls">
                <button type="button" class="ss-pt-target-btn is-cyan${this.targets.get(el.symbol) === 'cyan' ? ' is-active' : ''}" data-pt-set-target="cyan" data-pt-target-symbol="${esc(el.symbol)}">Target Cyan</button>
                <button type="button" class="ss-pt-target-btn is-red${this.targets.get(el.symbol) === 'red' ? ' is-active' : ''}" data-pt-set-target="red" data-pt-target-symbol="${esc(el.symbol)}">Target Red</button>
                ${this.targets.has(el.symbol) ? `<button type="button" class="ss-pt-target-btn is-clear" data-pt-set-target="clear" data-pt-target-symbol="${esc(el.symbol)}">Clear</button>` : ''}
              </span>
            </div>
            <p class="ss-pt-desc">${esc(el.description)}</p>
            ${
              el.family !== 'harvestable'
                ? `<div class="ss-pt-inst-meter">
                    <span class="ss-pt-inst-lbl">Instability: <strong class="ss-mono" style="color:${glow.hex};">${Math.round(el.instability)} / 1000</strong></span>
                    <div class="ss-pt-inst-track"><div class="ss-pt-inst-fill" style="width:${instPct}%;background:${glow.hex};"></div></div>
                  </div>`
                : ''
            }
          </div>
        </div>
        ${volatileBanner}

        <div class="ss-pt-dossier-cols">
          <div class="ss-pt-panel">
            <div class="ss-pt-panel-title">Rig &amp; Setup Advisor (Data.p4k Physics)</div>
            <div class="ss-pt-advisor-block">
              <div class="ss-pt-adv-row"><span>Recommended Rig</span><strong>${esc(adv.recommended_ship)}</strong></div>
              <p class="ss-pt-adv-why">${esc(adv.why_this_rig)}</p>
              <div class="ss-pt-avoid-box"><strong>Watch Out:</strong> ${esc(adv.avoid_warning)}</div>
              <div class="ss-pt-adv-row"><span>Laser Heads</span><strong>${esc(adv.recommended_lasers.join(' · '))}</strong></div>
              <div class="ss-pt-adv-row"><span>Modules</span><strong>${esc(adv.recommended_modules.join(' · '))}</strong></div>
              <div class="ss-pt-adv-row"><span>Gadget</span><strong>${esc(adv.recommended_gadget)}</strong></div>
            </div>
          </div>

          <div class="ss-pt-panel">
            <div class="ss-pt-panel-title">Physical Profile &amp; Locations</div>
            <div class="ss-pt-metrics-grid">${statsBlock}</div>
            <div class="ss-pt-subhead">Top Spawn Locations</div>
            <div class="ss-pt-list">${locationsHtml}</div>
            ${
              el.family === 'ship_ore'
                ? `<div class="ss-pt-subhead">Best Refinery Stations</div><div class="ss-pt-list">${refineriesHtml}</div>`
                : ''
            }
          </div>

          <div class="ss-pt-panel">
            <div class="ss-pt-panel-title">In-Game Uses &amp; My Storage</div>
            <div class="ss-pt-subhead">My Synced Knick-Knacks Storage</div>
            <div class="ss-pt-list">${ownedHtml}</div>
            <div class="ss-pt-subhead-row">
              <div class="ss-pt-subhead">Crafting Blueprints</div>
              ${el.crafting.blueprint_count > 0 ? `<button type="button" class="ss-pt-link-btn" data-pt-open-material="${esc(el.name)}" title="Open Blueprint Library filtered to ${esc(el.name)}">Open all ${el.crafting.blueprint_count.toLocaleString()} in Blueprints →</button>` : ''}
            </div>
            ${craftingHtml}
            <div class="ss-pt-subhead">Wikelo Emporium Rewards</div>
            ${wikeloHtml}
          </div>
        </div>
      </div>
    `;
  }
}
