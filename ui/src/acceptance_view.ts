import type { AcceptanceWorkspaceState, DesktopBridge } from './bridge';

export interface AcceptanceViewCallbacks {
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

export class AcceptanceViewController {
  private readonly root: HTMLElement;
  private readonly bridge: DesktopBridge;
  private readonly callbacks: AcceptanceViewCallbacks;

  private state: AcceptanceWorkspaceState | null = null;
  private lastSignature = '';

  constructor(root: HTMLElement, bridge: DesktopBridge, callbacks: AcceptanceViewCallbacks = {}) {
    this.root = root;
    this.bridge = bridge;
    this.callbacks = callbacks;
    this.renderShell();
  }

  public update(ws?: AcceptanceWorkspaceState | null): void {
    this.state = ws ?? {};
    const autoShare = this.state.auto_share;
    const sig = JSON.stringify({
      prefs: this.state.prefs,
      status: this.state.status,
      autoShare,
      autoLaunchMode: this.state.auto_launch_mode,
      autoShareSecond: autoShare?.enabled && autoShare.due_at ? Math.ceil(autoShare.due_at - Date.now() / 1000) : 0,
      msg: this.state.status_message,
    });
    if (sig !== this.lastSignature) {
      this.lastSignature = sig;
      this.renderBody();
    }
  }

  private renderShell(): void {
    this.root.innerHTML = `<div class="ss-acc-shell" id="ss-acc-body"></div>`;

    this.root.addEventListener('change', (ev) => {
      const el = ev.target as HTMLInputElement | null;
      if (el?.dataset.autoShare === 'true') {
        void this.bridge.sendCommand({ action: 'set_auto_share_contracts', confirmed: true, enabled: el.checked });
        this.callbacks.onNotice?.(el.checked ? 'Enabling automatic contract sharing…' : 'Pausing automatic contract sharing…');
        return;
      }
      if (el?.dataset.autoLaunchMode) {
        const mode = el.dataset.autoLaunchMode;
        void this.bridge.sendCommand({ action: 'auto_launch_save', mode });
        this.callbacks.onNotice?.(mode === 'off'
          ? 'Turning off automatic SynthScan launch…'
          : `Setting SynthScan to start with ${mode === 'launcher' ? 'RSI Launcher' : 'Star Citizen'}…`);
        return;
      }
      if (!el?.dataset.accPref) return;
      const p = this.state?.prefs ?? {};
      const key = el.dataset.accPref;
      const payload = {
        enabled: key === 'enabled' ? el.checked : Boolean(p.enabled),
        party_enabled: key === 'party_enabled' ? el.checked : Boolean(p.party_enabled),
        friend_enabled: key === 'friend_enabled' ? el.checked : Boolean(p.friend_enabled),
        hide_global_chat: key === 'hide_global_chat' ? el.checked : Boolean(p.hide_global_chat),
        hide_hud_alerts: key === 'hide_hud_alerts' ? el.checked : Boolean(p.hide_hud_alerts),
      };
      this.savePrefs(payload);
    });

    this.renderBody();
  }

  private savePrefs(payload: {
    enabled: boolean;
    party_enabled: boolean;
    friend_enabled: boolean;
    hide_global_chat: boolean;
    hide_hud_alerts: boolean;
  }): void {
    void this.bridge.sendCommand({
      action: 'acceptance_save_prefs',
      ...payload,
    });
    this.callbacks.onNotice?.('Saving automation preference…');
  }

