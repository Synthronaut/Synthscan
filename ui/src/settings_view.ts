import type {
  DesktopBridge,
  HotkeyBinding,
  SettingsWorkspaceState,
} from './bridge';

export interface SettingsViewCallbacks {
  onNotice?: (message: string) => void;
}

type SettingsTab = 'general' | 'hotkeys' | 'privacy' | 'connections' | 'strings';

function esc(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function isValidHotkey(b: HotkeyBinding): boolean {
  if ((b.modifiers & ~7) !== 0) return false;
  if (!b.key) return b.modifiers === 0;
  if (b.key === 123 /* VK_F12 */ || b.key > 254 || b.key === 91 || b.key === 92) return false;
  if ([16, 17, 18, 160, 161, 162, 163, 164, 165].includes(b.key)) return false;
  return (b.key >= 112 && b.key <= 135) || (b.modifiers & (1 | 2)) !== 0;
}

function formatHotkeyLabel(b: HotkeyBinding): string {
  if (!b.key) return 'Unassigned';
  const parts: string[] = [];
  if (b.modifiers & 2) parts.push('Ctrl');
  if (b.modifiers & 1) parts.push('Alt');
  if (b.modifiers & 4) parts.push('Shift');
  if (b.key >= 112 && b.key <= 135) {
    parts.push(`F${b.key - 111}`);
  } else if (b.key >= 65 && b.key <= 90) {
    parts.push(String.fromCharCode(b.key));
  } else if (b.key >= 48 && b.key <= 57) {
    parts.push(String.fromCharCode(b.key));
  } else {
    parts.push(`Key ${b.key}`);
  }
  return parts.join(' + ');
}

export class SettingsViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: SettingsViewCallbacks;

  private state: SettingsWorkspaceState | null = null;
  private synthstrings: SettingsWorkspaceState['synthstrings'] = undefined;
  private activeTab: SettingsTab = 'general';

  // Local drafts so interactive controls stay smooth
  private draftGeneral = {
    scan_on_launch: true,
    show_hud: true,
    session_strip: true,
    snare_alerts: true,
  };
  private generalDirty = false;

  private draftHotkeys = {
    enabled: false,
    game_only: true,
    toggle: { key: 134, modifiers: 0 } as HotkeyBinding,
    cycle: { key: 135, modifiers: 0 } as HotkeyBinding,
  };
  private hotkeysDirty = false;
  private capturingSlot: 'toggle' | 'cycle' | null = null;
  private hotkeyCaptureHint = '';

  private uexKeyDraft = '';
  private lastSignature = '';

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: SettingsViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderShell();
  }

  public update(ws?: SettingsWorkspaceState | null, synthstrings?: SettingsWorkspaceState['synthstrings']): void {
    this.state = ws ?? {};
    this.synthstrings = synthstrings;
    const g = this.state.general;
    if (g && !this.generalDirty) {
      this.draftGeneral = {
        scan_on_launch: Boolean(g.scan_on_launch),
        show_hud: Boolean(g.show_hud),
        session_strip: Boolean(g.session_strip),
        snare_alerts: Boolean(g.snare_alerts),
      };
    }

    const hk = this.state.hotkeys;
    if (hk && !this.hotkeysDirty && !this.capturingSlot) {
      this.draftHotkeys = {
        enabled: Boolean(hk.enabled),
        game_only: Boolean(hk.game_only),
        toggle: { ...(hk.toggle ?? { key: 134, modifiers: 0 }) },
        cycle: { ...(hk.cycle ?? { key: 135, modifiers: 0 }) },
      };
    }

    const sig = JSON.stringify({
      general: this.state.general,
      hotkeys: this.state.hotkeys,
      privacy: this.state.privacy,
      uex: this.state.uex,
      status: this.state.status_message,
      synthstrings,
    });
    if (sig !== this.lastSignature) {
      this.lastSignature = sig;
      this.renderBody();
    }
  }

  public showSynthStrings(): void {
    this.activeTab = 'strings';
    this.capturingSlot = null;
    this.renderBody();
  }

  private renderShell(): void {
    this.root.innerHTML = `
      <div class="ss-set-shell">
        <div class="ss-set-tabs" id="ss-set-tabs"></div>
        <div class="ss-set-body" id="ss-set-body"></div>
      </div>
    `;

    this.root.addEventListener('click', (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;

      const tabBtn = target.closest<HTMLButtonElement>('[data-set-tab]');
      if (tabBtn) {
        const next = tabBtn.dataset.setTab as SettingsTab;
        if (next && next !== this.activeTab) {
          this.activeTab = next;
          this.capturingSlot = null;
          this.hotkeyCaptureHint = '';
          this.renderBody();
        }
        return;
      }

      const captureBtn = target.closest<HTMLButtonElement>('[data-hotkey-capture]');
      if (captureBtn) {
        const slot = captureBtn.dataset.hotkeyCapture as 'toggle' | 'cycle';
        this.capturingSlot = this.capturingSlot === slot ? null : slot;
        this.hotkeyCaptureHint = this.capturingSlot
          ? 'Press a function key (except F12) or Ctrl/Alt combination. Esc cancels, Backspace clears.'
          : '';
        this.renderBody();
        if (this.capturingSlot) {
          this.root.querySelector<HTMLButtonElement>(`[data-hotkey-capture="${this.capturingSlot}"]`)?.focus();
        }
        return;
      }

      const btn = target.closest<HTMLButtonElement>('[data-set-action]');
      if (!btn || btn.disabled) return;
      const act = btn.dataset.setAction ?? '';

      if (act === 'save_general') {
        this.generalDirty = false;
        void this.bridge.sendCommand({
          action: 'settings_save_general',
          scan_on_launch: this.draftGeneral.scan_on_launch,
          show_hud: this.draftGeneral.show_hud,
          session_strip: this.draftGeneral.session_strip,
          snare_alerts: this.draftGeneral.snare_alerts,
        });
        this.callbacks.onNotice?.('Saving startup & HUD settings…');
      } else if (act === 'preset_f23_f24') {
        this.draftHotkeys.game_only = true;
        this.draftHotkeys.toggle = { key: 134, modifiers: 0, label: 'F23' };
        this.draftHotkeys.cycle = { key: 135, modifiers: 0, label: 'F24' };
        this.hotkeysDirty = true;
        this.capturingSlot = null;
        this.hotkeyCaptureHint = 'Loaded F23 / F24 defaults. Click Save shortcuts to apply.';
        this.renderBody();
      } else if (act === 'save_hotkeys') {
        this.hotkeysDirty = false;
        this.capturingSlot = null;
        void this.bridge.sendCommand({
          action: 'settings_save_hotkeys',
          enabled: this.draftHotkeys.enabled,
          game_only: this.draftHotkeys.game_only,
          toggle_key: this.draftHotkeys.toggle.key,
          toggle_modifiers: this.draftHotkeys.toggle.modifiers,
          cycle_key: this.draftHotkeys.cycle.key,
          cycle_modifiers: this.draftHotkeys.cycle.modifiers,
        });
        this.callbacks.onNotice?.('Saving HUD keyboard shortcuts…');
      } else if (act === 'telemetry_setup_auto' || act === 'telemetry_start_session') {
        void this.bridge.sendCommand({ action: act });
      } else if (act === 'telemetry_save_passphrase') {
        const field = this.root.querySelector<HTMLInputElement>('[data-telemetry-passphrase]');
        const phrase = field?.value.trim() ?? '';
        if (!phrase) {
          this.callbacks.onNotice?.('Paste the Game Telemetry passphrase from Star Citizen settings first.');
          field?.focus();
          return;
        }
        void this.bridge.sendCommand({ action: act, passphrase: phrase });
        if (field) field.value = '';
        this.callbacks.onNotice?.('Saving the passphrase securely on this PC…');
      } else if (act === 'open_privacy_preview') {
        void this.bridge.sendCommand({ action: 'settings_open_privacy_preview' });
      } else if (act === 'open_modules') {
        void this.bridge.sendCommand({ action: 'settings_open_modules' });
      } else if (act === 'open_strings') {
        this.showSynthStrings();
      } else if (act === 'strings_check') {
        void this.bridge.sendCommand({ action: 'strings_check' });
        this.callbacks.onNotice?.('SynthStrings will check and refresh after Star Citizen closes.');
      } else if (act === 'open_acceptance') {
        void this.bridge.sendCommand({ action: 'navigate', page: 'acceptance' });
      } else if (act === 'uex_connect') {
        const cleaned = this.uexKeyDraft.replace(/\s+/g, '');
        if (cleaned.length < 32) {
          this.callbacks.onNotice?.('Paste your valid 40-character UEX Secret Key first.');
          return;
        }
        void this.bridge.sendCommand({ action: 'settings_save_uex', operation: 'connect', text: cleaned });
        this.uexKeyDraft = '';
        this.renderBody();
      } else if (act === 'uex_disconnect') {
        void this.bridge.sendCommand({ action: 'settings_save_uex', operation: 'disconnect', text: '' });
        this.uexKeyDraft = '';
      }
    });

    this.root.addEventListener('change', (ev) => {
      const el = ev.target as HTMLInputElement | null;
      if (!el) return;
      if (el.dataset.setGeneralKey) {
        const k = el.dataset.setGeneralKey as keyof typeof this.draftGeneral;
        this.draftGeneral[k] = el.checked;
        this.generalDirty = true;
        this.renderBody();
      } else if (el.dataset.setHotkeyOpt) {
        if (el.dataset.setHotkeyOpt === 'enabled') this.draftHotkeys.enabled = el.checked;
        if (el.dataset.setHotkeyOpt === 'game_only') this.draftHotkeys.game_only = el.checked;
        this.hotkeysDirty = true;
        this.renderBody();
      } else if (el.dataset.setPrivacyOpt) {
        const p = this.state?.privacy ?? {};
        const key = el.dataset.setPrivacyOpt;
        const nextPaused = key === 'paused' ? el.checked : Boolean(p.paused);
        const nextUnfocused = key === 'pause_unfocused' ? el.checked : Boolean(p.pause_unfocused);
        const nextAccount = key === 'account_access' ? el.checked : Boolean(p.account_access);
        void this.bridge.sendCommand({
          action: 'settings_save_privacy',
          paused: nextPaused,
          pause_unfocused: nextUnfocused,
          account_access: nextAccount,
        });
      }
    });

    this.root.addEventListener('input', (ev) => {
      const el = ev.target as HTMLInputElement | null;
      if (el?.id === 'ss-set-uex-key') {
        this.uexKeyDraft = el.value;
      }
    });

    this.root.addEventListener('keydown', (ev) => {
      if (!this.capturingSlot) return;
      ev.preventDefault();
      ev.stopPropagation();

      if (ev.key === 'Escape') {
        this.capturingSlot = null;
        this.hotkeyCaptureHint = '';
        this.renderBody();
        return;
      }

      if (['Control', 'Shift', 'Alt', 'Meta'].includes(ev.key) || ev.metaKey) {
        return;
      }

      const vk = ev.keyCode || ev.which;
      if (vk === 8 || vk === 46) {
        this.draftHotkeys[this.capturingSlot] = { key: 0, modifiers: 0, label: 'Unassigned' };
        this.hotkeysDirty = true;
        this.capturingSlot = null;
        this.hotkeyCaptureHint = 'Shortcut cleared.';
        this.renderBody();
        return;
      }

      const mods = (ev.ctrlKey ? 2 : 0) | (ev.altKey ? 1 : 0) | (ev.shiftKey ? 4 : 0);
      const binding: HotkeyBinding = { key: vk, modifiers: mods };
      if (!isValidHotkey(binding)) {
        this.hotkeyCaptureHint = 'Use F1–F24 (except reserved F12), or add Ctrl/Alt.';
        this.renderBody();
        return;
      }

      binding.label = formatHotkeyLabel(binding);
      this.draftHotkeys[this.capturingSlot] = binding;
      this.hotkeysDirty = true;
      this.capturingSlot = null;
      this.hotkeyCaptureHint = `Assigned ${binding.label}. Click Save shortcuts to apply.`;
      this.renderBody();
    });

    this.renderBody();
  }

  private renderBody(): void {
    const tabsEl = this.root.querySelector<HTMLElement>('#ss-set-tabs');
    const bodyEl = this.root.querySelector<HTMLElement>('#ss-set-body');
    if (!tabsEl || !bodyEl) return;

    const s = this.state ?? {};
    const tabs: [SettingsTab, string][] = [
      ['general', 'Startup & HUD'],
      ['hotkeys', 'HUD Shortcuts'],
      ['privacy', 'Privacy & Capture'],
      ['connections', 'UEX & Packages'],
    ];
    if (s.general?.strings_available !== false) tabs.push(['strings', 'SynthStrings']);
    tabsEl.innerHTML = tabs
      .map(([id, label]) => `
        <button type="button" class="ss-tab-btn ${this.activeTab === id ? 'is-active' : ''}" data-set-tab="${id}">
          ${esc(label)}
        </button>
      `)
      .join('');

    const statusBar = s.status_message
      ? `<div class="ss-set-status-banner">${esc(s.status_message)}</div>`
      : '';

    if (this.activeTab === 'general') {
      const g = s.general ?? {};
      const actAvail = g.activity_available !== false;
      const srvAvail = g.server_hud_available !== false;
      const piracyAvail = g.piracy_available !== false;
      const watcherErr = g.watcher_error || '';

      bodyEl.innerHTML = `
        ${statusBar}
        <div class="ss-set-grid">
          <div class="ss-card ss-set-card">
            <div class="ss-section-heading">LAUNCH &amp; OVERLAY BEHAVIOR</div>
            <div class="ss-set-footnote ss-muted-text">Choose when SynthScan starts in <strong>Automations</strong>. Its Windows trigger runs only after RSI Launcher or Star Citizen starts.</div>
            <div class="ss-set-actions">
              <button type="button" class="ss-btn ss-btn-default" data-set-action="open_acceptance">Choose automatic launch in Automations</button>
            </div>
            <div class="ss-set-toggle-list">
              ${g.screen_reading !== false ? `
                <label class="ss-set-toggle-card ${this.draftGeneral.scan_on_launch ? 'is-on' : ''}">
                  <input type="checkbox" data-set-general-key="scan_on_launch" ${this.draftGeneral.scan_on_launch ? 'checked' : ''} />
                  <div>
                    <strong>Start mining scans automatically</strong>
                    <span>Begins reading rock compositions as soon as Star Citizen enters the mining laser HUD.</span>
                  </div>
                </label>
              ` : ''}

              ${actAvail ? `
                <label class="ss-set-toggle-card ${this.draftGeneral.show_hud ? 'is-on' : ''}">
                  <input type="checkbox" data-set-general-key="show_hud" ${this.draftGeneral.show_hud ? 'checked' : ''} />
                  <div>
                    <strong>Show in-game activity HUD</strong>
                    <span>Displays the compact transparent HUD overlay (Mining, Piracy, Missions, Hangars, Finder).</span>
                  </div>
                </label>
              ` : ''}

              ${srvAvail ? `
                <label class="ss-set-toggle-card ${this.draftGeneral.session_strip ? 'is-on' : ''}">
                  <input type="checkbox" data-set-general-key="session_strip" ${this.draftGeneral.session_strip ? 'checked' : ''} />
                  <div>
                    <strong>Show in-game session rail</strong>
                    <span>Shows hardware, player and server telemetry, shard identity and recent alerts while Star Citizen is foreground.</span>
                  </div>
                </label>
              ` : ''}

              ${piracyAvail ? `
                <label class="ss-set-toggle-card ${this.draftGeneral.snare_alerts ? 'is-on' : ''}">
                  <input type="checkbox" data-set-general-key="snare_alerts" ${this.draftGeneral.snare_alerts ? 'checked' : ''} />
                  <div>
                    <strong>Snare Watch alerts (sound + banner)</strong>
                    <span>Triggers audible and overlay notifications on logged interdiction reports.</span>
                  </div>
                </label>
              ` : ''}
            </div>

            ${watcherErr ? `<div class="ss-set-warn">${esc(watcherErr)}</div>` : ''}

            <div class="ss-set-actions">
              <button type="button" class="ss-btn ss-btn-accent" data-set-action="save_general">
                Save startup &amp; HUD settings${this.generalDirty ? ' *' : ''}
              </button>
            </div>
          </div>

          ${srvAvail ? `
            <div class="ss-card ss-set-card">
              <div class="ss-section-heading">PLAYER FPS &amp; NETWORK TIMING</div>
              <p class="ss-muted-text">Windows requires permission once to read Star Citizen's frame timing and network RTT for Telemetry and the Server Ribbon.</p>
              <div class="ss-set-stack-btns">
                <button type="button" class="ss-btn ss-btn-default" data-set-action="telemetry_setup_auto">Enable auto FPS &amp; Net RTT (1-time setup)</button>
                <button type="button" class="ss-btn ss-btn-default" data-set-action="telemetry_start_session">Start telemetry helper (this session)</button>
              </div>
              <div class="ss-set-footnote ss-muted-text">These timing helpers are separate from Star Citizen's Game Telemetry service.</div>
              <label class="ss-set-field-label" for="ss-game-telemetry-passphrase">Star Citizen Game Telemetry passphrase</label>
              <div class="ss-set-uex-row">
                <input id="ss-game-telemetry-passphrase" class="ss-input" type="password" autocomplete="off" spellcheck="false" data-telemetry-passphrase placeholder="Paste the passphrase shown in Star Citizen settings" />
                <button type="button" class="ss-btn ss-btn-accent" data-set-action="telemetry_save_passphrase">Save securely</button>
              </div>
              <div class="ss-set-footnote ss-muted-text">Stored locally with Windows user protection. Used only to connect to the game on this PC.</div>
            </div>
          ` : ''}
        </div>
      `;
      return;
    }

    if (this.activeTab === 'hotkeys') {
      const hk = s.hotkeys ?? {};
      const toggleText = this.capturingSlot === 'toggle'
        ? 'Press a key…'
        : (this.draftHotkeys.toggle.label || formatHotkeyLabel(this.draftHotkeys.toggle));
      const cycleText = this.capturingSlot === 'cycle'
        ? 'Press a key…'
        : (this.draftHotkeys.cycle.label || formatHotkeyLabel(this.draftHotkeys.cycle));

      bodyEl.innerHTML = `
        ${statusBar}
        <div class="ss-card ss-set-card">
          <div class="ss-set-head-row">
            <div>
              <div class="ss-section-heading">IN-GAME HUD SHORTCUTS</div>
              <div class="ss-muted-text">${esc(hk.status_text || 'Bind spare function keys (like F23 / F24) to toggle or cycle HUD tabs without stealing focus.')}</div>
            </div>
            <span class="ss-srv-pill ${hk.hotkey_ok ? 'is-live' : hk.enabled ? 'is-amber' : 'is-muted'}">
              ${hk.hotkey_ok ? 'Active' : hk.enabled ? 'Waiting / Check scope' : 'Disabled'}
            </span>
          </div>

          <div class="ss-set-toggle-list ss-set-two-col">
            <label class="ss-set-toggle-card ${this.draftHotkeys.enabled ? 'is-on' : ''}">
              <input type="checkbox" data-set-hotkey-opt="enabled" ${this.draftHotkeys.enabled ? 'checked' : ''} />
              <div>
                <strong>Enable HUD shortcuts</strong>
                <span>Listen globally for the toggle and cycle keys below.</span>
              </div>
            </label>
            <label class="ss-set-toggle-card ${this.draftHotkeys.game_only ? 'is-on' : ''}">
              <input type="checkbox" data-set-hotkey-opt="game_only" ${this.draftHotkeys.game_only ? 'checked' : ''} />
              <div>
                <strong>Only while game / HUD is focused</strong>
                <span>Recommended so keys never trigger inside other apps.</span>
              </div>
            </label>
          </div>

          <div class="ss-set-hotkey-grid">
            <div class="ss-set-hotkey-box">
              <label>Show / hide activity HUD</label>
              <button type="button" class="ss-set-capture-btn ${this.capturingSlot === 'toggle' ? 'is-recording' : ''}" data-hotkey-capture="toggle">
                ${esc(toggleText)}
              </button>
            </div>
            <div class="ss-set-hotkey-box">
              <label>Next HUD tab (Mining → Piracy → Missions → Hangars → Finder)</label>
              <button type="button" class="ss-set-capture-btn ${this.capturingSlot === 'cycle' ? 'is-recording' : ''}" data-hotkey-capture="cycle">
                ${esc(cycleText)}
              </button>
            </div>
          </div>

          ${this.hotkeyCaptureHint || hk.key_error ? `
            <div class="ss-set-hint ${hk.key_error ? 'is-warn' : ''}">
              ${esc(hk.key_error || this.hotkeyCaptureHint)}
            </div>
          ` : ''}

          <div class="ss-set-actions">
            <button type="button" class="ss-btn ss-btn-accent" data-set-action="save_hotkeys">
              Save shortcuts${this.hotkeysDirty ? ' *' : ''}
            </button>
            <button type="button" class="ss-btn ss-btn-default" data-set-action="preset_f23_f24">Use F23 / F24 (G502 X preset)</button>
          </div>

          <div class="ss-set-tip ss-muted-text">
            Tip: In Logitech G HUB or Razer Synapse, bind side mouse buttons to F23 / F24 on your <code>StarCitizen.exe</code> profile.
          </div>
        </div>
      `;
      return;
    }

    if (this.activeTab === 'privacy') {
      const p = s.privacy ?? {};
      const sr = s.general?.screen_reading !== false;
      const badgeText = !sr
        ? 'STANDARD EDITION · NO SCREEN READER'
        : p.paused
          ? 'CAPTURE PAUSED'
          : p.game_running
            ? 'GAME WINDOW ONLY · LOCAL OCR'
            : 'WAITING FOR STAR CITIZEN';

      bodyEl.innerHTML = `
        ${statusBar}
        <div class="ss-card ss-set-card">
          <div class="ss-set-head-row">
            <div>
              <div class="ss-section-heading">LOCAL PRIVACY &amp; CAPTURE CONTROLS</div>
              <div class="ss-muted-text">Only the verified StarCitizen.exe window is captured locally. OCR never leaves your PC and no screenshots are uploaded.</div>
            </div>
            <span class="ss-srv-pill ${p.paused || !sr ? 'is-amber' : p.game_running ? 'is-live' : 'is-muted'}">${esc(badgeText)}</span>
          </div>

          <div class="ss-set-toggle-list">
            ${sr ? `
              <label class="ss-set-toggle-card ${p.paused ? 'is-on' : ''}">
                <input type="checkbox" data-set-privacy-opt="paused" ${p.paused ? 'checked' : ''} />
                <div>
                  <strong>Pause screen reading across all features</strong>
                  <span>Immediately halts local rock scan and HUD OCR until resumed.</span>
                </div>
              </label>

              <label class="ss-set-toggle-card ${p.pause_unfocused ? 'is-on' : ''}">
                <input type="checkbox" data-set-privacy-opt="pause_unfocused" ${p.pause_unfocused ? 'checked' : ''} />
                <div>
                  <strong>Pause automatically when Alt-Tabbed out of Star Citizen</strong>
                  <span>Ensures frame capture stops whenever the game loses window focus.</span>
                </div>
              </label>
            ` : ''}

            <label class="ss-set-toggle-card ${p.account_access ? 'is-on' : ''}">
              <input type="checkbox" data-set-privacy-opt="account_access" ${p.account_access ? 'checked' : ''} />
              <div>
                <strong>Allow game-account features (Missions, Reputation &amp; Citizens)</strong>
                <span>Uses your active local Star Citizen session credential directly with CIG. No RSI password is stored or requested.</span>
              </div>
            </label>
          </div>

          ${sr ? `
            <div class="ss-set-actions">
              <button type="button" class="ss-btn ss-btn-default" data-set-action="open_privacy_preview">Open live game-capture preview window…</button>
            </div>
          ` : ''}
        </div>
      `;
      return;
    }

    if (this.activeTab === 'strings') {
      const status = this.synthstrings ?? {};
      const statusClass = status.status_kind === 'attention' ? 'is-amber' :
        status.status_kind === 'off' ? 'is-muted' : status.status_kind === 'updating' ? 'is-amber' : 'is-live';
      const checked = status.at && Number.isFinite(status.at)
        ? new Date(status.at * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
        : 'No completed local check recorded';
      bodyEl.innerHTML = `
        ${statusBar}
        <div class="ss-card ss-set-card">
          <div class="ss-set-head-row">
            <div>
              <div class="ss-section-heading">SYNTHSTRINGS · IN-GAME TEXT</div>
              <div class="ss-muted-text">Blueprint and mining labels prepared for the installed Star Citizen build.</div>
            </div>
            <span class="ss-srv-pill ${statusClass}">${esc(status.status_label || 'Text status unavailable')}</span>
          </div>
          <div class="ss-set-strings-patch">${esc(status.patch_label || 'Installed game patch unavailable')}</div>
          <p class="ss-muted-text ss-set-strings-summary">${esc(status.summary || 'SynthScan checks the installed game text and prepares supported labels when Star Citizen is closed.')}</p>
          <div class="ss-set-footnote ss-muted-text">Last verified: ${esc(checked)}</div>
          ${status.restart_required ? '<div class="ss-set-warn">The current Star Citizen session was active when this text file changed. The game loads it only on launch.</div>' : ''}
          <div class="ss-set-actions">
            <button type="button" class="ss-btn ss-btn-accent" data-set-action="strings_check">Check game text</button>
          </div>
          <div class="ss-set-footnote ss-muted-text">Checks wait until Star Citizen closes before changing its text file.</div>
        </div>
      `;
      return;
    }

    // Connections & Packages tab
    const uex = s.uex ?? {};
    const strAvail = s.general?.strings_available !== false;
    bodyEl.innerHTML = `
      ${statusBar}
      <div class="ss-set-grid">
        <div class="ss-card ss-set-card">
          <div class="ss-set-head-row">
            <div>
              <div class="ss-section-heading">UEX CORP ACCOUNT</div>
              <div class="ss-muted-text">Enables player market buyer alerts, UEX trade reports, and refinery price submissions. Encrypted locally via Windows DPAPI.</div>
            </div>
            <span class="ss-srv-pill ${uex.connected ? 'is-live' : 'is-muted'}">
              ${uex.connected ? `Connected (…${esc(uex.suffix || '')})` : 'Not connected'}
            </span>
          </div>
          <div class="ss-set-uex-row">
            <input id="ss-set-uex-key" type="password" class="ss-input" placeholder="Paste 40-char UEX Secret Key (uexcorp.space/api/my-apps)" value="${esc(this.uexKeyDraft)}" />
            <button type="button" class="ss-btn ss-btn-accent" data-set-action="uex_connect">Connect UEX</button>
            <button type="button" class="ss-btn ss-btn-default" data-set-action="uex_disconnect" ${uex.connected ? '' : 'disabled'}>Disconnect</button>
          </div>
        </div>

        <div class="ss-card ss-set-card">
          <div class="ss-section-heading">PACKAGES &amp; ADD-ON CONTROLS</div>
          <div class="ss-settings-grid">
            <button type="button" class="ss-tile-btn" data-set-action="open_modules">
              <strong>Feature Modules…</strong>
              <span>Add or remove optional feature packages with signed verification</span>
            </button>
            ${strAvail ? `
              <button type="button" class="ss-tile-btn" data-set-action="open_strings">
                <strong>SynthStrings Text Settings</strong>
                <span>Inspect or repair localized in-game ore &amp; reputation tags</span>
              </button>
            ` : ''}
            <button type="button" class="ss-tile-btn" data-set-action="open_acceptance">
              <strong>Automations…</strong>
              <span>Configure contract auto-accept, F12 global chat toggle, and mining-only OCR scope</span>
            </button>
          </div>
        </div>
      </div>
    `;
  }
}
