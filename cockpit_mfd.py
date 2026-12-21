"""A user-opened, resizable instrument display. No capture or global input."""
import ctypes
import json
import math
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import font

from app_lifecycle import owner_alive
from installation import game_directory
from sc_telemetry import GameTelemetryClient, save_passphrase
from telemetry_ipc import read_shared_json

BG, CARD, TRACK = '#0f1013', '#172230', '#293c50'
INK, DIM, CYAN, MINT, AMBER = '#eef5fc', '#9fb5ca', '#65d8ff', '#76e2bc', '#ffc477'
PAGES = ('Flight', 'Ship', 'Pilot', 'Contracts', 'Emotes')


def rewards_for_build(game, catalog):
    try:
        if not game:
            return {}
        build = json.loads((game / 'build_manifest.id').read_text(encoding='utf8'))['Data']['BuildId']
        data = json.loads(catalog.read_text(encoding='utf8'))
        if build and build == data['build_id']:
            return data['contracts']
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return {}


def duration(seconds):
    minutes, seconds = divmod(max(0, math.ceil(seconds)), 60)
    return f'{minutes // 60:02}:{minutes % 60:02}:{seconds:02}'


def observed_contracts(directory, owner, now):
    try:
        state = read_shared_json(directory / 'session_state.json', 4 * 1024 * 1024)
        if state.get('owner_pid') == owner and state.get('game_pids') and 0 <= now - state['written_at'] <= 6:
            return state.get('questing', {}).get('observations', [])
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return []


def number(value, suffix='', decimals=0):
    if value is None or not math.isfinite(value):
        return '—'
    return f'{value:,.{decimals}f}{suffix}'