  private renderBody(): void {
    const body = this.root.querySelector<HTMLElement>('#ss-acc-body');
    if (!body) return;

    const p = this.state?.prefs ?? {};
    const st = this.state?.status ?? {};
    const autoShare = this.state?.auto_share ?? {};
    const autoLaunchMode = ['launcher', 'game', 'off'].includes(this.state?.auto_launch_mode ?? '')
      ? this.state?.auto_launch_mode
      : 'off';
    const fresh = Boolean(st.fresh);
    const armed = Boolean(st.armed);

    const pillClass = st.error
      ? 'is-warn'
      : fresh && armed
        ? st.paused_reason
          ? 'is-amber'
          : 'is-live'
        : 'is-muted';

    const pillLabel = st.error
      ? 'DISARMED'
      : fresh
        ? armed
          ? st.paused_reason
            ? 'PAUSED'
            : 'WATCHING'
          : 'IDLE'
        : 'WAITING FOR WATCHER';

    const statusLine = st.error || st.decision || (fresh ? 'Ready — changes apply immediately.' : 'Settings saved. Waiting for the background watcher.');
    const autoShareActive = Boolean(autoShare.fresh && autoShare.enabled);
    const autoShareDetails = !autoShare.fresh
      ? 'Party service is waiting for a live session.'
      : autoShareActive
        ? autoShare.status || (autoShare.party_member_count && autoShare.party_member_count > 1
          ? 'On · watching for party or contract changes.'
          : 'On · waiting for a party')
        : autoShare.status || 'Automatic sharing is off.';

    body.innerHTML = `
      ${this.state?.status_message ? `<div class="ss-set-status-banner">${esc(this.state.status_message)}</div>` : ''}

      <div class="ss-card ss-set-card ss-auto-launch-card">
        <div class="ss-section-heading">START SYNTHSCAN WITH</div>
        <fieldset class="ss-auto-launch-options" aria-label="Automatically start SynthScan">
          <label class="ss-set-toggle-card ${autoLaunchMode === 'launcher' ? 'is-on' : ''}">
            <input type="radio" name="ss-auto-launch-mode" data-auto-launch-mode="launcher" value="launcher" ${autoLaunchMode === 'launcher' ? 'checked' : ''} />
            <div><strong>RSI Launcher</strong><span>A small helper waits while the launcher is open, then opens SynthScan with the game. It exits after the game closes.</span></div>
          </label>
          <label class="ss-set-toggle-card ${autoLaunchMode === 'game' ? 'is-on' : ''}">
            <input type="radio" name="ss-auto-launch-mode" data-auto-launch-mode="game" value="game" ${autoLaunchMode === 'game' ? 'checked' : ''} />
            <div><strong>Star Citizen</strong><span>Open SynthScan only when the game process starts.</span></div>
          </label>
          <label class="ss-set-toggle-card ${autoLaunchMode === 'off' ? 'is-on' : ''}">
            <input type="radio" name="ss-auto-launch-mode" data-auto-launch-mode="off" value="off" ${autoLaunchMode === 'off' ? 'checked' : ''} />
            <div><strong>Never</strong><span>Remove the automatic launch trigger. Open SynthScan manually when you want it.</span></div>
          </label>
        </fieldset>
        <div class="ss-set-footnote ss-muted-text">Windows starts a short-lived process trigger on launch events. No SynthScan watcher runs while both the RSI Launcher and Star Citizen are closed. Choosing an option applies it immediately.</div>
      </div>

      <div class="ss-card ss-acc-status-card">
        <div class="ss-set-head-row">
          <div>
            <div class="ss-srv-eyebrow">BACKGROUND AUTOMATION ENGINE</div>
            <div class="ss-acc-decision">${esc(statusLine)}</div>
          </div>
          <span class="ss-srv-pill ${pillClass}">${esc(pillLabel)}</span>
        </div>
        ${fresh ? `
          <div class="ss-acc-metrics">
            <span>Queued: <strong>${st.queued ?? 0}</strong></span>
            <span>Attempts: <strong>${st.attempts ?? 0}</strong></span>
            <span>Confirmed contracts: <strong>${st.confirmed ?? 0}</strong></span>
            ${st.global_chat_status ? `<span>Chat F12: <strong>${esc(st.global_chat_status)}</strong></span>` : ''}
          </div>
        ` : ''}
      </div>

      <div class="ss-card ss-set-card">
        <div class="ss-section-heading">INCOMING INVITES &amp; JOIN ACTIONS</div>
        <div class="ss-set-toggle-list ss-set-two-col">
          <label class="ss-set-toggle-card ${p.enabled ? 'is-on' : ''}">
            <input type="checkbox" data-acc-pref="enabled" ${p.enabled ? 'checked' : ''} />
            <div>
              <strong>Automatically accept shared contracts</strong>
              <span>Confirms incoming mission shares while Star Citizen is focused and no menus block the accept key.</span>
            </div>
          </label>

          <label class="ss-set-toggle-card ${p.party_enabled ? 'is-on' : ''}">
            <input type="checkbox" data-acc-pref="party_enabled" ${p.party_enabled ? 'checked' : ''} />
            <div>
              <strong>Automatically accept party invitations</strong>
              <span>Accepts party invites safely while retries wait cleanly behind game menus.</span>
            </div>
          </label>

          <label class="ss-set-toggle-card ${p.friend_enabled ? 'is-on' : ''}">
            <input type="checkbox" data-acc-pref="friend_enabled" ${p.friend_enabled ? 'checked' : ''} />
            <div>
              <strong>Automatically accept friend requests</strong>
              <span>Accepts incoming friend notifications while actively playing in the game window.</span>
            </div>
          </label>

          <label class="ss-set-toggle-card ${p.hide_global_chat ? 'is-on' : ''}">
            <input type="checkbox" data-acc-pref="hide_global_chat" ${p.hide_global_chat ? 'checked' : ''} />
            <div>
              <strong>Hide global chat after joining (F12)</strong>
              <span>Presses F12 once after shard loading finishes when Star Citizen is focused (keep chat bound to F12).</span>
            </div>
          </label>

          <label class="ss-set-toggle-card ${p.hide_hud_alerts ? 'is-on' : ''}">
            <input type="checkbox" data-acc-pref="hide_hud_alerts" ${p.hide_hud_alerts ? 'checked' : ''} />
            <div>
              <strong>Hide alerts on the status HUD</strong>
              <span>Removes the ALERTS counter and sliding toast banners from the top in-game overlay ribbon.</span>
            </div>
          </label>
        </div>
      </div>

      <div class="ss-card ss-set-card">
        <div class="ss-section-heading">PARTY CONTRACT SHARING</div>
        <div class="ss-set-toggle-list">
          <label class="ss-set-toggle-card ${autoShareActive ? 'is-on' : ''}">
            <input type="checkbox" data-auto-share="true" ${autoShareActive ? 'checked' : ''} ${autoShare.fresh ? '' : 'disabled'} />
            <div>
              <strong>Automatically re-share active contracts with your party</strong>
              <span>${esc(autoShareDetails)}. Shares when a new active contract or party member appears, checking for contract changes about once a minute while a party is active. The setting resets when SynthScan restarts.</span>
            </div>
          </label>
        </div>
      </div>

      <div class="ss-card ss-set-card">
        <div class="ss-section-heading">MINING OCR SCOPE</div>
        <p class="ss-muted-text">Screen recognition is limited to mining rock signatures. Generic r_DisplayInfo, population and HUD OCR are retired for Star Citizen 5.0.</p>
      </div>
    `;
  }
}
