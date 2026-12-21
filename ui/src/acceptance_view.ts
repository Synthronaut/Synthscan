import type { AcceptanceWorkspaceState, DesktopBridge } from './bridge';

export interface AcceptanceViewCallbacks {
  onNotice?: (message: string) => void;
}

const DISPLAYINFO_OPTIONS: { level: number; title: string; subtitle: string }[] = [
  { level: 0, title: 'Off (Default)', subtitle: 'Do not write r_DisplayInfo to user.cfg' },
  { level: 1, title: 'r_DisplayInfo 1', subtitle: 'Compact FPS & server summary' },
  { level: 2, title: 'r_DisplayInfo 2', subtitle: 'Expanded frame & performance stats' },
  { level: 3, title: 'r_DisplayInfo 3', subtitle: 'Full performance, shard & network stats' },
];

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
    const sig = JSON.stringify({
      prefs: this.state.prefs,
      status: this.state.status,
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
      if (!el?.dataset.accPref) return;
      const p = this.state?.prefs ?? {};
      const key = el.dataset.accPref;
      const payload = {
        enabled: key === 'enabled' ? el.checked : Boolean(p.enabled),
        party_enabled: key === 'party_enabled' ? el.checked : Boolean(p.party_enabled),
        friend_enabled: key === 'friend_enabled' ? el.checked : Boolean(p.friend_enabled),
        hide_global_chat: key === 'hide_global_chat' ? el.checked : Boolean(p.hide_global_chat),
        hide_hud_alerts: key === 'hide_hud_alerts' ? el.checked : Boolean(p.hide_hud_alerts),
        displayinfo_level: p.displayinfo_level ?? 0,
        di_changed: false,
      };
      this.savePrefs(payload);
    });

    this.root.addEventListener('click', (ev) => {
      const btn = (ev.target as HTMLElement | null)?.closest<HTMLButtonElement>('[data-acc-di-level]');
      if (!btn) return;
      const level = Math.max(0, Math.min(3, Number.parseInt(btn.dataset.accDiLevel ?? '0', 10) || 0));
      const p = this.state?.prefs ?? {};
      this.savePrefs({
        enabled: Boolean(p.enabled),
        party_enabled: Boolean(p.party_enabled),
        friend_enabled: Boolean(p.friend_enabled),
        hide_global_chat: Boolean(p.hide_global_chat),
        hide_hud_alerts: Boolean(p.hide_hud_alerts),
        displayinfo_level: level,
        di_changed: true,
      });
    });

    this.renderBody();
  }

  private savePrefs(payload: {
    enabled: boolean;
    party_enabled: boolean;
    friend_enabled: boolean;
    hide_global_chat: boolean;
    hide_hud_alerts: boolean;
    displayinfo_level: number;
    di_changed: boolean;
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
    const fresh = Boolean(st.fresh);
    const armed = Boolean(st.armed);
    const diLevel = Math.max(0, Math.min(3, Number(p.displayinfo_level ?? 0)));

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

    body.innerHTML = `
      ${this.state?.status_message ? `<div class="ss-set-status-banner">${esc(this.state.status_message)}</div>` : ''}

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
        <div>
          <div class="ss-section-heading">STARTUP TELEMETRY OVERLAY (<code>r_DisplayInfo</code> IN <code>user.cfg</code>)</div>
          <p class="ss-muted-text">Applied automatically to Star Citizen's <code>user.cfg</code> for future launches.</p>
          <p class="ss-muted-text" style="color:#efba70">Screen reading · Full edition only. Level 3 lets Server HUD read visible shard and server counts locally from the game window. Frames stay on this PC. Reading pauses on focus loss by default. Select Off to disable it.</p>
        </div>
        <div class="ss-acc-di-grid">
          ${DISPLAYINFO_OPTIONS.map((opt) => `
            <button type="button" class="ss-acc-di-card ${diLevel === opt.level ? 'is-selected' : ''}" data-acc-di-level="${opt.level}">
              <strong>${esc(opt.title)}</strong>
              <span>${esc(opt.subtitle)}</span>
            </button>
          `).join('')}
        </div>
      </div>
    `;
  }
}
