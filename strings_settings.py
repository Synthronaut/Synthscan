"""Direct SynthStrings controls opened from Home; no tray navigation required."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import threading
import tkinter as tk
from tkinter import ttk

from installation import PROFILE, game_directory
from game_text_lifecycle import Manager, INI, apply_native, atomic, enabled, load
from synthstrings_guard import check_once, current_pids, record, view


def refresh_synthstrings(game, profile=PROFILE, native=None, cancel=None):
    """Enable SynthStrings if needed and rebuild global.ini for the installed patch."""
    manager = Manager(game, profile)
    state = manager.read()
    if state and state.get('phase') == 'conflict':
        state['phase'] = 'active'
        state['conflicts'] = []
        manager.store(state)
    manager.set_enabled(True)
    config = Path(profile) / 'region_config.txt'
    before = config.read_text(encoding='utf-8-sig') if config.exists() else ''
    after = '\n'.join([line for line in before.splitlines() if not line.startswith('gametexts=')] + ['gametexts=1']) + '\n'
    if after != before:
        atomic(config, after.encode('utf-8'))
    result = apply_native(game, '-', profile, native, cancel)
    if result.get('error'):
        raise ValueError(result['note'])
    return result


# Backward-compatible alias for any callers/tests using replace_pack.
def replace_pack(game, profile=PROFILE, native=None, expected=None, cancel=None):
    return refresh_synthstrings(game, profile, native, cancel)


def toggle_synthstrings(game, enable, profile=PROFILE, native=None, cancel=None):
    manager = Manager(game, profile)
    if enable:
        return refresh_synthstrings(game, profile, native, cancel)
    manager.restore()
    record(manager, 'disabled', 'SynthStrings is off', 'Turn SynthStrings on whenever you want blueprint and mining labels.')
    return dict(written=False, enabled=False)


class StringsWindow:
    def __init__(self, window, native=None):
        from branding import window_icon
        from app_lifecycle import Signal
        self.window = window
        self.native = native
        self.future = None
        self.stop = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='strings-settings')
        self.show = Signal('strings-settings-show')
        window_icon(window)
        window.title('SynthScan — Text settings')
        window.geometry('780x720')
        window.minsize(680, 580)
        window.configure(bg='#0f1013')
        style = ttk.Style(window)
        style.theme_use('clam')
        style.configure('.', background='#0f1013', foreground='#e5edf3', font=('Segoe UI', 10))
        style.configure('TButton', background='#243947', foreground='#e5edf3', padding=(14, 8))
        outer = ttk.Frame(window, padding=24)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='SynthStrings · In-game text', font=('Segoe UI', 20, 'bold')).pack(anchor='w')
        self.patch = ttk.Label(outer, font=('Segoe UI', 11, 'bold'), foreground='#62ccff')
        self.patch.pack(anchor='w', pady=(6, 0))
        self.title = ttk.Label(outer, font=('Segoe UI', 13, 'bold'), wraplength=700)
        self.title.pack(anchor='w', pady=(14, 4))
        self.detail = ttk.Label(outer, wraplength=700, justify='left')
        self.detail.pack(anchor='w')
        self.report_lbl = ttk.Label(outer, wraplength=700, justify='left', foreground='#95a0ad')
        self.report_lbl.pack(anchor='w', pady=(8, 0))
        ttk.Label(
            outer,
            text='SynthScan automatically updates global.ini when Star Citizen patches, keeping new game strings intact while adding blueprint tags, ownership markers, and compact mining/harvestable labels.',
            wraplength=700,
            justify='left',
            foreground='#95a0ad',
        ).pack(anchor='w', pady=(10, 12))
        actions = ttk.Frame(outer)
        actions.pack(fill='x')
        self.refresh_btn = ttk.Button(actions, text='Refresh SynthStrings', command=self.refresh_now)
        self.refresh_btn.pack(side='left')
        self.toggle_btn = ttk.Button(actions, text='Turn off SynthStrings', command=self.toggle_enabled)
        self.toggle_btn.pack(side='left', padx=8)
        self.allow = ttk.Button(outer, text='Allow game-text access', command=self.permission)
        self.allow.pack(anchor='w', pady=(10, 0))
        self.allow.pack_forget()

        # Custom Main Menu Persistent Universe card text section
        from custom_menu_texts import MENU_KEY_SPECS, load_custom_menu_texts
        sep = ttk.Frame(outer, height=2)
        sep.pack(fill='x', pady=(16, 12))
        ttk.Label(outer, text='Main Menu · Persistent Universe Button Text', font=('Segoe UI', 12, 'bold'), foreground='#62ccff').pack(anchor='w')
        ttk.Label(
            outer,
            text='Customize text shown on the Main Menu Persistent Universe hover card (leave blank for CIG defaults). Supports {patch}, {home}, and {spawn}.',
            wraplength=700,
            justify='left',
            foreground='#95a0ad',
        ).pack(anchor='w', pady=(2, 8))
        saved_menu = load_custom_menu_texts(PROFILE)
        self.menu_vars: dict[str, tk.StringVar] = {}
        form = ttk.Frame(outer)
        form.pack(fill='x')
        for row_idx, (key, lbl, default_txt, _limit) in enumerate(MENU_KEY_SPECS):
            ttk.Label(form, text=lbl, foreground='#cbd5e1').grid(row=row_idx * 2, column=0, sticky='w', pady=(4, 1))
            var = tk.StringVar(value=saved_menu.get(key, ''))
            self.menu_vars[key] = var
            ent = tk.Entry(
                form, textvariable=var, bg='#181a1f', fg='#eef2f7', insertbackground='#62ccff',
                relief='flat', highlightthickness=1, highlightbackground='#2c313c', highlightcolor='#62ccff',
                font=('Segoe UI', 10),
            )
            ent.grid(row=row_idx * 2 + 1, column=0, sticky='ew', ipady=4, pady=(0, 4))
            ttk.Label(form, text=f'Default: {default_txt[:85]}{"…" if len(default_txt) > 85 else ""}', foreground='#64748b', font=('Segoe UI', 8)).grid(row=row_idx * 2, column=1, sticky='e', padx=(12, 0))
        form.columnconfigure(0, weight=1)
        menu_btns = ttk.Frame(outer)
        menu_btns.pack(fill='x', pady=(8, 0))
        self.save_menu_btn = ttk.Button(menu_btns, text='Save & Apply Menu Text', command=self.save_menu_texts)
        self.save_menu_btn.pack(side='left')
        ttk.Button(menu_btns, text='Reset to CIG Defaults', command=self.reset_menu_texts).pack(side='left', padx=8)

        ttk.Button(outer, text='Close', command=self.close).pack(anchor='e', pady=(14, 0))
        self.is_enabled = True
        self.refresh()
        window.protocol('WM_DELETE_WINDOW', self.close)
        window.after(250, self.poll)

    def refresh(self):
        result = view(PROFILE, current_pids())
        self.patch.config(text=result.get('patch_label', 'Star Citizen · patch number unavailable'))
        self.title.config(text=result.get('status_label', 'SynthStrings'))
        self.detail.config(text=result.get('summary', 'Click Refresh SynthStrings to sync in-game text for this patch.'))
        self.is_enabled = result.get('state') != 'disabled'
        try:
            game = game_directory(False)
            if game.is_dir():
                self.is_enabled = enabled(game, PROFILE)
                mgr = Manager(game, PROFILE)
                rep = load(mgr.folder / 'heal_report.json')
                if rep:
                    diff = rep.get('diff', {})
                    extra = f" · +{diff.get('added_count', 0)} new / {diff.get('changed_keys', 0)} updated patch keys" if (diff.get('added_count') or diff.get('changed_keys')) else ''
                    self.report_lbl.config(
                        text=f"Last sync: {rep.get('keys', 0):,} game strings · {rep.get('title_marked', 0)} blueprint missions · {rep.get('mining_labels_applied', 0)} mining labels{extra}."
                    )
                else:
                    self.report_lbl.config(text='')
        except Exception:
            self.report_lbl.config(text='')
        self.toggle_btn.config(text='Turn off SynthStrings' if self.is_enabled else 'Turn on SynthStrings')

    def start(self, action, message='Updating SynthStrings for this patch…'):
        if self.future:
            return
        self.refresh_btn.state(['disabled'])
        self.toggle_btn.state(['disabled'])
        self.save_menu_btn.state(['disabled'])
        self.title.config(text=message)
        self.detail.config(text='Extracting current game text and syncing blueprints and mining labels. A restart notice appears only if Star Citizen is currently running.')
        self.future = self.pool.submit(action)

    def refresh_now(self):
        try:
            game = game_directory(True)
            self.start(lambda: refresh_synthstrings(game, PROFILE, self.native, self.stop))
        except (OSError, ValueError) as error:
            self.detail.config(text=str(error))

    def toggle_enabled(self):
        try:
            game = game_directory(True)
            target_enable = not self.is_enabled
            msg = 'Updating SynthStrings for this patch…' if target_enable else 'Turning off SynthStrings…'
            self.start(lambda: toggle_synthstrings(game, target_enable, PROFILE, self.native, self.stop), msg)
        except (OSError, ValueError) as error:
            self.detail.config(text=str(error))

    def permission(self):
        from game_text_access import request
        try:
            request()
            self.detail.config(text='After approving Windows access, click Refresh SynthStrings again.')
        except (OSError, ValueError) as error:
            self.detail.config(text=str(error))

    def save_menu_texts(self):
        from custom_menu_texts import save_custom_menu_texts
        try:
            entries = {k: v.get() for k, v in self.menu_vars.items()}
            save_custom_menu_texts(PROFILE, entries)
            self.refresh_now()
        except (OSError, ValueError) as error:
            self.detail.config(text=str(error))

    def reset_menu_texts(self):
        from custom_menu_texts import save_custom_menu_texts
        for var in self.menu_vars.values():
            var.set('')
        try:
            save_custom_menu_texts(PROFILE, {})
            self.refresh_now()
        except (OSError, ValueError) as error:
            self.detail.config(text=str(error))

    def poll(self):
        if self.show.wait(0):
            self.window.deiconify()
            self.window.lift()
        if self.future and self.future.done():
            try:
                self.future.result()
                self.refresh()
            except Exception as error:
                self.title.config(text='Could not update SynthStrings')
                self.detail.config(text=str(error))
                if isinstance(error, PermissionError) or 'access' in str(error).lower():
                    self.allow.pack(anchor='w', pady=(14, 0))
            self.future = None
            self.refresh_btn.state(['!disabled'])
            self.toggle_btn.state(['!disabled'])
            self.save_menu_btn.state(['!disabled'])
        self.window.after(250, self.poll)

    def close(self):
        self.stop.set()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.window.destroy()


def main():
    global PROFILE
    parser = argparse.ArgumentParser()
    parser.add_argument('--native', type=Path)
    parser.add_argument('--profile', type=Path, default=PROFILE)
    args = parser.parse_args()
    PROFILE = args.profile
    import installation
    installation.PROFILE = PROFILE
    os.environ['SYNTHSCAN_DATA_DIR'] = str(PROFILE)
    from app_lifecycle import SingleInstance, send_signal
    lock = SingleInstance('strings-settings')
    if not lock.acquired:
        send_signal('strings-settings-show')
        return
    window = tk.Tk()
    ui = StringsWindow(window, args.native)
    try:
        window.mainloop()
    finally:
        ui.show.close()
        lock.close()


if __name__ == '__main__':
    main()
