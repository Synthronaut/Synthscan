"""Small no-activate region dropdown, reading existing session history only."""
from overlay_input import input_blocked
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import time
from telemetry_core import timestamp
from hud_layout import shard_label

TAIPEI = timezone(timedelta(hours=8))


def recent_visits(snapshot, limit=8):
    rows = []
    for session in snapshot.get('sessions', []):
        joined = timestamp(session.get('joined_at'))
        if joined is None:
            continue
        left = timestamp(session.get('left_at'))
        current = bool(snapshot.get('session_token') and session.get('active') and
                       session.get('full_shard_id') == snapshot.get('full_shard_id'))
        def date(at):
            return datetime.fromtimestamp(at, TAIPEI).strftime('%Y-%m-%d %H:%M:%S')
        rows.append(dict(joined=joined, region=session.get('region_display') or session.get('region_raw') or '--',
                         server=shard_label(session.get('game_shard_name') or session.get('server_name'), session.get('shard_id')),
                         full=session.get('full_shard_id', ''), current=current,
                         times=f"{date(joined)} → {date(left) if left is not None else ('now' if current else 'end unrecorded')}"))
    return sorted(rows, key=lambda r: r['joined'], reverse=True)[:limit]


class RegionHistory:
    def __init__(self, root):
        import tkinter as tk
        self.root=root; self.visible=False; self.open=False; self.snapshot={}; self.geometry=None
        self.window=tk.Toplevel(root);self.window.withdraw();self.window.overrideredirect(True)
        self.window.title('SynthScan region history');self.window.attributes('-topmost',True)
        self.canvas=tk.Canvas(self.window,bg='#070a0f',highlightthickness=0,bd=0,cursor='hand2')
        self.canvas.pack(fill='both',expand=True)
        self.popup=tk.Toplevel(root);self.popup.withdraw();self.popup.overrideredirect(True)
        self.popup.title('Recent regions and servers');self.popup.attributes('-topmost',True)
        self.content=tk.Canvas(self.popup,bg='#0b111a',highlightthickness=1,highlightbackground='#334155',bd=0)
        self.content.pack(fill='both',expand=True)
        self.window.update_idletasks();self.popup.update_idletasks()
        self.hwnd=self.native_input(self.window);self.popup_hwnd=self.native_input(self.popup)
        self.canvas.bind('<ButtonPress-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.drag)
        self.canvas.bind('<ButtonRelease-1>',self.release)

    @staticmethod
    def native_input(window):
        import ctypes
        from ctypes import wintypes as w
        api=ctypes.windll.user32;api.GetParent.argtypes=[w.HWND];api.GetParent.restype=w.HWND
        hwnd=api.GetParent(window.winfo_id()) or window.winfo_id()
        api.GetWindowLongW.argtypes=[w.HWND,ctypes.c_int];api.SetWindowLongW.argtypes=[w.HWND,ctypes.c_int,ctypes.c_long]
        api.SetWindowLongW(hwnd,-20,(api.GetWindowLongW(hwnd,-20)|0x80000|0x80|0x08000000)|0x20)
        # WS_EX_LAYERED alone does not make a window drawable. Windows requires
        # an initial alpha/color-key setting (or UpdateLayeredWindow). The
        # button later gets Tk opacity; the popup otherwise never did.
        api.SetLayeredWindowAttributes.argtypes=[w.HWND,w.DWORD,w.BYTE,w.DWORD]
        if not api.SetLayeredWindowAttributes(hwnd,0,255,2):
            raise OSError('Could not initialize HUD window opacity')
        api.SetWindowDisplayAffinity.argtypes=[w.HWND,w.DWORD];api.SetWindowDisplayAffinity(hwnd,0)
        # Explicitly accept the first click without activating the window. Tk's
        # default mouse-activation handling must not consume that first click.
        proc_type=ctypes.WINFUNCTYPE(ctypes.c_ssize_t,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
        api.GetWindowLongPtrW.argtypes=[w.HWND,ctypes.c_int];api.GetWindowLongPtrW.restype=ctypes.c_ssize_t
        api.SetWindowLongPtrW.argtypes=[w.HWND,ctypes.c_int,ctypes.c_ssize_t];api.SetWindowLongPtrW.restype=ctypes.c_ssize_t
        api.CallWindowProcW.argtypes=[ctypes.c_void_p,w.HWND,w.UINT,w.WPARAM,w.LPARAM];api.CallWindowProcW.restype=ctypes.c_ssize_t
        original=api.GetWindowLongPtrW(hwnd,-4)
        @proc_type
        def mouse_proc(handle,message,wp,lp):
            if message==0x21:
                guard=getattr(window,'input_guard',None)
                return 4 if guard is None or guard() else 3  # protect gameplay; desktop edit remains non-activating
            return api.CallWindowProcW(original,handle,message,wp,lp)
        window._mouse_proc=mouse_proc
        api.SetWindowLongPtrW(hwnd,-4,ctypes.cast(mouse_proc,ctypes.c_void_p).value)
        return hwnd

    @staticmethod
    def place(hwnd, x, y, width, height):
        import ctypes
        from ctypes import wintypes as w
        api=ctypes.windll.user32
        api.SetWindowPos.argtypes=[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
        api.SetWindowPos(hwnd,w.HWND(-1),x,y,width,height,0x10|0x40)

    def press(self,event):
        if input_blocked(self):self.origin=None;return
        self.origin=(event.x_root,event.y_root)
        self.last_input=dict(kind='press',x=event.x,y=event.y,at=time.time())

    def drag(self,event):
        pass  # The region control is a button, never a drag handle.

    def release(self,event):
        origin=getattr(self,'origin',None);self.origin=None
        self.last_input=dict(kind='release',x=event.x,y=event.y,at=time.time(),had_press=bool(origin),
                             width=self.canvas.winfo_width(),height=self.canvas.winfo_height())
        # Tk event coordinates and native screen coordinates can differ under
        # display scaling. Hit-test in the same widget-local space as the event.
        if origin and 0<=event.x<self.canvas.winfo_width() and 0<=event.y<self.canvas.winfo_height():
            self.toggle()

    def hide_popup(self,reason='explicit_close'):
        if self.open:self.last_transition=dict(open=False,reason=reason,at=time.time())
        self.popup.withdraw();self.open=False

    def toggle(self):
        if input_blocked(self):return
        if self.open:self.hide_popup();return
        if not self.visible:return
        other=getattr(getattr(self,'ribbon',None),'notification_history',None)
        if other and getattr(other,'open',False):other.hide_popup('other_popup')
        rows=recent_visits(self.snapshot)
        from shard_observations import popup_context
        context=popup_context(self.snapshot);extra=len(context)*18
        width=510;height=(36+len(rows)*52 if rows else 72)+32+extra
        c=self.content;c.configure(width=width,height=height);c.delete('all')
        c.create_text(12,15,anchor='w',text='RECENT REGIONS / SERVERS · TAIPEI (UTC+8)',fill='#94a3b8',font=('Consolas',9,'bold'))
        for index,line in enumerate(context):c.create_text(12,36+index*18,anchor='w',text=line,fill='#94a3b8',font=('Consolas',8))
        if not rows:c.create_text(12,47+extra,anchor='w',text='No recorded visits yet.',fill='#cbd5e1',font=('Consolas',9))
        for i,row in enumerate(rows):
            y=35+extra+i*52
            c.create_line(10,y-5,width-10,y-5,fill='#1e293b')
            c.create_text(12,y+4,anchor='w',text=('NOW · ' if row['current'] else '')+row['region']+' · '+row['server'],fill='#38bdf8' if row['current'] else '#cbd5e1',font=('Consolas',9,'bold'),width=width-24)
            c.create_text(12,y+25,anchor='w',text=row['times'],fill='#94a3b8',font=('Consolas',8))
        action='Unlock server bar to reposition' if self.ribbon.server_bar_locked else 'Lock server bar in place'
        c.create_rectangle(8,height-30,width-8,height-5,fill='#152131',outline='#334155',tags='lock')
        c.create_text(18,height-18,anchor='w',text=action,fill='#38bdf8',font=('Consolas',9,'bold'),tags='lock')
        c.tag_bind('lock','<ButtonRelease-1>',lambda event:self.toggle_lock())
        self.popup_size=(width,height)
        self.popup.geometry(f'{width}x{height}');self.popup.deiconify()
        self.popup.update_idletasks()
        self.position_popup()
        self.open=True
        self.last_transition=dict(open=True,at=time.time())
        import ctypes
        self.last_down=bool(ctypes.windll.user32.GetAsyncKeyState(1)&0x8000)
        self.root.after(80,self.dismiss_poll)

    def position_popup(self):
        width,height=self.popup_size
        x,y,w,h=self.geometry;b=self.bounds
        x=max(b['left'],min(x,b['left']+b['width']-width))
        y=y+h+4 if y+h+height+4<=b['top']+b['height'] else max(b['top'],y-height-4)
        self.place(self.popup_hwnd,x,y,width,height);self.popup_rect=(x,y,width,height)

    def toggle_lock(self):
        if input_blocked(self):return
        self.ribbon.server_bar_locked=not self.ribbon.server_bar_locked
        self.ribbon._save_preferences(dict(locked=self.ribbon.server_bar_locked))
        self.ribbon.set_editing(not self.ribbon.server_bar_locked)
        self.hide_popup()

    def dismiss_poll(self):
        if not self.open:return
        import ctypes
        from ctypes import wintypes as w
        down=bool(ctypes.windll.user32.GetAsyncKeyState(1)&0x8000)
        if down and not self.last_down:
            point=w.POINT();ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
            if not any(x<=point.x<x+width and y<=point.y<y+height for x,y,width,height in (self.geometry,self.popup_rect)):
                self.hide_popup('outside_click');return
        self.last_down=down;self.root.after(80,self.dismiss_poll)

    def follow(self,ribbon,bounds):
        self.ribbon=ribbon;self.bounds=bounds
        hit=getattr(ribbon,'region_hit',None)
        banner_active=((getattr(ribbon,'banner_state',None) or {}).get('phase','idle')!='idle')
        visible=bool(getattr(ribbon,'_visible',False) and hit and not banner_active and ribbon.state.get('connection_status')!='unavailable')
        if not visible:
            self.window.withdraw();self.hide_popup('ribbon_hidden');self.visible=False;return
        match=re.fullmatch(r'(\d+)x(\d+)([+-]\d+)([+-]\d+)',ribbon._last_geometry or '')
        if not match:return
        geometry=(int(match[3])+hit['left'],int(match[4]),hit['right']-hit['left'],ribbon.BAR_HEIGHT)
        if geometry!=self.geometry or not self.visible:
            self.geometry=geometry
            self.visible=True
            x,y,width,height=geometry
            self.window.geometry(f'{width}x{height}');self.window.deiconify()
            self.window.update_idletasks();self.place(self.hwnd,*geometry)
            if self.open:self.position_popup()
        key=(hit['label'],hit['text'],hit['color'],geometry[2:])
        if key!=getattr(self,'paint_key',None):
            self.paint_key=key;self.canvas.delete('all')
        if getattr(self,'opacity',None)!=ribbon.opacity:
            self.window.attributes('-alpha',0.01);self.opacity=ribbon.opacity
        self.visible=True


def recent_notifications(events, limit=8):
    from companion_toasts import event_style
    rows = []
    for ev in (events or []):
        if not isinstance(ev, dict):
            continue
        at = timestamp(ev.get('at'))
        if at is None:
            try:
                at = float(ev.get('at', 0))
            except (TypeError, ValueError):
                at = 0.0
        st = event_style(ev)
        time_str = datetime.fromtimestamp(at, TAIPEI).strftime('%Y-%m-%d %H:%M:%S') if at > 0 else '—'
        rows.append(dict(
            id=str(ev.get('id') or ''),
            at=at,
            time_str=time_str,
            title=str(ev.get('title') or 'Notification').strip(),
            detail=str(ev.get('detail') or '').strip(),
            url=str(ev.get('url') or '').strip(),
            badge=st['label'],
            accent=st['accent'],
            pill_bg=st['pill_bg'],
            pill_fg=st['pill_fg'],
            raw=dict(ev),
        ))
    rows.sort(key=lambda r: r['at'], reverse=True)
    return rows[:limit]


def unread_notifications_count(events, seen_ids, seen_at=0.0):
    count = 0
    for ev in (events or ()):
        if not isinstance(ev, dict):
            continue
        eid = str(ev.get('id') or '').strip()
        if eid and eid in seen_ids:
            continue
        at_val = timestamp(ev.get('at'))
        if at_val is None:
            try:
                at_val = float(ev.get('at', 0))
            except (TypeError, ValueError):
                at_val = 0.0
        if seen_at > 0 and at_val > 0 and at_val <= seen_at:
            continue
        count += 1
    return count


class NotificationHistory:
    """Non-activating historic notifications dropdown on the top server HUD."""

    def __init__(self, root, data_dir=None, owner_pid=0, on_replay=None, on_clear=None, on_read_state=None):
        import tkinter as tk
        self.root = root
        self.data_dir = data_dir
        self.owner_pid = owner_pid
        self.on_replay = on_replay
        self.on_clear = on_clear
        self.on_read_state = on_read_state
        self.visible = False
        self.open = False
        self.events = []
        self.geometry = None
        self.popup_rect = None
        self.popup_size = (640, 130)
        self.seen_ids = set()
        self.seen_at = 0.0
        self._load_seen_state()
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.title('SynthScan notifications history')
        self.window.attributes('-topmost', True)
        self.canvas = tk.Canvas(self.window, bg='#070a0f', highlightthickness=0, bd=0, cursor='hand2')
        self.canvas.pack(fill='both', expand=True)

        self.popup = tk.Toplevel(root)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.title('Historic notifications')
        self.popup.attributes('-topmost', True)
        self.content = tk.Canvas(self.popup, bg='#0b111a', highlightthickness=1, highlightbackground='#334155', bd=0)
        self.content.pack(fill='both', expand=True)

        self.window.update_idletasks()
        self.popup.update_idletasks()
        self.hwnd = RegionHistory.native_input(self.window)
        self.popup_hwnd = RegionHistory.native_input(self.popup)
        self.canvas.bind('<ButtonPress-1>', self.press)
        self.canvas.bind('<B1-Motion>', self.drag)
        self.canvas.bind('<ButtonRelease-1>', self.release)

    def _seen_state_path(self):
        if not self.data_dir:
            return None
        return Path(self.data_dir) / 'alerts_seen_state.json'

    def _load_seen_state(self):
        path = self._seen_state_path()
        if not path or not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(data, dict):
                self.seen_ids = {str(x) for x in (data.get('seen_ids') or ()) if x}
                self.seen_at = float(data.get('seen_at') or 0.0)
        except (OSError, ValueError, TypeError):
            pass

    def _save_seen_state(self):
        path = self._seen_state_path()
        if not path:
            return
        try:
            from telemetry_ipc import publish_json
            publish_json(path, dict(seen_ids=sorted(self.seen_ids)[-500:], seen_at=self.seen_at))
        except Exception:
            pass

    def unread_count(self, events=None):
        return unread_notifications_count(self.events if events is None else events, self.seen_ids, self.seen_at)

    def mark_all_read(self, events=None):
        src = self.events if events is None else events
        max_at = self.seen_at
        for ev in (src or ()):
            if not isinstance(ev, dict):
                continue
            eid = str(ev.get('id') or '').strip()
            if eid:
                self.seen_ids.add(eid)
            at_val = timestamp(ev.get('at'))
            if at_val is None:
                try:
                    at_val = float(ev.get('at', 0))
                except (TypeError, ValueError):
                    at_val = 0.0
            if at_val > max_at:
                max_at = at_val
        self.seen_at = max(self.seen_at, max_at)
        self._save_seen_state()
        if callable(self.on_read_state):
            self.on_read_state()

    def press(self, event):
        if input_blocked(self):
            self.origin = None
            return
        self.origin = (event.x_root, event.y_root)
        self.last_input = dict(kind='press', x=event.x, y=event.y, at=time.time())

    def drag(self, event):
        pass

    def release(self, event):
        origin = getattr(self, 'origin', None)
        self.origin = None
        self.last_input = dict(
            kind='release', x=event.x, y=event.y, at=time.time(),
            had_press=bool(origin), width=self.canvas.winfo_width(), height=self.canvas.winfo_height()
        )
        if origin and 0 <= event.x < self.canvas.winfo_width() and 0 <= event.y < self.canvas.winfo_height():
            self.toggle()

    def hide_popup(self, reason='explicit_close'):
        if self.open:
            self.last_transition = dict(open=False, reason=reason, at=time.time())
        self.popup.withdraw()
        self.open = False

    def _open_url(self, url):
        if not url or input_blocked(self):
            return
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
        self.hide_popup('open_url')

    def _replay_latest(self):
        if input_blocked(self):
            return
        rows = recent_notifications(self.events, limit=1)
        sample = rows[0]['raw'] if rows else dict(
            id='preview-' + str(int(time.time())),
            kind='test_notice',
            category='tagged',
            title='HUD Alert Preview · Notifications Ready',
            detail='Friend joins, tagged citizens, UEX buyer offers & kill logs slide in cleanly here.',
            at=time.time(),
        )
        self.hide_popup('replay')
        if callable(self.on_replay):
            self.on_replay(sample)

    def _clear_history(self):
        if input_blocked(self):
            return
        self.events = []
        self.seen_ids.clear()
        self.seen_at = time.time()
        self._save_seen_state()
        if callable(self.on_clear):
            self.on_clear()
        self.hide_popup('clear_history')

    def toggle(self):
        if input_blocked(self):
            return
        if self.open:
            self.hide_popup()
            return
        if not self.visible:
            return
        other = getattr(getattr(self, 'ribbon', None), 'region_history', None)
        if other and getattr(other, 'open', False):
            other.hide_popup('other_popup')

        total_saved = len(self.events or ())
        self.mark_all_read(self.events)
        rows = recent_notifications(self.events, limit=8)
        width = 640
        row_h = 62
        height = (46 + len(rows) * row_h if rows else 92) + 40
        c = self.content
        c.configure(width=width, height=height)
        c.delete('all')

        c.create_text(
            12, 14, anchor='w',
            text='ALERTS & HISTORY  ·  Polls: Friend/Tagged Joins · UEX · Kill Log',
            fill='#94a3b8', font=('Segoe UI', 9, 'bold')
        )
        summary_txt = f'Showing {len(rows)} of {total_saved} · 0 unread' if rows else '0 alerts stored'
        c.create_text(
            width - 12, 14, anchor='e',
            text=summary_txt,
            fill='#64748b', font=('Segoe UI', 8)
        )
        if not rows:
            c.create_text(
                12, 52, anchor='w',
                text='No alerts stored. Friend/tagged citizen joins, UEX messages/buyer hits & kill logs will appear here.',
                fill='#cbd5e1', font=('Segoe UI', 9), width=width - 24
            )
        for i, row in enumerate(rows):
            y = 36 + i * row_h
            c.create_line(10, y - 4, width - 10, y - 4, fill='#1e293b')
            # Category badge pill
            pill_w = 78
            c.create_rectangle(12, y + 3, 12 + pill_w, y + 22, fill=row['pill_bg'], outline=row['accent'], width=1)
            c.create_text(12 + pill_w // 2, y + 12, text=row['badge'], fill=row['pill_fg'], font=('Segoe UI', 8, 'bold'))

            # Title & Timestamp
            c.create_text(12 + pill_w + 10, y + 12, anchor='w', text=row['title'][:58], fill='#f8fafc', font=('Segoe UI', 9, 'bold'))
            c.create_text(width - 12, y + 12, anchor='e', text=row['time_str'], fill='#64748b', font=('Segoe UI', 8))

            # Detail line & optional UEX open link
            detail_w = width - 118 if row['url'] else width - 26
            c.create_text(12, y + 39, anchor='w', text=row['detail'][:130], fill='#cbd5e1', font=('Segoe UI', 8), width=detail_w)
            if row['url']:
                tag_name = f'uex_open_{i}'
                c.create_rectangle(width - 96, y + 28, width - 12, y + 48, fill='#1e293b', outline=row['accent'], tags=tag_name)
                c.create_text(width - 54, y + 38, text='OPEN UEX ↗', fill=row['accent'], font=('Segoe UI', 8, 'bold'), tags=tag_name)
                url_val = row['url']
                c.tag_bind(tag_name, '<ButtonRelease-1>', lambda e, u=url_val: self._open_url(u))

        btn_y1 = height - 33
        btn_y2 = height - 7
        half = width // 2
        replay_lbl = 'Replay latest alert on HUD (10s)' if rows else 'Preview alert card on HUD (10s)'
        c.create_rectangle(10, btn_y1, half - 5, btn_y2, fill='#152131', outline='#334155', tags='replay_btn')
        c.create_text(22, (btn_y1 + btn_y2) // 2, anchor='w', text=replay_lbl, fill='#38bdf8', font=('Segoe UI', 9, 'bold'), tags='replay_btn')
        c.tag_bind('replay_btn', '<ButtonRelease-1>', lambda e: self._replay_latest())

        c.create_rectangle(half + 5, btn_y1, width - 10, btn_y2, fill='#152131', outline='#334155', tags='clear_btn')
        c.create_text(half + 18, (btn_y1 + btn_y2) // 2, anchor='w', text='Clear notification history', fill='#94a3b8', font=('Segoe UI', 9, 'bold'), tags='clear_btn')
        c.tag_bind('clear_btn', '<ButtonRelease-1>', lambda e: self._clear_history())

        self.popup_size = (width, height)
        self.popup.geometry(f'{width}x{height}')
        self.popup.deiconify()
        self.popup.update_idletasks()
        self.position_popup()
        self.open = True
        self.last_transition = dict(open=True, at=time.time())
        import ctypes
        self.last_down = bool(ctypes.windll.user32.GetAsyncKeyState(1) & 0x8000)
        self.root.after(80, self.dismiss_poll)

    def position_popup(self):
        width, height = self.popup_size
        x, y, w, h = self.geometry
        b = self.bounds
        x = max(b['left'], min(x + w - width, b['left'] + b['width'] - width))
        y = y + h + 4 if y + h + height + 4 <= b['top'] + b['height'] else max(b['top'], y - height - 4)
        RegionHistory.place(self.popup_hwnd, x, y, width, height)
        self.popup_rect = (x, y, width, height)

    def dismiss_poll(self):
        if not self.open:
            return
        import ctypes
        from ctypes import wintypes as w
        down = bool(ctypes.windll.user32.GetAsyncKeyState(1) & 0x8000)
        if down and not self.last_down:
            point = w.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
            if not any(x <= point.x < x + width and y <= point.y < y + height for x, y, width, height in (self.geometry, self.popup_rect)):
                self.hide_popup('outside_click')
                return
        self.last_down = down
        self.root.after(80, self.dismiss_poll)

    def follow(self, ribbon, bounds):
        self.ribbon = ribbon
        self.bounds = bounds
        hit = getattr(ribbon, 'notices_hit', None)
        visible = bool(getattr(ribbon, '_visible', False) and hit and ribbon.state.get('connection_status') != 'unavailable')
        if not visible:
            self.window.withdraw()
            self.hide_popup('ribbon_hidden')
            self.visible = False
            return
        match = re.fullmatch(r'(\d+)x(\d+)([+-]\d+)([+-]\d+)', ribbon._last_geometry or '')
        if not match:
            return
        geometry = (int(match[3]) + hit['left'], int(match[4]), hit['right'] - hit['left'], ribbon.BAR_HEIGHT)
        if geometry != self.geometry or not self.visible:
            self.geometry = geometry
            self.visible = True
            x, y, width, height = geometry
            self.window.geometry(f'{width}x{height}')
            self.window.deiconify()
            self.window.update_idletasks()
            RegionHistory.place(self.hwnd, *geometry)
            if self.open:
                self.position_popup()
        key = (hit['label'], hit['text'], hit['color'], geometry[2:])
        if key != getattr(self, 'paint_key', None):
            self.paint_key = key
            self.canvas.delete('all')
        if getattr(self, 'opacity', None) != ribbon.opacity:
            self.window.attributes('-alpha', 0.01)
            self.opacity = ribbon.opacity
        self.visible = True