class Cockpit:
    def __init__(self, root, directory, owner, client):
        self.root, self.directory, self.owner, self.client = root, directory, owner, client
        self.page, self.pin, self.selected = 'Flight', False, None
        self.observed, self.next_read, self.last_render = [], 0, None
        self.results, self.busy = queue.Queue(), False
        self.rewards = rewards_for_build(game_directory(), Path(__file__).parent / 'data/contract_rewards.json')
        root.withdraw()
        root.configure(bg=BG)
        root.title('SynthScan — Cockpit MFD')
        self.scale = max(1, root.winfo_fpixels('1i') / 96)
        root.geometry(f'{self.px(432)}x{min(self.px(650), root.winfo_screenheight()-100)}')
        root.minsize(self.px(386), self.px(330))
        self.fonts = {}
        bar = tk.Frame(root, bg=BG, padx=self.px(12), pady=self.px(10))
        bar.pack(fill='x')
        tk.Label(bar, text='SYNTHSCAN   /   MFD', fg=CYAN, bg=BG, font=self.face(14, True)).pack(side='left')
        self.pin_btn = self.button(bar, 'Pin', self.toggle_pin)
        self.pin_btn.pack(side='right')
        self.setup_btn = self.button(bar, 'Connect', lambda: self.switch('Setup'))
        self.setup_btn.pack(side='right', padx=5)
        tabs = tk.Frame(root, bg=BG)
        tabs.pack(fill='x', padx=self.px(10))
        self.tabs = {}
        for idx, name in enumerate(PAGES):
            button = self.button(tabs, name, lambda n=name: self.switch(n))
            button.grid(row=0, column=idx, sticky='ew', padx=2)
            tabs.columnconfigure(idx, weight=1)
            self.tabs[name] = button
        self.footer = tk.Label(root, text='', anchor='w', bg=BG, fg=DIM, font=self.face(13))
        self.footer.pack(side='bottom', fill='x', padx=self.px(16), pady=self.px(9))
        self.controls = tk.Frame(root, bg=BG)
        self.canvas = tk.Canvas(root, bg=BG, bd=0, highlightthickness=0, takefocus=True)
        self.thumb = tk.Frame(self.canvas, bg=TRACK, width=self.px(3))
        self.canvas.configure(yscrollcommand=self.update_scroll)
        root.bind('<MouseWheel>', lambda e: self.scroll(-int(e.delta / 120) * 3))
        root.bind('<Down>', lambda e: self.scroll(1))
        root.bind('<Up>', lambda e: self.scroll(-1))
        root.bind('<Escape>', lambda e: self.close())
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.switch('Flight')
        root.update_idletasks()
        if sys.platform == 'win32':
            hwnd = int(root.wm_frame(), 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20,
                                                       ctypes.byref(ctypes.c_int(1)), 4)
        root.deiconify()
        self.tick()

    def px(self, value):
        return round(value * self.scale)

    def face(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            self.fonts[key] = font.Font(self.root, family='Bahnschrift' if bold else 'Segoe UI',
                                        size=-self.px(size), weight='bold' if bold else 'normal')
        return self.fonts[key]

    def button(self, parent, text, command):
        return tk.Button(parent, text=text, command=command, bg=CARD, fg=INK, bd=0,
                         activebackground=TRACK, activeforeground=CYAN, relief='flat',
                         highlightthickness=1, highlightbackground=BG, highlightcolor=CYAN,
                         font=self.face(14), padx=self.px(7), pady=self.px(5), cursor='hand2')

    def toggle_pin(self):
        self.pin = not self.pin
        self.root.attributes('-topmost', self.pin)
        self.pin_btn.configure(text='Unpin' if self.pin else 'Pin', fg=MINT if self.pin else INK)

    def update_scroll(self, top, bottom):
        top, bottom = float(top), float(bottom)
        if bottom - top >= .999:
            self.thumb.place_forget()
        else:
            self.thumb.place(relx=1, rely=top, relheight=bottom-top, anchor='ne')

    def scroll(self, amount):
        if self.page != 'Emotes':
            self.canvas.yview_scroll(amount, 'units')

    def close(self):
        self.client.stop()
        self.root.destroy()

    def switch(self, page):
        self.last_render, self.page, self.selected = None, page, None
        for name, button in self.tabs.items():
            button.configure(bg=TRACK if name == page else CARD, fg=CYAN if name == page else DIM)
        for child in self.controls.winfo_children():
            child.destroy()
        self.controls.pack_forget()
        self.canvas.pack_forget()
        self.canvas.yview_moveto(0)
        if page in ('Setup', 'Contracts', 'Emotes'):
            self.controls.pack(fill='both' if page == 'Emotes' else 'x', expand=page == 'Emotes',
                               padx=self.px(14), pady=(self.px(10), 0))
        if page != 'Emotes':
            self.canvas.pack(expand=True, fill='both', padx=self.px(12), pady=(self.px(10), 0))
        if page == 'Setup':
            self.entry = tk.Entry(self.controls, bg=CARD, fg=INK, show='•', insertbackground=CYAN,
                                  relief='flat', font=self.face(16), width=12)
            self.button(self.controls, 'Save & connect', self.save).pack(side='right', padx=(6, 0))
            self.entry.pack(expand=True, fill='both')
            self.entry.focus_set()
            self.entry.bind('<Return>', lambda e: self.save())
            self.setup_note = ''
        elif page == 'Contracts':
            self.button(self.controls, 'Tracked', lambda: self.pick(None)).pack(side='left')
            self.next_btn = self.button(self.controls, 'Observed', self.next_contract)
            self.next_btn.pack(side='right')
        elif page == 'Emotes':
            self.button(self.controls, 'Load available emotes', lambda: self.request(None)).pack(fill='x')
            self.note = tk.Label(self.controls, text='Requires Game Telemetry Actions.', bg=BG,
                                 fg=DIM, font=self.face(13), pady=self.px(6))
            self.note.pack()
            self.button(self.controls, 'Perform selected emote', self.perform).pack(side='bottom', fill='x')
            self.listbox = tk.Listbox(self.controls, bg=CARD, fg=INK, font=self.face(17), bd=0,
                                      highlightthickness=0, selectbackground=TRACK, selectforeground=CYAN,
                                      activestyle='none', exportselection=False, height=3)
            self.listbox.pack(fill='both', expand=True, pady=(0, self.px(8)))
            self.emotes = []

    def save(self):
        phrase = self.entry.get().strip()
        if not phrase or len(phrase) > 256 or not phrase.isascii() or not phrase.isprintable():
            self.setup_note = 'Enter the passphrase from the game.'
            self.last_render = None
            return
        try:
            save_passphrase(self.directory, phrase)
        except OSError:
            self.setup_note = 'Could not write to your local profile.'
            self.last_render = None
            return
        self.entry.delete(0, 'end')
        self.client.stop()
        self.client = GameTelemetryClient(self.directory)
        self.client.start()
        self.switch('Flight')

    def perform(self):
        selection = self.listbox.curselection()
        if selection:
            self.request(self.emotes[selection[0]])
        else:
            self.note.configure(text='Select an emote first.')

    def request(self, name):
        if self.busy:
            return
        if not self.client.snapshot().get('connected'):
            self.note.configure(text='Connect to Star Citizen first.')
            return
        self.busy = True
        self.note.configure(text='Waiting for Star Citizen…')
        client = self.client

        def send():
            try:
                result = client.emotes(name)
            except Exception:
                result = 'Unavailable. Check Game Telemetry Actions.'
            self.results.put((client, result))
        threading.Thread(target=send, daemon=True).start()

    def pick(self, key):
        self.selected = key
        self.canvas.yview_moveto(0)

    def next_contract(self):
        keys = [item['id'] for item in self.observed]
        if keys:
            self.pick(keys[(keys.index(self.selected) + 1) % len(keys)] if self.selected in keys else keys[0])

    def tick(self):
        now = time.time()
        if now >= self.next_read:
            if self.owner and not owner_alive(self.owner):
                self.close()
                return
            self.observed = observed_contracts(self.directory, self.owner, now) if self.page == 'Contracts' else []
            self.next_read = now + 1
        if not self.results.empty():
            client, result = self.results.get_nowait()
            self.busy = False
            if self.page == 'Emotes' and client is self.client:
                if isinstance(result, list):
                    self.emotes = result
                    self.listbox.delete(0, 'end')
                    for name in result:
                        self.listbox.insert('end', name.removeprefix('emote_').replace('_', ' ').title())
                    result = f'{len(result)} emotes available' if result else 'No emotes reported by the game.'
                self.note.configure(text=result)
        snap = self.client.snapshot(now)
        status = snap.get('status')
        live = snap.get('connected')
        self.setup_btn.configure(text='Setup' if live else 'Connect')
        message = {'auth_error': 'Passphrase rejected', 'no_passphrase': 'Passphrase required',
                   'unavailable': 'Telemetry runtime missing', 'error': 'Telemetry read failed',
                   'connected': 'Stream paused'}.get(status, 'Waiting for Star Citizen')
        self.footer.configure(text='●   LOCAL TELEMETRY     /     LIVE' if live else '○   ' + message,
                              fg=MINT if live else AMBER)
        c = self.canvas
        if self.page != 'Emotes' and c.winfo_width() > 20:
            key = (c.winfo_width(), c.winfo_height(), self.page, live, snap.get('vehicle'),
                   snap.get('contract'), snap.get('vitals'), snap.get('heart_rate'), snap.get('role'),
                   snap.get('location'), snap.get('player_name'), self.selected, self.observed, int(now))
            if key != self.last_render:
                self.last_render = key
                self.render(snap, now)
        self.root.after(125, self.tick)

    def render(self, snap, now):
        c, p = self.canvas, self.px
        c.delete('all')
        width = c.winfo_width()
        y = 0

        def panel(title, subtitle='', color=CYAN):
            nonlocal y
            start = y
            y += p(12)
            for value, size, ink in ((title, 21, INK), (subtitle, 14, color)):
                if not value:
                    continue
                item = c.create_text(p(14), y, text=value, anchor='nw', font=self.face(size, size > 16),
                                     width=width - p(30), fill=ink)
                y = c.bbox(item)[3] + p(5)
            r, end = p(10), y + p(7)
            bg = c.create_polygon(r, start, width, start, width, start+r, width, end-r, width, end,
                                  width-r, end, r, end, 0, end, 0, end-r, 0, start+r, 0, start,
                                  fill=CARD, smooth=True)
            c.tag_lower(bg)
            c.create_rectangle(0, start+p(12), p(3), y-p(5), fill=color, outline='')
            y += p(15)

        def row(label, value, level=None, color=CYAN):
            nonlocal y
            c.create_text(p(12), y+p(16), text=label, fill=DIM, anchor='w', font=self.face(15))
            c.create_text(width-p(12), y+p(16), text=value, fill=INK, anchor='e', font=self.face(17, True))
            y += p(33)
            if level is not None and math.isfinite(level):
                c.create_rectangle(p(12), y, width-p(12), y+p(5), fill=TRACK, outline='')
                if level > 0:
                    c.create_rectangle(p(12), y, p(12)+(width-p(24))*min(1, level), y+p(5), fill=color, outline='')
                y += p(12)

        def meter(label, value):
            row(label, number(value * 100, '%') if value is not None else '—', value,
                AMBER if value is not None and value < .2 else CYAN)

        v = snap.get('vehicle', {})
        if self.page == 'Setup':
            panel('Game Telemetry Passphrase', self.setup_note or 'Saved on this PC with Windows account protection.', AMBER)
            panel('Star Citizen options', 'Open Comms, FOIP, VR & Head Tracking. Choose Local Only and enable Game Telemetry. Enter the displayed passphrase above.')
            panel('Optional controls', 'Enable Game Telemetry Actions only to use emotes. Each press sends one request.')
        elif self.page == 'Contracts':
            self.next_btn.configure(text=f'Cycle observed  ·  {len(self.observed)}',
                                    state='normal' if self.observed else 'disabled')
            observed = next((m for m in self.observed if m['id'] == self.selected), None)
            if observed is None:
                self.selected = None
            mission = observed or snap.get('contract')
            if not mission:
                panel('No tracked contract', 'Track a contract in game with telemetry connected. Cycle observed to review other accepts when available.')
            else:
                label = 'Observed   /   Status may have changed' if observed else 'Tracked   /   ' + (mission.get('giver') or 'Star Citizen')
                fallback = 'Contract ' + observed['id'][:8] if observed else 'Tracked contract'
                panel(mission.get('title') or fallback, label, AMBER if observed else CYAN)
                if mission.get('objective'):
                    panel('Objective', mission['objective'], INK)
                if mission.get('total'):
                    done, total = mission['completed'], mission['total']
                    row('Visible objectives', f'{done} / {total}', done / total, MINT)
                if mission.get('ends_at_unix_ms'):
                    row('Time left', duration(mission['ends_at_unix_ms'] / 1000 - now))
                estimate = self.rewards.get(mission.get('definition_id', '').lower())
                if estimate:
                    lines = []
                    if 'base_uec' in estimate:
                        lines.append(f"{estimate['base_uec']:,} aUEC base")
                    elif estimate.get('calculated'):
                        lines.append('Payout calculated in game')
                    for faction, scope, amount in estimate.get('rep', []):
                        lines.append(f'{faction}   {amount:+,} rep  ·  {scope.replace("_", " ")}')
                    if lines:
                        panel('Configured rewards', '\n'.join(lines), MINT)
                    if estimate.get('pool'):
                        panel('Possible blueprints', '  ·  '.join(estimate.get('blueprints', [])) or 'Pool contents unresolved')
                else:
                    panel('Rewards unavailable', 'No matching definition for this build.', DIM)
        elif not snap.get('connected'):
            panel('Connect your cockpit', 'Open Connect to set up the local telemetry stream.')
            panel('Already paired?', 'Keep Star Citizen running and enable Game Telemetry. This display reconnects automatically.', DIM)
        elif self.page == 'Pilot':
            panel(snap.get('player_name') or 'Waiting for pilot', snap.get('location', ''))
            for key in ('health', 'oxygen', 'hunger', 'thirst', 'body_temperature'):
                gauge = snap.get('vitals', {}).get(key, {})
                value, maximum = gauge.get('current'), gauge.get('maximum')
                row(key.replace('_', ' ').title(), number(value, '', 1) + (' / ' + number(maximum) if maximum else ''),
                    value/maximum if maximum else None, MINT)
            row('Heart rate', number(snap.get('heart_rate'), ' bpm'))
        elif not v:
            panel('Waiting for vehicle', 'Take a seat at the controls. Pilot vitals and contracts are also available on foot.')
        else:
            panel(v['name'] or 'Vehicle', '   /   '.join(filter(None, [snap.get('role'), v.get('mode'), v.get('quantum')])))
            if self.page == 'Flight':
                row('Speed', number(v.get('speed'), ' m/s'))
                row('Heading', number(v.get('heading'), '°'))
                row('Altitude', number(v.get('altitude'), ' m'))
                row('Vertical speed', number(v.get('vertical_speed'), ' m/s', 1))
                row('G-force', number(v.get('g_force'), ' g', 1))
                meter('Hydrogen', v.get('hydrogen'))
                meter('Quantum fuel', v.get('quantum_fuel'))
                meter('Boost reserves', v.get('boost'))
                if v.get('destination'):
                    eta = duration(v['eta_seconds']) if 'eta_seconds' in v else ''
                    panel(v['destination'], 'ETA   ' + eta if eta else 'Quantum destination')
                    meter('Spool', v.get('spool'))
                    meter('Calibration', v.get('calibration'))
            else:
                if v.get('alerts'):
                    panel('Ship warnings', '   /   '.join(v['alerts']), AMBER)
                meter('Hull', v.get('health'))
                meter('Shields', v.get('shields'))
                faces = v.get('faces', [])
                labels = ('Bubble',) if len(faces) == 1 else ('Front', 'Back', 'Left', 'Right')
                for label, value in zip(labels, faces):
                    meter(label, value)
                row('Landing gear', v.get('gear') or '—')
                row('VTOL', v.get('vtol') or '—')
                if v.get('power'):
                    panel('Power systems', '  ·  '.join(key.replace('_', ' ').title() + (' on' if on else ' off')
                                                         for key, on in v['power'].items()), DIM)
        height = c.winfo_height()
        c.configure(scrollregion=(0, 0, width, max(height, y)), yscrollincrement=p(12))



if __name__ == '__main__':
    directory = Path(sys.argv[1])
    client = GameTelemetryClient(directory)
    client.start()
    root = tk.Tk()
    Cockpit(root, directory, int(sys.argv[2]), client)
    root.mainloop()
