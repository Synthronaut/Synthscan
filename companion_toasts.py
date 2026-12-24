"""Short passive HUD notices; flip-down shutter notification for friend/org shard arrivals."""
import math
import time

SHUTTER_WIDTH = 580
SHUTTER_HEIGHT = 60
OPEN_DURATION = 0.20
CLOSE_DURATION = 0.16
DISPLAY_DURATION = 10.0

SCROLL_IN_DURATION = 0.28
HOLD_DURATION = 10.0
SCROLL_OUT_DURATION = 0.26

NOTICE_KINDS = ('player_join', 'buyer_match', 'uex_notice', 'uex_message', 'combat_kill', 'combat_death', 'bomb_kill', 'rank_up', 'blueprint_acquired', 'test_notice')


class NoticeGate:
    def __init__(self, started_at):
        self.started_at = started_at
        self.seen = set()

    def consume(self, snapshot, owner, session_token, enabled, now):
        if snapshot.get('owner_pid') != owner or not 0 <= now - snapshot.get('written_at', 0) < 60:
            return []
        result = []
        for event in snapshot.get('events', []):
            identifier = event.get('id')
            at = event.get('at', 0)
            if not identifier or identifier in self.seen:
                continue
            self.seen.add(identifier)
            if not enabled or not isinstance(at, (float, int)) or not math.isfinite(at) or at < self.started_at or not 0 <= now - at < 60:
                continue
            if event.get('kind') == 'player_join' and (not session_token or event.get('session_token') != session_token):
                continue
            if event.get('kind') in NOTICE_KINDS:
                result.append(event)
        if len(self.seen) > 2000:
            self.seen = {e.get('id') for e in snapshot.get('events', []) if e.get('id')}
        return result


def _event_category(event):
    cat = str(event.get('category', '')).lower()
    if cat in ('friend', 'org', 'enemy_org', 'tagged', 'uex', 'killed_by', 'you_killed', 'bomb_kill', 'career', 'blueprint'):
        return cat
    kind = str(event.get('kind', '')).lower()
    if kind in ('buyer_match', 'uex_notice', 'uex_message'):
        return 'uex'
    if kind == 'bomb_kill':
        return 'bomb_kill'
    if kind == 'combat_death':
        return 'killed_by'
    if kind == 'combat_kill':
        return 'you_killed'
    title = str(event.get('title', '')).lower()
    detail = str(event.get('detail', '')).lower()
    if 'bombed' in title or 'bomb kill' in title or 'ordnance' in title or 'flag [2022]' in detail:
        return 'bomb_kill'
    if 'killed by' in title or 'destroyed your' in detail:
        return 'killed_by'
    if 'you killed' in title or 'you destroyed' in title:
        return 'you_killed'
    if 'uex' in title or 'buy request' in title:
        return 'uex'
    if 'enemy org' in title or 'enemy org' in detail or any(w in title for w in ('aggressive', 'avoid', 'hostile', 'pirate')):
        return 'enemy_org'
    if 'friend joined' in title or 'friend on shard' in detail or 'friend' in title:
        return 'friend'
    if 'org member' in title or 'org' in title:
        return 'org'
    return 'tagged'


def event_style(event):
    cat = _event_category(event or {})
    kind = str((event or {}).get('kind', '')).lower()
    styles = {
        'career': {
            'accent': '#fbbf24', 'bg': '#171307', 'border': '#59400c',
            'pill_bg': '#382907', 'pill_fg': '#fbbf24', 'label': 'RANK UP',
        },
        'blueprint': {
            'accent': '#38bdf8', 'bg': '#08121c', 'border': '#153247',
            'pill_bg': '#0d2538', 'pill_fg': '#38bdf8', 'label': 'BLUEPRINT',
        },
        'friend': {
            'accent': '#2DE17A',
            'bg': '#071711',
            'border': '#1d482d',
            'pill_bg': '#0f2f1c',
            'pill_fg': '#2DE17A',
            'label': 'FRIEND',
        },
        'org': {
            'accent': '#FF9128',
            'bg': '#171007',
            'border': '#4d2b0e',
            'pill_bg': '#361c07',
            'pill_fg': '#FF9128',
            'label': 'ORG',
        },
        'enemy_org': {
            'accent': '#FF4444',
            'bg': '#19080c',
            'border': '#4d1217',
            'pill_bg': '#380c12',
            'pill_fg': '#FF4444',
            'label': 'HOSTILE',
        },
        'tagged': {
            'accent': '#38bdf8',
            'bg': '#08121c',
            'border': '#153247',
            'pill_bg': '#0d2538',
            'pill_fg': '#38bdf8',
            'label': 'TAGGED',
        },
        'uex': {
            'accent': '#f59e0b',
            'bg': '#181106',
            'border': '#52340b',
            'pill_bg': '#382206',
            'pill_fg': '#fbbf24',
            'label': 'UEX MSG' if kind == 'uex_message' else ('UEX BUYER' if kind == 'buyer_match' else 'UEX'),
        },
        'killed_by': {
            'accent': '#ff2e55',
            'bg': '#1c070c',
            'border': '#6e1428',
            'pill_bg': '#450a18',
            'pill_fg': '#ff4d6d',
            'label': 'KILLED BY',
        },
        'you_killed': {
            'accent': '#c084fc',
            'bg': '#150a21',
            'border': '#4c1d95',
            'pill_bg': '#2e1065',
            'pill_fg': '#d8b4fe',
            'label': 'KILL',
        },
        'bomb_kill': {
            'accent': '#f97316',
            'bg': '#1c0c05',
            'border': '#7c2d12',
            'pill_bg': '#431407',
            'pill_fg': '#fb923c',
            'label': 'ORDNANCE',
        },
    }
    return styles.get(cat, styles['tagged'])


