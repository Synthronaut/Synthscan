import type { DesktopBridge, RouletteWorkspaceState } from './bridge';
import {
  ROULETTE_CATEGORIES,
  ROULETTE_PRESETS,
  STATIC_FATES,
  type RouletteEntry,
} from './roulette_catalog';

export interface RouletteViewCallbacks {
  onNotice?: (message: string) => void;
}

interface SpinHistoryRow {
  entry: RouletteEntry;
  timeStr: string;
}

const WHEEL_CAP = 44;

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function adjustHex(hex: string, delta: number): string {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return hex;
  const clamp = (n: number) => Math.max(0, Math.min(255, Math.round(n)));
  const r = clamp(Number.parseInt(clean.slice(0, 2), 16) + delta);
  const g = clamp(Number.parseInt(clean.slice(2, 4), 16) + delta);
  const b = clamp(Number.parseInt(clean.slice(4, 6), 16) + delta);
  return `rgb(${r}, ${g}, ${b})`;
}

function shuffleArr<T>(arr: T[]): T[] {
  const copy = [...arr];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function formatDiscordShare(entry: RouletteEntry): string {
  const descClean = entry.description.replace(/\s+/g, ' ').trim();
  const tag = entry.isBlueprint && entry.isWanted ? ' [★ WANTED]' : '';
  return `🎲 **FATE ROULETTE ROLL** — **[${entry.category}${tag}] ${entry.label}**\n> ${descClean}`;
}

export class RouletteViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: RouletteViewCallbacks;

  private state: RouletteWorkspaceState | null = null;
  private categoryPrefs: Record<string, boolean> = Object.fromEntries(
    ROULETTE_CATEGORIES.map((c) => [c.id, true]),
  );
  private hydratedPrefs = false;
  private lastBackendSig = '';

  private activeFates: RouletteEntry[] = [];
  private totalEnabledCount = 0;
  private history: SpinHistoryRow[] = [];
  private totalSpins = 0;
  private selectedIndex = -1;

  // Spin physics & audio state
  private soundEnabled = true;
  private audioCtx: AudioContext | null = null;
  private isSpinning = false;
  private currentAngle = 0;
  private spinStartAngle = 0;
  private targetAngle = 0;
  private spinStartMs = 0;
  private readonly spinDurationMs = 4900;
  private lastBoundaryTick = 0;
  private clackerKick = 0;
  private winGlowAlpha = 0;
  private winGlowStartMs = 0;
  private rafId: number | null = null;
  private keyListenerBound: ((ev: KeyboardEvent) => void) | null = null;
  private confettiBursts: { x: number; y: number; vx: number; vy: number; color: string; life: number }[] = [];

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: RouletteViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.rebuildPool(true);
    this.renderShell();
  }

  public update(ws?: RouletteWorkspaceState | null): void {
    this.state = ws ?? {};
    if (this.state.category_prefs && !this.hydratedPrefs) {
      this.categoryPrefs = { ...this.categoryPrefs, ...this.state.category_prefs };
      this.hydratedPrefs = true;
    } else if (this.state.category_prefs) {
      // Sync updated preferences cleanly while respecting local edits
      for (const k of Object.keys(this.state.category_prefs)) {
        this.categoryPrefs[k] = Boolean(this.state.category_prefs[k]);
      }
    }

    const sig = JSON.stringify({
      prefs: this.categoryPrefs,
      bps: this.state.dynamic_blueprints,
      cols: this.state.dynamic_collections,
      ships: this.state.dynamic_ships,
      ubp: this.state.unowned_bp_count,
      uship: this.state.unowned_ship_count,
    });
    if (sig !== this.lastBackendSig && !this.isSpinning) {
      this.lastBackendSig = sig;
      this.rebuildPool(false);
      this.renderCategories();
      this.renderHeaderStats();
      this.drawWheel();
    }
  }

  public destroy(): void {
    if (this.rafId !== null && typeof window !== 'undefined' && typeof window.cancelAnimationFrame === 'function') {
      window.cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    if (this.keyListenerBound && typeof window !== 'undefined' && typeof window.removeEventListener === 'function') {
      window.removeEventListener('keydown', this.keyListenerBound);
      this.keyListenerBound = null;
    }
    try {
      void this.audioCtx?.close();
    } catch {
      // ignore close errors
    }
    this.audioCtx = null;
  }

  private getDynamicFatesForCategory(catId: string): RouletteEntry[] {
    if (catId === 'blueprints') {
      return (this.state?.dynamic_blueprints ?? []).map((bp, i) => ({
        id: `dyn-bp-${bp.blueprint_index ?? i}`,
        label: bp.label,
        wheelLabel: bp.wheel_label,
        catId: 'blueprints',
        category: 'Blueprint Unlock',
        description: bp.description,
        color: ['#16627e', '#1c4c7a', '#147272', '#225686'][i % 4],
        vibe: bp.is_wanted ? 'Endgame' : 'Payday',
        isBlueprint: true,
        isWanted: Boolean(bp.is_wanted),
        blueprintIndex: bp.blueprint_index,
        navKind: 'blueprint',
        navLabel: 'Open Blueprint →',
      }));
    }
    if (catId === 'ships') {
      return (this.state?.dynamic_ships ?? []).map((sp, i) => ({
        id: `dyn-ship-${sp.ship_crc ?? i}`,
        label: sp.label,
        wheelLabel: sp.wheel_label,
        catId: 'ships',
        category: 'Earn Unowned Ship',
        description: sp.description,
        color: ['#885418', '#764816', '#92621c', '#6c421a'][i % 4],
        vibe: 'Endgame',
        isShip: true,
        shipCrc: sp.ship_crc,
        shipName: sp.ship_name,
        navKind: 'ship_finder',
        navLabel: 'Ship Finder →',
        navTarget: sp.ship_name,
      }));
    }
    if (catId === 'collection') {
      const statics = STATIC_FATES.filter((f) => f.catId === 'collection');
      const dynCols: RouletteEntry[] = (this.state?.dynamic_collections ?? []).map((c, i) => ({
        id: `dyn-col-${i}-${c.target_material ?? i}`,
        label: c.label,
        wheelLabel: c.wheel_label,
        catId: 'collection',
        category: 'Collection',
        description: c.description,
        color: ['#1c7860', '#226c66', '#268056', '#1a706e'][i % 4],
        vibe: 'Payday',
        targetMaterial: c.target_material,
        navKind: c.target_material === 'Yormandi Eye' ? 'item_finder' : 'planner_ore',
        navLabel: c.target_material === 'Yormandi Eye' ? 'Item Finder →' : 'Mining Tools →',
        navTarget: c.target_material === 'Yormandi Eye' ? 'Yormandi' : c.target_material,
      }));
      return [...statics, ...dynCols];
    }
    return STATIC_FATES.filter((f) => f.catId === catId);
  }

  private categoryCount(catId: string): number {
    if (catId === 'blueprints') return (this.state?.dynamic_blueprints ?? []).length;
    if (catId === 'ships') return (this.state?.dynamic_ships ?? []).length;
    if (catId === 'collection') {
      return STATIC_FATES.filter((f) => f.catId === 'collection').length + (this.state?.dynamic_collections ?? []).length;
    }
    return STATIC_FATES.filter((f) => f.catId === catId).length;
  }

  private rebuildPool(resetSelection: boolean): void {
    const buckets: RouletteEntry[][] = [];
    let rawCount = 0;

    for (const c of ROULETTE_CATEGORIES) {
      if (!this.categoryPrefs[c.id]) continue;
      const list = this.getDynamicFatesForCategory(c.id);
      rawCount += list.length;
      if (list.length > 0) buckets.push(list);
    }

    this.totalEnabledCount = rawCount;
    if (rawCount > WHEEL_CAP && buckets.length > 0) {
      const capPerBucket = Math.max(3, Math.floor(WHEEL_CAP / buckets.length));
      for (let i = 0; i < buckets.length; i++) {
        if (buckets[i].length > capPerBucket) {
          buckets[i] = shuffleArr(buckets[i]).slice(0, capPerBucket);
        }
      }
    }

    const interleaved: RouletteEntry[] = [];
    const maxLen = buckets.reduce((m, b) => Math.max(m, b.length), 0);
    for (let r = 0; r < maxLen; r++) {
      for (const b of buckets) {
        if (r < b.length) interleaved.push(b[r]);
      }
    }
    this.activeFates = interleaved;
    if (resetSelection || this.selectedIndex >= this.activeFates.length) {
      this.selectedIndex = -1;
    }
  }

  private sliceAtPointer(angle: number): number {
    const n = this.activeFates.length;
    if (n <= 0) return -1;
    const sweep = 360 / n;
    let rel = (-angle) % 360;
    if (rel < 0) rel += 360;
    return Math.max(0, Math.min(n - 1, Math.floor(rel / sweep)));
  }

  private ensureAudio(): AudioContext | null {
    if (!this.soundEnabled || typeof window === 'undefined') return null;
    const AC = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AC) return null;
    if (!this.audioCtx) {
      try {
        this.audioCtx = new AC();
      } catch {
        return null;
      }
    }
    if (this.audioCtx.state === 'suspended') {
      void this.audioCtx.resume();
    }
    return this.audioCtx;
  }

  private playPegTick(progress: number): void {
    const ctx = this.ensureAudio();
    if (!ctx) return;
    try {
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'triangle';
      const pitch = 780 - progress * 240;
      osc.frequency.setValueAtTime(pitch, now);
      osc.frequency.exponentialRampToValueAtTime(220, now + 0.03);
      gain.gain.setValueAtTime(0.08, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.032);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.035);
    } catch {
      // ignore audio failures
    }
  }

  private playWinChime(special: boolean): void {
    const ctx = this.ensureAudio();
    if (!ctx) return;
    try {
      const notes = special ? [523.25, 659.25, 783.99, 1046.5] : [440, 554.37, 659.25];
      notes.forEach((freq, idx) => {
        const start = ctx.currentTime + idx * 0.075;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, start);
        gain.gain.setValueAtTime(0.001, start);
        gain.gain.linearRampToValueAtTime(0.11, start + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.001, start + 0.42);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(start);
        osc.stop(start + 0.44);
      });
    } catch {
      // ignore audio failures
    }
  }

  public startSpin(): void {
    if (this.isSpinning || this.activeFates.length === 0) return;

    // Resample pools on new spin so unowned BPs / ships / materials stay fresh
    if (this.totalEnabledCount > this.activeFates.length) {
      this.rebuildPool(false);
    }
    const n = this.activeFates.length;
    if (n === 0) return;

    this.ensureAudio();
    this.isSpinning = true;
    this.winGlowAlpha = 0;
    this.confettiBursts = [];
    this.selectedIndex = Math.floor(Math.random() * n);

    const sweep = 360 / n;
    const dest = -(this.selectedIndex + 0.5) * sweep + (Math.random() * 0.72 - 0.36) * sweep;

    let startNorm = this.currentAngle % 360;
    if (startNorm < 0) startNorm += 360;
    this.spinStartAngle = startNorm;
    this.currentAngle = startNorm;

    let destNorm = dest % 360;
    if (destNorm < 0) destNorm += 360;
    let delta = (destNorm - startNorm) % 360;
    if (delta < 0) delta += 360;

    const extraTurns = (7 + Math.floor(Math.random() * 5)) * 360;
    this.targetAngle = startNorm + extraTurns + delta;
    this.lastBoundaryTick = Math.floor(this.currentAngle / sweep);
    this.clackerKick = 0;
    this.spinStartMs = typeof performance !== 'undefined' ? performance.now() : Date.now();

    this.renderResultCard();
    this.renderCategories();
    this.updateSpinControls();

    if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
      const step = () => this.tickAnimation();
      this.rafId = window.requestAnimationFrame(step);
    } else {
      // Headless fallback finishes immediately in tests
      this.finishSpin();
    }
  }

  private tickAnimation(): void {
    const now = typeof performance !== 'undefined' ? performance.now() : Date.now();

    if (this.isSpinning) {
      const elapsed = Math.max(0, now - this.spinStartMs);
      const t = Math.min(1, elapsed / this.spinDurationMs);

      if (t >= 1) {
        this.finishSpin();
        return;
      }

      if (t < 0.04) {
        this.currentAngle = this.spinStartAngle - 8.5 * Math.sin((t / 0.04) * Math.PI);
      } else {
        const u = (t - 0.04) / 0.96;
        const eased = 1 - Math.pow(1 - u, 4.7);
        this.currentAngle = this.spinStartAngle + (this.targetAngle - this.spinStartAngle) * eased;

        if (this.activeFates.length > 0) {
          const sweep = 360 / this.activeFates.length;
          const tick = Math.floor(this.currentAngle / sweep);
          if (tick !== this.lastBoundaryTick) {
            this.lastBoundaryTick = tick;
            this.clackerKick = 1;
            this.playPegTick(u);
          } else {
            this.clackerKick *= 0.78;
          }
        }
      }

      this.updateTicker(t);
      this.drawWheel();
      this.rafId = window.requestAnimationFrame(() => this.tickAnimation());
      return;
    }

    if (this.winGlowAlpha > 0) {
      const elapsed = Math.max(0, now - this.winGlowStartMs);
      if (elapsed >= 1600) {
        this.winGlowAlpha = 0;
        this.confettiBursts = [];
        this.drawWheel();
        this.rafId = null;
        return;
      }
      const p = elapsed / 1600;
      this.winGlowAlpha = (1 - p) * (0.65 + 0.35 * Math.sin(p * 4 * Math.PI));
      for (const b of this.confettiBursts) {
        b.x += b.vx;
        b.y += b.vy;
        b.vy += 0.14;
        b.vx *= 0.98;
        b.life = 1 - p;
      }
      this.drawWheel();
      this.rafId = window.requestAnimationFrame(() => this.tickAnimation());
    }
  }

  private finishSpin(): void {
    this.isSpinning = false;
    let endNorm = this.targetAngle % 360;
    if (endNorm < 0) endNorm += 360;
    this.currentAngle = endNorm;
    this.clackerKick = 0;

    this.totalSpins += 1;
    this.selectedIndex = this.sliceAtPointer(this.currentAngle);
    const chosen = this.selectedIndex >= 0 ? this.activeFates[this.selectedIndex] : undefined;

    if (chosen) {
      const nowStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      this.history.unshift({ entry: chosen, timeStr: nowStr });
      if (this.history.length > 30) this.history.pop();
      this.playWinChime(Boolean(chosen.isBlueprint || chosen.isShip));

      // Launch celebratory particle spark burst around top pointer
      const colors = ['#62ccff', '#fbbf24', '#76e3b7', '#f472b6', '#ffffff'];
      this.confettiBursts = Array.from({ length: 28 }, (_, i) => {
        const ang = (-Math.PI * 0.85) + (i / 27) * (Math.PI * 0.7) + (Math.random() - 0.5) * 0.35;
        const spd = 2.6 + Math.random() * 4.4;
        return {
          x: 0,
          y: 0,
          vx: Math.cos(ang) * spd,
          vy: Math.sin(ang) * spd - 1.5,
          color: colors[i % colors.length],
          life: 1,
        };
      });
    }

    this.winGlowAlpha = 1;
    this.winGlowStartMs = typeof performance !== 'undefined' ? performance.now() : Date.now();
    this.renderHeaderStats();
    this.updateSpinControls();
    this.updateTicker(1);
    this.renderResultCard();
    this.renderCategories();
    this.renderHistory();
    this.drawWheel();

    if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
      this.rafId = window.requestAnimationFrame(() => this.tickAnimation());
    }
  }

  private savePrefsCommand(): void {
    void this.bridge.sendCommand({
      action: 'roulette_save_prefs',
      category_prefs: { ...this.categoryPrefs },
    });
  }

  private renderShell(): void {
    this.root.innerHTML = `
      <div class="ss-rl-shell" id="ss-rl-shell">
        <div class="ss-card ss-rl-stage">
          <div class="ss-rl-stage-head">
            <div>
              <div class="ss-srv-eyebrow">DISCORD NIGHT · RANDOMIZED VERSE OPS</div>
              <h2 class="ss-rl-title">FATE ROULETTE</h2>
            </div>
            <div class="ss-rl-head-badges" id="ss-rl-head-badges"></div>
          </div>

          <div class="ss-rl-wheel-wrap">
            <canvas id="ss-rl-canvas" width="460" height="460" aria-label="Fate Roulette spin wheel"></canvas>
            <button type="button" class="ss-rl-hub-hit" id="ss-rl-hub-hit" title="Click hub to spin"></button>
          </div>

          <div class="ss-rl-ticker-bar" id="ss-rl-ticker">
            <span class="ss-rl-ticker-text" id="ss-rl-ticker-text"></span>
            <div class="ss-rl-tension-fill" id="ss-rl-tension-fill"></div>
          </div>

          <button type="button" class="ss-btn ss-rl-spin-btn" id="ss-rl-spin-btn">
            SPIN THE WHEEL
          </button>

          <div id="ss-rl-result" class="ss-rl-result-slot"></div>
        </div>

        <div class="ss-rl-side">
          <div class="ss-card ss-rl-cats-card" id="ss-rl-cats-card"></div>
          <div class="ss-card ss-rl-hist-card" id="ss-rl-hist-card"></div>
        </div>
      </div>
    `;

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      if (target.closest('#ss-rl-spin-btn') || target.closest('#ss-rl-hub-hit') || target.closest('[data-rl-action="spin_again"]')) {
        this.startSpin();
        return;
      }

      if (target.closest('[data-rl-action="toggle_sound"]')) {
        this.soundEnabled = !this.soundEnabled;
        this.renderHeaderStats();
        return;
      }

      if (target.closest('[data-rl-action="shuffle_pool"]')) {
        if (this.isSpinning) return;
        this.rebuildPool(true);
        void this.bridge.sendCommand({ action: 'roulette_shuffle' });
        this.renderCategories();
        this.renderHeaderStats();
        this.renderResultCard();
        this.drawWheel();
        return;
      }

      if (target.closest('[data-rl-action="clear_history"]')) {
        this.history = [];
        this.renderHistory();
        return;
      }

      const presetBtn = target.closest<HTMLButtonElement>('[data-rl-preset]');
      if (presetBtn && !this.isSpinning) {
        const pid = presetBtn.dataset.rlPreset ?? '';
        const preset = ROULETTE_PRESETS.find((p) => p.id === pid);
        if (preset) {
          for (const c of ROULETTE_CATEGORIES) {
            if (preset.cats === 'all') this.categoryPrefs[c.id] = true;
            else if (preset.cats === 'none') this.categoryPrefs[c.id] = false;
            else this.categoryPrefs[c.id] = preset.cats.includes(c.id);
          }
          this.savePrefsCommand();
          this.rebuildPool(true);
          this.renderCategories();
          this.renderHeaderStats();
          this.renderResultCard();
          this.updateSpinControls();
          this.updateTicker(0);
          this.drawWheel();
        }
        return;
      }

      const catBtn = target.closest<HTMLButtonElement>('[data-rl-cat]');
      if (catBtn && !this.isSpinning) {
        const cid = catBtn.dataset.rlCat ?? '';
        if (cid in this.categoryPrefs) {
          this.categoryPrefs[cid] = !this.categoryPrefs[cid];
          this.savePrefsCommand();
          this.rebuildPool(true);
          this.renderCategories();
          this.renderHeaderStats();
          this.renderResultCard();
          this.updateSpinControls();
          this.updateTicker(0);
          this.drawWheel();
        }
        return;
      }

      const copyBtn = target.closest<HTMLButtonElement>('[data-rl-copy]');
      if (copyBtn) {
        const rawText = copyBtn.dataset.rlCopy ?? '';
        if (rawText) {
          if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
            void navigator.clipboard.writeText(rawText);
          }
          copyBtn.textContent = '✓ Copied!';
          this.callbacks.onNotice?.('Copied roll to clipboard for Discord.');
          if (typeof window !== 'undefined' && typeof window.setTimeout === 'function') {
            window.setTimeout(() => {
              if (copyBtn.isConnected) copyBtn.textContent = 'Copy for Discord';
            }, 1400);
          }
        }
        return;
      }

      const jumpBtn = target.closest<HTMLButtonElement>('[data-rl-jump-kind]');
      if (jumpBtn) {
        const kind = jumpBtn.dataset.rlJumpKind ?? '';
        const bpIdx = jumpBtn.dataset.rlJumpBp !== undefined ? Number(jumpBtn.dataset.rlJumpBp) : -1;
        const navTarget = jumpBtn.dataset.rlJumpTarget ?? '';
        if (kind) {
          void this.bridge.sendCommand({
            action: 'roulette_jump',
            nav_kind: kind,
            blueprint_index: Number.isFinite(bpIdx) ? bpIdx : -1,
            target: navTarget,
          });
        }
      }
    });

    if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
      this.keyListenerBound = (ev: KeyboardEvent) => {
        if (this.root.hidden) return;
        const tag = (ev.target as HTMLElement | null)?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
        if (ev.code === 'Space' && !this.isSpinning && this.activeFates.length > 0) {
          ev.preventDefault();
          this.startSpin();
        }
      };
      window.addEventListener('keydown', this.keyListenerBound);
    }

    this.renderHeaderStats();
    this.renderCategories();
    this.renderResultCard();
    this.renderHistory();
    this.updateSpinControls();
    this.updateTicker(0);
    this.drawWheel();
  }

  private renderHeaderStats(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-rl-head-badges');
    if (!el) return;
    el.innerHTML = `
      <span class="ss-srv-pill is-amber">SPINS: ${this.totalSpins}</span>
      <span class="ss-srv-pill is-region">${this.activeFates.length} SLICES</span>
      <button type="button" class="ss-btn ss-btn-default ss-rl-audio-btn" data-rl-action="toggle_sound" title="Toggle wheel clacker sound">
        ${this.soundEnabled ? '🔊 SFX ON' : '🔇 Muted'}
      </button>
    `;
  }

  private updateSpinControls(): void {
    const btn = this.root.querySelector<HTMLButtonElement>('#ss-rl-spin-btn');
    const hub = this.root.querySelector<HTMLButtonElement>('#ss-rl-hub-hit');
    const disabled = this.isSpinning || this.activeFates.length === 0;
    if (btn) {
      btn.disabled = disabled;
      btn.classList.toggle('is-spinning', this.isSpinning);
      btn.textContent = this.isSpinning
        ? 'SPINNING THE WHEEL…'
        : this.activeFates.length === 0
          ? 'ENABLE A CATEGORY TO SPIN'
          : 'SPIN THE WHEEL';
    }
    if (hub) {
      hub.disabled = disabled;
    }
  }

  private updateTicker(progress = 0): void {
    const txtEl = this.root.querySelector<HTMLElement>('#ss-rl-ticker-text');
    const fillEl = this.root.querySelector<HTMLElement>('#ss-rl-tension-fill');
    const barEl = this.root.querySelector<HTMLElement>('#ss-rl-ticker');
    if (!txtEl) return;

    const ptrIdx = this.sliceAtPointer(this.currentAngle);
    if (this.activeFates.length === 0) {
      txtEl.textContent = 'NO CATEGORIES SELECTED';
      txtEl.className = 'ss-rl-ticker-text is-muted';
    } else if (this.isSpinning && ptrIdx >= 0) {
      const cur = this.activeFates[ptrIdx];
      txtEl.textContent = `► [${cur.category}] ${cur.label}`;
      txtEl.className = `ss-rl-ticker-text ${cur.isBlueprint ? 'is-cyan' : 'is-amber'}`;
    } else if (!this.isSpinning && this.selectedIndex >= 0 && this.selectedIndex < this.activeFates.length) {
      const sel = this.activeFates[this.selectedIndex];
      txtEl.textContent = `★ LOCKED: [${sel.category}] ${sel.label}`;
      txtEl.className = `ss-rl-ticker-text ${sel.isBlueprint ? 'is-cyan' : 'is-bright'}`;
    } else {
      txtEl.textContent = `READY · ${this.totalEnabledCount} CHALLENGES LOADED (PRESS SPACE OR SPIN)`;
      txtEl.className = 'ss-rl-ticker-text';
    }

    if (barEl) barEl.classList.toggle('is-spinning', this.isSpinning);
    if (fillEl) {
      fillEl.style.width = this.isSpinning ? `${Math.round(progress * 100)}%` : '0%';
    }
  }

  private renderResultCard(): void {
    const slot = this.root.querySelector<HTMLElement>('#ss-rl-result');
    if (!slot) return;

    if (this.isSpinning) {
      slot.innerHTML = `
        <div class="ss-rl-result-card is-waiting">
          <div class="ss-muted-text">Wheel is rolling… watch the clacker slow down!</div>
        </div>
      `;
      return;
    }

    const fate = this.selectedIndex >= 0 && this.selectedIndex < this.activeFates.length ? this.activeFates[this.selectedIndex] : null;
    if (!fate) {
      slot.innerHTML = `
        <div class="ss-rl-result-card is-waiting">
          <strong>Ready for Discord Spin Night</strong>
          <span class="ss-muted-text">Pick a party preset or toggle categories on the right, then spin the wheel.</span>
        </div>
      `;
      return;
    }

    const discordText = formatDiscordShare(fate);
    const vibeClass =
      fate.vibe === 'Brutal'
        ? 'is-warn'
        : fate.vibe === 'Payday' || fate.vibe === 'Endgame'
          ? 'is-ok'
          : fate.vibe === 'Squad'
            ? 'is-region'
            : 'is-amber';

    slot.innerHTML = `
      <div class="ss-rl-result-card is-locked" style="--ss-rl-accent:${esc(fate.color)}">
        <div class="ss-rl-res-bar"></div>
        <div class="ss-rl-res-body">
          <div class="ss-rl-res-top">
            <div class="ss-rl-res-pills">
              <span class="ss-srv-pill is-amber">${esc(fate.category)}</span>
              <span class="ss-srv-pill ${vibeClass}">${esc(fate.vibe)}</span>
              ${fate.isBlueprint && fate.isWanted ? '<span class="ss-srv-pill is-region">★ WANTED</span>' : ''}
            </div>
            <div class="ss-rl-res-actions">
              <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-rl-copy="${esc(discordText)}">Copy for Discord</button>
              ${fate.navKind
                ? `<button type="button" class="ss-btn ss-btn-accent ss-srv-mini-btn" data-rl-jump-kind="${esc(fate.navKind)}" ${fate.blueprintIndex !== undefined ? `data-rl-jump-bp="${fate.blueprintIndex}"` : ''} ${fate.navTarget ? `data-rl-jump-target="${esc(fate.navTarget)}"` : ''}>${esc(fate.navLabel || 'Open →')}</button>`
                : ''}
              <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-rl-action="spin_again">Spin Again</button>
            </div>
          </div>
          <h3 class="ss-rl-res-title">${esc(fate.label)}</h3>
          <p class="ss-rl-res-desc">${esc(fate.description).replace(/\n/g, '<br/>')}</p>
        </div>
      </div>
    `;
  }

  private renderCategories(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-rl-cats-card');
    if (!el) return;

    const metaParts: string[] = [
      this.totalEnabledCount > this.activeFates.length
        ? `${this.activeFates.length} on wheel (${this.totalEnabledCount} in enabled pools)`
        : `${this.activeFates.length} active slices`,
    ];
    if (this.categoryPrefs.blueprints && this.state?.unowned_bp_count !== undefined) {
      metaParts.push(`${this.state.unowned_bp_count} unowned BPs`);
    }
    if (this.categoryPrefs.ships && this.state?.unowned_ship_count !== undefined) {
      metaParts.push(`${this.state.unowned_ship_count} unowned ships`);
    }

    el.innerHTML = `
      <div class="ss-rl-sec-head">
        <div>
          <h2 class="ss-section-heading">CATEGORY POOL &amp; PARTY MODES</h2>
          <div class="ss-muted-text">${esc(metaParts.join(' · '))}</div>
        </div>
        <button type="button" class="ss-btn ss-btn-accent ss-srv-mini-btn" data-rl-action="shuffle_pool" ${this.isSpinning ? 'disabled' : ''}>Shuffle Pool</button>
      </div>

      <div class="ss-rl-presets">
        ${ROULETTE_PRESETS.map(
          (p) => `<button type="button" class="ss-btn ss-btn-default ss-rl-preset-btn" data-rl-preset="${esc(p.id)}" title="${esc(p.hint)}" ${this.isSpinning ? 'disabled' : ''}>${esc(p.label)}</button>`,
        ).join('')}
      </div>

      <div class="ss-rl-cat-grid">
        ${ROULETTE_CATEGORIES.map((c) => {
          const on = Boolean(this.categoryPrefs[c.id]);
          const cnt = this.categoryCount(c.id);
          return `
            <button type="button" class="ss-rl-cat-btn ${on ? 'is-on' : ''}" data-rl-cat="${esc(c.id)}" ${this.isSpinning ? 'disabled' : ''} style="--ss-cat-dot:${esc(c.accent)};--ss-cat-bg:${esc(c.color)}">
              <span class="ss-rl-cat-dot"></span>
              <span class="ss-rl-cat-copy">
                <strong>${esc(c.label)}</strong>
                <span>${esc(c.tagline)}</span>
              </span>
              <span class="ss-rl-cat-cnt">${cnt}</span>
            </button>
          `;
        }).join('')}
      </div>
    `;
  }

  private renderHistory(): void {
    const el = this.root.querySelector<HTMLElement>('#ss-rl-hist-card');
    if (!el) return;

    el.innerHTML = `
      <div class="ss-rl-sec-head">
        <h2 class="ss-section-heading">SESSION ROLL HISTORY (${this.history.length})</h2>
        ${this.history.length > 0 ? '<button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-rl-action="clear_history">Clear</button>' : ''}
      </div>
      <div class="ss-rl-hist-scroll">
        ${this.history.length === 0
          ? '<div class="ss-srv-empty">No rolls recorded yet. Hit Spin to kick off the night!</div>'
          : this.history
              .map((row) => {
                const copyTxt = formatDiscordShare(row.entry);
                return `
                  <div class="ss-rl-hist-row">
                    <div class="ss-rl-hist-accent" style="background:${esc(row.entry.color)}"></div>
                    <div class="ss-rl-hist-main">
                      <div class="ss-rl-hist-top">
                        <strong>${esc(row.entry.label)}</strong>
                        <span class="ss-muted-text">${esc(row.timeStr)}</span>
                      </div>
                      <div class="ss-muted-text">[${esc(row.entry.category)}] ${esc(row.entry.description.replace(/\n/g, ' · '))}</div>
                    </div>
                    <div class="ss-rl-hist-btns">
                      <button type="button" class="ss-btn ss-btn-default ss-srv-mini-btn" data-rl-copy="${esc(copyTxt)}" title="Copy roll for Discord">Copy</button>
                      ${row.entry.navKind
                        ? `<button type="button" class="ss-btn ss-btn-accent ss-srv-mini-btn" data-rl-jump-kind="${esc(row.entry.navKind)}" ${row.entry.blueprintIndex !== undefined ? `data-rl-jump-bp="${row.entry.blueprintIndex}"` : ''} ${row.entry.navTarget ? `data-rl-jump-target="${esc(row.entry.navTarget)}"` : ''}>${esc(row.entry.navLabel || 'Open →')}</button>`
                        : ''}
                    </div>
                  </div>
                `;
              })
              .join('')}
      </div>
    `;
  }

  private drawWheel(): void {
    const canvas = this.root.querySelector<HTMLCanvasElement>('#ss-rl-canvas');
    if (!canvas || typeof canvas.getContext !== 'function') return;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext('2d');
    } catch {
      return;
    }
    if (!ctx) return;

    const size = 460;
    const dpr = typeof window !== 'undefined' ? Math.min(2, window.devicePixelRatio || 1) : 1;
    if (canvas.width !== size * dpr || canvas.height !== size * dpr) {
      canvas.width = size * dpr;
      canvas.height = size * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size, size);

    const cx = size / 2;
    const cy = size / 2 + 8;
    const r = 186;
    const bezelR = r + 15;
    const nowMs = Date.now();

    // Ambient halo
    const grad = ctx.createRadialGradient(cx, cy, r * 0.4, cx, cy, r + 34);
    grad.addColorStop(
      0,
      this.winGlowAlpha > 0
        ? `rgba(98, 204, 255, ${0.28 + 0.3 * this.winGlowAlpha})`
        : this.isSpinning
          ? 'rgba(98, 204, 255, 0.24)'
          : 'rgba(70, 125, 175, 0.14)',
    );
    grad.addColorStop(1, 'rgba(14, 18, 25, 0)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(cx, cy, r + 34, 0, Math.PI * 2);
    ctx.fill();

    // Metallic outer bezel
    const bezelGrad = ctx.createLinearGradient(cx, cy - bezelR, cx, cy + bezelR);
    bezelGrad.addColorStop(0, '#253143');
    bezelGrad.addColorStop(1, '#0e131c');
    ctx.fillStyle = bezelGrad;
    ctx.beginPath();
    ctx.arc(cx, cy, bezelR, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = 'rgba(116, 152, 188, 0.45)';
    ctx.lineWidth = 2;
    ctx.stroke();

    // 24 animated marquee bulbs
    const bulbs = 24;
    const chasePhase = Math.floor(nowMs / 65) % bulbs;
    for (let i = 0; i < bulbs; i++) {
      const ang = ((i * (360 / bulbs) - 90) * Math.PI) / 180;
      const bx = cx + (r + 7.5) * Math.cos(ang);
      const by = cy + (r + 7.5) * Math.sin(ang);
      let lit = i % 4 === 0;
      let amber = false;
      if (this.winGlowAlpha > 0) {
        lit = (i + Math.floor(nowMs / 100)) % 2 === 0;
        amber = i % 3 === 0;
      } else if (this.isSpinning) {
        const d = (i - chasePhase + bulbs) % bulbs;
        lit = d % 4 === 0 || d % 4 === 1;
        amber = i <= 1 || i === bulbs - 1;
      }
      ctx.fillStyle = '#090d14';
      ctx.beginPath();
      ctx.arc(bx, by, 3.6, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = lit ? (amber ? '#fbbf24' : '#62ccff') : 'rgba(64, 80, 102, 0.55)';
      ctx.beginPath();
      ctx.arc(bx, by, 2.5, 0, Math.PI * 2);
      ctx.fill();
    }

    const n = this.activeFates.length;
    if (n === 0) {
      ctx.fillStyle = '#141923';
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#8b99ab';
      ctx.font = '600 13px "Segoe UI", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Toggle at least one category on the right', cx, cy);
      return;
    }

    const sweepDeg = 360 / n;
    const sweepRad = (sweepDeg * Math.PI) / 180;
    const activeIdx = this.isSpinning || this.selectedIndex >= 0 ? this.sliceAtPointer(this.currentAngle) : -1;
    const hub = 34;

    for (let i = 0; i < n; i++) {
      const entry = this.activeFates[i];
      const startDeg = this.currentAngle + i * sweepDeg - 90;
      const startRad = (startDeg * Math.PI) / 180;
      const endRad = startRad + sweepRad;
      const isHot = i === activeIdx;
      const boost = isHot && (this.isSpinning || this.winGlowAlpha > 0 || this.selectedIndex === i) ? 24 : i % 2 === 1 ? -10 : 0;

      // Outer rim band
      ctx.fillStyle = adjustHex(entry.color, boost + 18);
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, r, startRad, endRad);
      ctx.closePath();
      ctx.fill();

      // Inner slice body
      ctx.fillStyle = adjustHex(entry.color, boost);
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, r * 0.85, startRad, endRad);
      ctx.closePath();
      ctx.fill();

      if (isHot && (this.isSpinning || this.selectedIndex === i)) {
        ctx.strokeStyle = entry.isBlueprint ? '#62ccff' : '#fbbf24';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(cx, cy, r - 2, startRad, endRad);
        ctx.stroke();
      }

      // Slice divider
      ctx.strokeStyle = 'rgba(10, 14, 21, 0.85)';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + r * Math.cos(startRad), cy + r * Math.sin(startRad));
      ctx.stroke();
    }

    // Radial labels
    const fontPx = n <= 12 ? 12 : n <= 20 ? 10.5 : n <= 32 ? 9 : 7.8;
    ctx.font = `700 ${fontPx}px "Segoe UI", sans-serif`;
    ctx.textBaseline = 'middle';
    const textEnd = r - 14;
    const textStart = hub + 16;

    for (let i = 0; i < n; i++) {
      const entry = this.activeFates[i];
      const midDeg = this.currentAngle + (i + 0.5) * sweepDeg - 90;
      const midRad = (midDeg * Math.PI) / 180;
      const leftHalf = Math.cos(midRad) < 0;
      const isHot = i === activeIdx;

      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(leftHalf ? midRad + Math.PI : midRad);
      ctx.textAlign = leftHalf ? 'left' : 'right';
      const xPos = leftHalf ? -textEnd : textEnd;
      ctx.fillStyle = 'rgba(5, 8, 12, 0.72)';
      ctx.fillText(entry.wheelLabel, xPos + 1, 1, textEnd - textStart);
      ctx.fillStyle = isHot ? '#ffffff' : entry.isBlueprint ? '#c4f0ff' : entry.isShip ? '#fce29c' : '#eef3f7';
      ctx.fillText(entry.wheelLabel, xPos, 0, textEnd - textStart);
      ctx.restore();
    }

    // Rim pegs
    for (let i = 0; i < n; i++) {
      const rad = ((this.currentAngle + i * sweepDeg - 90) * Math.PI) / 180;
      const px = cx + (r - 2) * Math.cos(rad);
      const py = cy + (r - 2) * Math.sin(rad);
      ctx.fillStyle = '#0c1016';
      ctx.beginPath();
      ctx.arc(px, py, 3.4, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#dbe7f3';
      ctx.beginPath();
      ctx.arc(px, py, 2.3, 0, Math.PI * 2);
      ctx.fill();
    }

    // Center hub
    const hubGrad = ctx.createLinearGradient(cx, cy - hub, cx, cy + hub);
    hubGrad.addColorStop(0, '#1e2838');
    hubGrad.addColorStop(1, '#0b0e14');
    ctx.fillStyle = hubGrad;
    ctx.beginPath();
    ctx.arc(cx, cy, hub, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = this.isSpinning ? '#fbbf24' : '#62ccff';
    ctx.lineWidth = 2.5;
    ctx.stroke();

    ctx.fillStyle = this.isSpinning ? '#fbbf24' : '#62ccff';
    ctx.font = '700 12px "Bahnschrift", "Segoe UI", sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText(this.isSpinning ? 'SPIN' : this.winGlowAlpha > 0.15 ? 'LOCK' : 'FATE', cx, cy + 1);

    // Top mechanical clacker pointer
    const ptrY = cy - r - 16;
    ctx.save();
    ctx.translate(cx, ptrY);
    ctx.rotate(((this.isSpinning ? this.clackerKick * 24 : 0) * Math.PI) / 180);
    ctx.beginPath();
    ctx.moveTo(-9, -4);
    ctx.lineTo(9, -4);
    ctx.lineTo(5, 11);
    ctx.lineTo(0, 23);
    ctx.lineTo(-5, 11);
    ctx.closePath();
    const ptrGrad = ctx.createLinearGradient(0, -4, 0, 23);
    ptrGrad.addColorStop(0, '#fde047');
    ptrGrad.addColorStop(1, '#d97706');
    ctx.fillStyle = ptrGrad;
    ctx.fill();
    ctx.strokeStyle = '#fef3c7';
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.restore();

    // Confetti particles
    for (const b of this.confettiBursts) {
      if (b.life <= 0) continue;
      ctx.globalAlpha = Math.max(0, b.life);
      ctx.fillStyle = b.color;
      ctx.fillRect(cx + b.x - 2.5, cy - r + b.y - 2.5, 5, 5);
    }
    ctx.globalAlpha = 1;
  }
}
