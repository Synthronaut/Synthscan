"""Compact passive overlay shown only on Star Citizen's Main Menu.

Displays online friends' server region, shard #, and PU/Menu activity along with
party count, active spawn anchor, and live aUEC wallet — then withdraws cleanly as
soon as the player enters a Persistent Universe shard.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w
import tkinter as tk


def _set_passive_clickthrough(win: tk.Toplevel) -> None:
    try:
        user = ctypes.windll.user32
        user.GetParent.argtypes = [w.HWND]
        user.GetParent.restype = w.HWND
        user.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
        user.GetWindowLongW.restype = ctypes.c_long
        user.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_long]
        hwnd = user.GetParent(win.winfo_id()) or win.winfo_id()
        style = user.GetWindowLongW(hwnd, -20) | 0x80000 | 0x80 | 0x08000000 | 0x20
        user.SetWindowLongW(hwnd, -20, style)
    except OSError:
        pass


class MainMenuOverlay:
    """Floating Main Menu panel showing friends' servers, spawn anchor, party, and wallet."""

    def __init__(self, master: tk.Misc) -> None:
        self.master = master
        self.visible = False
        self._last_key: tuple | None = None
        self._last_geom = ''
        self._last_pos: tuple[int, int, int, int] | None = None
        self._cached_menu: dict | None = None
        self.win = tk.Toplevel(master)
        self.win.withdraw()
        self.win.title('SynthScan Main Menu Feed')
        self.win.overrideredirect(True)
        self.win.wm_attributes('-topmost', True)
        self.win.wm_attributes('-alpha', 0.88)
        self.win.configure(bg='#070a0f')
        self.canvas = tk.Canvas(self.win, bg='#070a0f', highlightthickness=0, bd=0)
        self.canvas.pack(fill='both', expand=True)
        self.win.update_idletasks()
        _set_passive_clickthrough(self.win)

    def close(self) -> None:
        try:
            self.win.destroy()
        except Exception:
            pass

    def update(self, ribbon_state: dict, bounds: dict | None, *, enabled: bool = True) -> None:
        conn = str(ribbon_state.get('connection_status') or '')
        if conn == 'unavailable' and self.visible and self._cached_menu is not None:
            return
        menu = ribbon_state.get('menu_status') or {}
        should_show = bool(enabled and bounds and conn == 'main_menu' and isinstance(menu, dict))
        if not should_show:
            if self.visible:
                self.visible = False
                self._last_key = None
                self._last_pos = None
                self._cached_menu = None
                try:
                    self.win.withdraw()
                except Exception:
                    pass
            return

        if menu.get('verified'):
            self._cached_menu = dict(menu)
        elif self._cached_menu is not None:
            menu = self._cached_menu

        friends = list(menu.get('online_friends') or ())
        party_n = int(menu.get('party_count') or 0)
        auec = menu.get('auec')
        home_lbl = str(menu.get('home_label') or '')
        spawn_lbl = str(menu.get('spawn_label') or '')

        display_friends = friends[:8]
        extra = max(0, len(friends) - len(display_friends))
        render_key = (
            bounds.get('left'),
            bounds.get('top'),
            bounds.get('width'),
            auec,
            party_n,
            home_lbl,
            spawn_lbl,
            extra,
            bool(menu.get('verified')),
            tuple(
                (
                    f.get('handle'),
                    f.get('region_short'),
                    f.get('shard_num'),
                    f.get('shard_name'),
                    f.get('activity_label'),
                    f.get('region_color'),
                )
                for f in display_friends
            ),
        )
        was_visible = self.visible
        if not self.visible:
            self.visible = True
            self.win.deiconify()
            self.win.lift()
            _set_passive_clickthrough(self.win)

        if render_key == self._last_key and was_visible:
            return
        self._last_key = render_key

        width = min(380, max(320, int(bounds['width'] * 0.24)))
        row_h = 22
        spawn_lines = 1 if (home_lbl or spawn_lbl) else 0
        friends_rows = max(1, len(display_friends))
        extra_h = 18 if extra > 0 else 0
        height = 46 + (spawn_lines * 24) + 22 + (friends_rows * row_h) + extra_h + 12

        left = int(bounds['left']) + 22
        top = int(bounds['top']) + 42
        geom = f'{width}x{height}'
        if geom != self._last_geom:
            self._last_geom = geom
            self.win.geometry(geom)
            self.canvas.configure(width=width, height=height)
        pos_tuple = (left, top, width, height)
        if pos_tuple != self._last_pos or not was_visible:
            self._last_pos = pos_tuple
            try:
                user = ctypes.windll.user32
                hwnd = user.GetParent(self.win.winfo_id()) or self.win.winfo_id()
                user.SetWindowPos(hwnd, -1, left, top, width, height, 0x0010 | 0x0004)
                _set_passive_clickthrough(self.win)
            except OSError:
                pass

        c = self.canvas
        c.delete('all')
        ch = 7
        c.create_polygon(
            [ch, 0, width - 1, 0, width - 1, height - 1 - ch, width - 1 - ch, height - 1, 0, height - 1, 0, ch],
            fill='#080c12',
            outline='#1e293b',
            width=1,
        )
        # Subtle top cyan accent line
        c.create_line(ch + 4, 1, min(140, width - 20), 1, fill='#62ccff', width=2)

        # Header + Wallet + Party pill
        c.create_text(12, 16, text='MAIN MENU · LIVE VERSE FEED', anchor='w', fill='#62ccff', font=('Segoe UI', 9, 'bold'))
        right_x = width - 12
        if auec is not None:
            wallet_txt = f'{int(auec):,} aUEC'
            c.create_text(right_x, 16, text=wallet_txt, anchor='e', fill='#76d9a3', font=('Consolas', 9, 'bold'))
            right_x -= len(wallet_txt) * 7 + 12
        if party_n > 0:
            c.create_text(right_x, 16, text=f'PARTY {party_n}', anchor='e', fill='#cbd5e1', font=('Consolas', 8, 'bold'))

        y = 32
        c.create_line(12, y, width - 12, y, fill='#172030', width=1)
        y += 10

        if home_lbl or spawn_lbl:
            spawn_summary = f'Home: {home_lbl or "Unset"}'
            if spawn_lbl and spawn_lbl != home_lbl:
                spawn_summary += f'  ·  Spawn: {spawn_lbl}'
            elif spawn_lbl:
                spawn_summary = f'Spawn & Home: {spawn_lbl}'
            c.create_text(12, y + 6, text=spawn_summary[:52], anchor='w', fill='#e2e8f0', font=('Segoe UI', 8, 'bold'))
            y += 24

        c.create_text(
            12,
            y + 6,
            text=f'ONLINE FRIENDS ({len(friends)})',
            anchor='w',
            fill='#94a3b8',
            font=('Consolas', 8, 'bold'),
        )
        y += 20

        if not display_friends:
            msg = 'No friends online right now' if menu.get('verified') else 'Waiting for signed-in friends list…'
            c.create_text(14, y + 6, text=msg, anchor='w', fill='#64748b', font=('Segoe UI', 9))
        else:
            for f in display_friends:
                handle = str(f.get('handle') or '')
                reg_s = str(f.get('region_short') or '')
                sh_num = str(f.get('shard_num') or '')
                sh_name = str(f.get('shard_name') or '')
                act = str(f.get('activity_label') or 'Online')
                reg_col = str(f.get('region_color') or '#cbd5e1')

                if reg_s and sh_num:
                    shard_badge = f'{reg_s} #{sh_num}'
                elif reg_s:
                    shard_badge = reg_s
                elif sh_num:
                    shard_badge = f'#{sh_num}'
                else:
                    shard_badge = '--'
                if sh_name:
                    shard_badge += f' [{sh_name[:10]}]'

                act_col = '#76d9a3' if f.get('activity_state') == 'persistent_universe' else '#94a3b8'
                c.create_text(14, y + 8, text=handle[:20], anchor='w', fill='#e5edf3', font=('Segoe UI', 9, 'bold'))
                c.create_text(width - 78, y + 8, text=shard_badge, anchor='e', fill=reg_col, font=('Consolas', 8, 'bold'))
                c.create_text(width - 12, y + 8, text=act, anchor='e', fill=act_col, font=('Segoe UI', 8, 'bold'))
                y += row_h

            if extra > 0:
                c.create_text(14, y + 4, text=f'+ {extra} more online in Citizens tab', anchor='w', fill='#64748b', font=('Segoe UI', 8))