class RibbonBannerAnimator:
    """Drives the 10-second in-bar scroll-down notification animation inside the Top Server HUD."""

    def __init__(self, scroll_in=SCROLL_IN_DURATION, hold=HOLD_DURATION, scroll_out=SCROLL_OUT_DURATION):
        self.scroll_in = scroll_in
        self.hold = hold
        self.scroll_out = scroll_out
        self.queue = []
        self.current = None
        self.extra_count = 0
        self.phase = 'idle'
        self.phase_start = 0.0
        self.hold_until = 0.0
        self.shown = 0

    def active(self):
        return self.phase != 'idle'

    def enqueue(self, events, now=None):
        now = time.time() if now is None else now
        if not events:
            return
        items = [dict(e) for e in events if isinstance(e, dict)]
        if not items:
            return
        if self.phase == 'idle':
            self.current = items[0]
            self.extra_count = max(0, len(items) - 1)
            self.queue.extend(items[1:])
            self.phase = 'scrolling_in'
            self.phase_start = now
            self.hold_until = now + self.scroll_in + self.hold
            self.shown += len(items)
        elif self.phase in ('scrolling_in', 'holding'):
            self.current = items[-1]
            self.extra_count += len(items)
            self.hold_until = now + self.hold
            self.shown += len(items)
        elif self.phase == 'scrolling_out':
            self.queue.extend(items)
            self.shown += len(items)

    def replay(self, event, now=None):
        now = time.time() if now is None else now
        if not isinstance(event, dict):
            return
        self.queue.clear()
        self.current = dict(event)
        self.extra_count = 0
        self.phase = 'scrolling_in'
        self.phase_start = now
        self.hold_until = now + self.scroll_in + self.hold
        self.shown += 1

    def step(self, now=None, session_token=None, enabled=True):
        now = time.time() if now is None else now
        if not enabled:
            self.queue.clear()
            self.current = None
            self.extra_count = 0
            self.phase = 'idle'
            return self.state_dict(0.0, -1.0, 0.0)

        if self.current and self.current.get('kind') == 'player_join' and session_token and self.current.get('session_token') not in (None, '', session_token):
            if self.phase in ('scrolling_in', 'holding'):
                self.phase = 'scrolling_out'
                self.phase_start = now

        if self.phase == 'scrolling_in':
            dt = max(0.0, now - self.phase_start)
            p = min(1.0, dt / self.scroll_in) if self.scroll_in > 0 else 1.0
            ease = 1.0 - (1.0 - p) ** 3
            stats_dy = ease
            notif_dy = -(1.0 - ease)
            if p >= 1.0:
                self.phase = 'holding'
                self.phase_start = now
                self.hold_until = now + self.hold
                return self.state_dict(1.0, 0.0, 1.0)
            return self.state_dict(stats_dy, notif_dy, 1.0)

        if self.phase == 'holding':
            rem = self.hold_until - now
            if rem <= 0:
                self.phase = 'scrolling_out'
                self.phase_start = now
            else:
                frac = max(0.0, min(1.0, rem / self.hold)) if self.hold > 0 else 0.0
                return self.state_dict(1.0, 0.0, frac)

        if self.phase == 'scrolling_out':
            dt = max(0.0, now - self.phase_start)
            p = min(1.0, dt / self.scroll_out) if self.scroll_out > 0 else 1.0
            ease = 1.0 - (1.0 - p) ** 3
            notif_dy = ease
            stats_dy = -(1.0 - ease)
            if p >= 1.0:
                if self.queue:
                    self.current = self.queue.pop(0)
                    self.extra_count = len(self.queue)
                    self.queue.clear()
                    self.phase = 'scrolling_in'
                    self.phase_start = now
                    self.hold_until = now + self.scroll_in + self.hold
                    return self.state_dict(0.05, -0.95, 1.0)
                self.current = None
                self.extra_count = 0
                self.phase = 'idle'
                return self.state_dict(0.0, -1.0, 0.0)
            return self.state_dict(stats_dy, notif_dy, 0.0)

        return self.state_dict(0.0, -1.0, 0.0)

    def state_dict(self, stats_dy, notif_dy, hold_rem):
        return {
            'phase': self.phase,
            'stats_dy_frac': round(float(stats_dy), 3),
            'notif_dy_frac': round(float(notif_dy), 3),
            'hold_rem_frac': round(float(hold_rem), 2),
            'event': self.current,
            'extra_count': self.extra_count,
        }


class CompanionToast:
    def __init__(self, root, bounds):
        import tkinter as tk
        import ctypes
        from ctypes import wintypes as w

        self.root = root
        self.bounds = bounds
        self.until = 0.0
        self.events = []
        self.shown = 0

        # Animation state: 'closed', 'opening', 'open', 'closing'
        self.anim_state = 'closed'
        self.anim_start = 0.0
        self.current_height = 0
        self.anim_timer = None

        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.title('SynthScan HUD Shutter')
        self.win.overrideredirect(True)
        self.win.wm_attributes('-topmost', True)
        self.win.wm_attributes('-alpha', 0.96)

        self.canvas = tk.Canvas(
            self.win,
            width=SHUTTER_WIDTH,
            height=SHUTTER_HEIGHT,
            bg='#090d14',
            highlightthickness=0
        )
        self.canvas.pack(fill='both', expand=True)

        self.win.update_idletasks()
        api = ctypes.windll.user32
        api.GetParent.argtypes = [w.HWND]
        api.GetParent.restype = w.HWND
        self.hwnd = api.GetParent(self.win.winfo_id()) or self.win.winfo_id()

        api.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_long]
        api.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
        api.GetWindowLongW.restype = ctypes.c_long
        # WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT
        api.SetWindowLongW(self.hwnd, -20, api.GetWindowLongW(self.hwnd, -20) | 0x80000 | 0x80 | 0x08000000 | 0x20)

        api.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
        api.SetWindowDisplayAffinity(self.hwnd, 0x11)

    def _render_shutter(self, height):
        if not self.events or height <= 0:
            return
        event = self.events[0]
        st = event_style(event)
        canvas = self.canvas
        canvas.delete('all')
        w = max(260, int(canvas.winfo_width() or SHUTTER_WIDTH))

        # Crisp dark card background
        canvas.create_rectangle(0, 0, w, height, fill=st['bg'], outline=st['border'], width=1)

        # Countdown progress bar along bottom edge
        if height >= 4:
            rem = max(0.0, min(1.0, (self.until - time.time()) / DISPLAY_DURATION)) if DISPLAY_DURATION > 0 else 1.0
            prog_w = max(4, int(w * rem))
            canvas.create_line(0, height - 2, w, height - 2, fill='#1e293b', width=2)
            canvas.create_line(0, height - 2, prog_w, height - 2, fill=st['accent'], width=2)

        # Row 1: Category Pill + Crisp Title
        if height >= 24:
            pill_label = st['label']
            pill_w = max(54, len(pill_label) * 7 + 16)
            pill_x1, pill_y1 = 12, 8
            pill_x2, pill_y2 = pill_x1 + pill_w, 26
            canvas.create_rectangle(pill_x1, pill_y1, pill_x2, pill_y2, fill=st['pill_bg'], outline=st['accent'], width=1)
            canvas.create_text((pill_x1 + pill_x2) // 2, 17, text=pill_label, fill=st['pill_fg'], font=('Segoe UI', -10, 'bold'))

            title = str(event.get('title') or 'Notification').strip()
            if len(self.events) > 1:
                title += f'  (+{len(self.events) - 1} more)'
            text_x = pill_x2 + 12
            max_title = max(24, int((w - text_x - 16) / 6.8))
            if len(title) > max_title:
                title = title[:max(1, max_title - 1)] + '…'
            canvas.create_text(text_x, 17, anchor='w', text=title, fill='#f8fafc', font=('Segoe UI', -12, 'bold'))

        # Row 2: Dedicated full-width Detail line (zero truncation collision)
        if height >= 44:
            detail = str(event.get('detail') or '').strip()
            if detail:
                max_det = max(32, int((w - 28) / 6.0))
                if len(detail) > max_det:
                    detail = detail[:max(1, max_det - 1)] + '…'
                canvas.create_text(14, 42, anchor='w', text=detail, fill='#cbd5e1', font=('Segoe UI', -11))

    def _apply_geometry(self, height, anchor_geometry=None):
        rect = self.bounds() if callable(self.bounds) else None
        if not rect and anchor_geometry and len(anchor_geometry) >= 4:
            rect = {'left': anchor_geometry[0], 'top': anchor_geometry[1], 'width': anchor_geometry[2], 'height': anchor_geometry[3]}
        if not rect:
            return False

        width = min(SHUTTER_WIDTH, max(260, rect.get('width', 1920) - 48))
        if anchor_geometry and len(anchor_geometry) >= 4 and anchor_geometry[2] > 0:
            left = anchor_geometry[0] + (anchor_geometry[2] - width) // 2
            top = anchor_geometry[1] + anchor_geometry[3] + 1
        else:
            left = rect['left'] + (rect.get('width', 1920) - width) // 2
            top = rect['top'] + 36

        self.win.geometry(f'{width}x{height}')
        import ctypes
        from ctypes import wintypes as w
        api = ctypes.windll.user32
        api.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
        api.SetWindowPos(self.hwnd, ctypes.c_void_p(-1), int(left), int(top), int(width), int(height), 0x10 | 0x40)
        return True

    def _anim_step(self, anchor_geometry=None):
        now = time.time()
        if self.anim_state == 'opening':
            dt = now - self.anim_start
            p = min(1.0, dt / OPEN_DURATION) if OPEN_DURATION > 0 else 1.0
            ease = 1.0 - (1.0 - p) ** 3
            self.current_height = max(4, int(SHUTTER_HEIGHT * ease))
            self._render_shutter(self.current_height)
            self._apply_geometry(self.current_height, anchor_geometry)
            if p >= 1.0:
                self.anim_state = 'open'
                self.current_height = SHUTTER_HEIGHT
            else:
                self.anim_timer = self.root.after(16, lambda: self._anim_step(anchor_geometry))
        elif self.anim_state == 'closing':
            dt = now - self.anim_start
            p = min(1.0, dt / CLOSE_DURATION) if CLOSE_DURATION > 0 else 1.0
            ease = p * p
            self.current_height = max(0, int(SHUTTER_HEIGHT * (1.0 - ease)))
            if self.current_height <= 4 or p >= 1.0:
                self.anim_state = 'closed'
                self.win.withdraw()
            else:
                self._render_shutter(self.current_height)
                self._apply_geometry(self.current_height, anchor_geometry)
                self.anim_timer = self.root.after(16, lambda: self._anim_step(anchor_geometry))

    def update(self, events, enabled, now=None, session_token=None, anchor_geometry=None):
        now = time.time() if now is None else now
        if events:
            self.events = events
            self.until = now + DISPLAY_DURATION
            self.shown += 1
            if self.anim_state in ('closed', 'closing'):
                self.anim_state = 'opening'
                self.anim_start = now
                self.current_height = 4
                self.win.deiconify()
                self._render_shutter(self.current_height)
                self._apply_geometry(self.current_height, anchor_geometry)
                self._anim_step(anchor_geometry)
            elif self.anim_state == 'open':
                self._render_shutter(SHUTTER_HEIGHT)
                self._apply_geometry(SHUTTER_HEIGHT, anchor_geometry)

        # Check dismissal conditions
        dismiss = (
            not enabled
            or now >= self.until
            or any(e.get('kind') == 'player_join' and e.get('session_token') != session_token for e in self.events)
        )
        if dismiss:
            if self.anim_state in ('open', 'opening'):
                self.anim_state = 'closing'
                self.anim_start = now
                self._anim_step(anchor_geometry)
            elif self.anim_state == 'closed':
                self.win.withdraw()
            return

        if self.anim_state == 'open':
            self._render_shutter(SHUTTER_HEIGHT)
            self._apply_geometry(SHUTTER_HEIGHT, anchor_geometry)
