"""Guided first run and in-app setup/reputation status for the installed app."""
from branding import window_icon
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import json
import os
if '--profile-dir' in sys.argv:
    profile_index=sys.argv.index('--profile-dir')
    if profile_index+1>=len(sys.argv):raise ValueError('Missing local profile directory')
    os.environ['SYNTHSCAN_DATA_DIR']=str(Path(sys.argv[profile_index+1]).resolve())
import queue
import subprocess
import threading
import traceback
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
from installation import ROOT,PROFILE,game_directory,valid_game
from setup_status import ready,reputation_view,error_message,read


def selected_game(folder):
    folder=Path(folder)
    for path in [folder,folder/'LIVE',folder/'StarCitizen/LIVE',folder/'PTU',folder.parent]:
        if valid_game(path):return path.resolve()
    return None


class SetupWindow:
    def __init__(self,window,status_only=False):
        window_icon(window)
        self.window=window;self.busy=False;self.messages=queue.Queue();self.status_only=status_only;self.initial=not ready()
        window.title('SynthScan — Setup & reputation')
        from setup_viewport import size,panel
        size(window,820,750)
        style=ttk.Style(window);style.theme_use('clam')
        window.configure(bg='#101820')
        style.configure('.',background='#101820',foreground='#e5edf3',font=('Segoe UI',10))
        style.configure('TButton',background='#243947',padding=(12,7));style.map('TButton',background=[('active','#345569')])
        style.configure('Header.TLabel',font=('Segoe UI',21,'bold'));style.configure('Sub.TLabel',foreground='#9eb3c3')
        style.configure('TProgressbar',background='#69cbbd',troughcolor='#243947',bordercolor='#243947',lightcolor='#69cbbd',darkcolor='#69cbbd')
        outer=panel(window,padding=28)
        ttk.Label(outer,text='SynthScan',style='Header.TLabel').pack(anchor='w')
        ttk.Label(outer,text='Your HUD, game library and reputation — set up for this PC.',style='Sub.TLabel').pack(anchor='w',pady=(4,18))
        self.title=ttk.Label(outer,text='Finding Star Citizen…',font=('Segoe UI',13,'bold'),wraplength=630);self.title.pack(anchor='w')
        self.detail=ttk.Label(outer,text='',wraplength=630,justify='left');self.detail.pack(anchor='w',pady=(8,12))
        self.bar=ttk.Progressbar(outer,mode='indeterminate');self.bar.pack(fill='x',pady=(0,12))
        self.game=ttk.Label(outer,text='',style='Sub.TLabel',wraplength=630);self.game.pack(anchor='w')
        from game_text_lifecycle import enabled
        try:strings=enabled(game_directory(True),PROFILE)
        except (OSError,ValueError):strings=True
        self.strings=tk.BooleanVar(value=strings)
        from feature_modules import enabled
        self.strings_available=enabled('synthstrings')
        from installation import ISOLATED_TEST
        if ISOLATED_TEST:
            self.strings_available=False
            self.strings.set(False)
            ttk.Label(outer,text='ISOLATED TEST — separate empty profile. Changes to game text and game permissions are disabled.',style='Sub.TLabel',wraplength=630).pack(anchor='w',pady=(0,10))
        if not enabled('synthstrings'):self.strings.set(False)
        self.strings_choice=ttk.Checkbutton(outer,text='Enable SynthStrings — reputation and blueprint labels in game',variable=self.strings)
        self.strings_choice.pack(anchor='w',pady=(12,4))
        if not self.strings_available:self.strings_choice.state(['disabled'])
        ttk.Label(outer,text='Optional: updates only Data/Localization/english/global.ini and the language setting in user.cfg. Recovery copies stay in AppData. Uncheck for HUD and library only.',style='Sub.TLabel',wraplength=680).pack(anchor='w')
        from telemetry_ipc import read_shared_json
        try:privacy=read_shared_json(PROFILE/'capture_privacy.json') or {}
        except (OSError,ValueError):privacy={}
        account_feature=any(enabled(name) for name in ('synthstrings','missions','people'))
        self.account=tk.BooleanVar(value=bool(privacy.get('account_access',account_feature)))
        if account_feature:
            ttk.Checkbutton(outer,text='Allow selected features to read my signed-in game account',variable=self.account).pack(anchor='w',pady=(12,3))
            ttk.Label(outer,text='For your reputation, contracts, wallet and Citizens. Uses the local game session directly with CIG; no password or token is sent to SynthScan. You can turn this off in Privacy.',style='Sub.TLabel',wraplength=700).pack(anchor='w')
        controls=ttk.Frame(outer);controls.pack(fill='x',pady=(15,12))
        self.retry=ttk.Button(controls,text='Retry setup',command=self.start);self.retry.pack(side='left',padx=(0,8))
        self.browse=ttk.Button(controls,text='Choose game folder',command=self.choose);self.browse.pack(side='left',padx=(0,8))
        self.allow=ttk.Button(controls,text='Allow game-text access',command=self.permission);self.allow.pack(side='left')
        bottom=ttk.Frame(outer);bottom.pack(fill='x',pady=(8,0))
        self.open=ttk.Button(bottom,text='Open SynthScan',command=self.open_app);self.open.pack(side='left',padx=(0,8))
        self.repair=ttk.Button(bottom,text='Repair setup',command=lambda:self.start(force=True));self.repair.pack(side='left')
        ttk.Button(bottom,text='Data updates',command=self.open_updates).pack(side='left',padx=(8,0))
        ttk.Button(outer,text='Remove SynthStrings…',command=self.remove_strings).pack(anchor='w',pady=(8,0))
        self.restore_access=ttk.Button(outer,text='Restore text permissions…',command=self.restore_permissions)
        ttk.Button(bottom,text='Close',command=self.close).pack(side='right')
        ttk.Label(outer,text='Your player records stay on this Windows account. Setup never asks for your password.',style='Sub.TLabel',wraplength=630).pack(anchor='w',pady=(18,0))
        self.allow.pack_forget();self.retry.pack_forget()
        window.protocol('WM_DELETE_WINDOW',self.close)
        from app_lifecycle import Signal
        self.show=Signal('setup-show')
        self.stop=Signal('setup-stop')
        window.after(100,self.poll)
        if status_only and ready():self.finished()
        else:
            self.title.config(text='Choose your setup')
            self.detail.config(text='Keep SynthStrings checked for in-game labels, or uncheck it for a HUD-only installation. Then choose Set up SynthScan.')
            self.retry.config(text='Set up SynthScan');self.retry.pack(side='left',before=self.browse,padx=(0,8))
            if not status_only and not ISOLATED_TEST and '--repair' not in sys.argv:
                try:
                    game_directory(True)
                    self.title.config(text='Setting up SynthScan automatically…')
                    self.detail.config(text='Detected Star Citizen automatically. Preparing local catalogs and SynthStrings now; SynthScan will open when ready.')
                    window.after(150,self.start)
                except (OSError,ValueError):
                    pass

    def remove_strings(self):
        if self.busy:return
        from game_text_lifecycle import Manager,INI,MARKERS,archive_legacy_artifacts
        try:
            manager=Manager(game_directory(True),PROFILE);state=manager.read();path=manager.target(INI)
            legacy=any(entry.get('legacy') for entry in state.get('files',{}).values()) or (not state.get('files') and path.exists() and any(mark in path.read_bytes() for mark in MARKERS))
            explanation='Disable SynthStrings and restore its recorded changes? Your HUD, library and player records stay available. Restart the game afterward.'
            if legacy:explanation+='\n\nThis older installation has no clean original baseline. Its marked localization file will be archived in AppData and removed from the game. Any custom edits inside that file remain in the archive; unrelated files and settings are preserved.'
            if not messagebox.askyesno('Remove SynthStrings',explanation,parent=self.window):return
            result=manager.restore(archive_legacy=legacy)
            if legacy:archive_legacy_artifacts(manager.game,PROFILE)
            self.strings.set(False)
            config=PROFILE/'region_config.txt';lines=config.read_text(encoding='utf-8').splitlines() if config.exists() else []
            config.write_text('\n'.join([v for v in lines if not v.startswith('gametexts=')]+['gametexts=0'])+'\n',encoding='utf-8')
            setup=read(PROFILE/'setup_result.json');setup.update(strings_enabled=False,strings_installed=False,cleanup=result)
            (PROFILE/'setup_result.json').write_text(json.dumps(setup),encoding='utf-8')
            if result['permissions_pending']:self.restore_access.pack(anchor='w',pady=(8,0))
            self.detail.config(text='SynthStrings disabled. Restart the game. '+('Some externally edited files or permissions need review; recovery details are in AppData.' if result['conflicts'] or result['permissions_pending'] else 'Recorded changes were restored; player data was kept.'))
        except (OSError,ValueError) as error:self.detail.config(text='Removal needs attention: '+str(error))

    def restore_permissions(self):
        if self.busy:return
        try:
            from game_text_access import request
            request(restore=True)
            self.detail.config(text='Approve Windows permission restoration. Any permissions edited outside SynthScan will be preserved.')
        except (OSError,ValueError):self.detail.config(text='Windows did not allow restoration. Recovery details remain in AppData.')

    def open_updates(self):
        if self.busy:return
        from app_lifecycle import helper_command
        subprocess.Popen(helper_command('data_update_ui.py'),
            cwd=ROOT,creationflags=0x08000000)
        # Release guided setup's mutex so the unattended reference refresh can
        # run while the separate update-status window remains open.
        self.window.destroy()

    def close(self):
        if self.busy:
            self.detail.config(text='Setup is still working safely in the background. You can reopen Setup & reputation from SynthScan.');self.window.withdraw()
        else:self.window.destroy()

    def choose(self):
        if self.busy:return
        picked=filedialog.askdirectory(parent=self.window,title='Choose Star Citizen LIVE, PTU, or the folder containing them')
        if not picked:return
        game=selected_game(picked)
        if not game:
            self.title.config(text='That folder does not contain Star Citizen')
            self.detail.config(text='Choose the LIVE or PTU folder, or its parent folder. If the game is not installed, finish installing it in RSI Launcher first.')
            return
        os.environ['SYNTHSCAN_GAME_DIR']=str(game)
        self.start()

    def start(self,force=False):
        if self.busy:return
        try:game=game_directory(True)
        except FileNotFoundError:
            self.title.config(text='Let’s find your game')
            self.detail.config(text='Open RSI Launcher and finish installing or updating Star Citizen, then choose Retry setup. You can also choose its folder yourself.')
            self.retry.pack(side='left',before=self.browse,padx=(0,8));return
        os.environ['SYNTHSCAN_GAME_DIR']=str(game);self.game.config(text='Game: '+str(game))
        from telemetry_ipc import read_shared_json,publish_json
        try:privacy=read_shared_json(PROFILE/'capture_privacy.json') or {}
        except (OSError,ValueError):privacy={}
        privacy={**dict(schema=1,paused=False,pause_unfocused=True),**privacy,'account_access':self.account.get()}
        if not publish_json(PROFILE/'capture_privacy.json',privacy):
            self.detail.config(text='Could not save your account-access choice. Your previous setting was kept.');return
        self.busy=True;self.retry.pack_forget();self.allow.pack_forget();self.bar.configure(mode='indeterminate',value=0);self.bar.start(12)
        strings=self.strings.get();self.strings_choice.state(['disabled'])
        self.title.config(text='Preparing SynthScan for this PC')
        self.detail.config(text='First setup reads your game files. This can take several minutes; you only need to do this after installation or a game patch.')
        def work():
            try:
                from community_setup import prepare
                note=prepare(lambda text:self.messages.put(('progress',text)),force=force,strings=strings)
                self.messages.put(('done',note))
            except Exception as error:
                (PROFILE/'setup_error.log').write_text(traceback.format_exc(),encoding='utf-8')
                self.messages.put(('error',(error_message(error),isinstance(error,PermissionError))))
        threading.Thread(target=work,daemon=False).start()

    def permission(self):
        try:
            from game_text_access import request
            request()
            self.detail.config(text='Approve the Windows prompt, wait for it to finish, then choose Retry setup. Access is granted only to game text files, not game executables.')
            self.retry.pack(side='left',before=self.browse,padx=(0,8))
        except (OSError,ValueError,AttributeError):self.detail.config(text='Windows did not allow the permission request. Your files have not been replaced. You can retry when ready.')

    def open_app(self):
        if self.busy:return
        if not ready():self.start();return
        from native_control import launch
        launch()
        self.window.withdraw()

    def finished(self):
        self.strings_choice.state(['!disabled'] if self.strings_available else ['disabled'])
        self.busy=False;self.bar.stop();self.bar.configure(mode='determinate',value=100);self.title.config(text='Your HUD and library are ready')
        self.detail.config(text='Enter Star Citizen normally. Your own reputation syncs automatically; this window will tell you when the numbers are ready.')
        if self.initial:
            from community_startup import ensure_watcher
            ensure_watcher()
            from native_control import launch
            launch('--autostart' in sys.argv)
            self.initial=False

    def poll(self):
        if self.stop.wait(0) and not self.busy:self.window.destroy();return
        if self.show.wait(0):self.window.deiconify();self.window.lift()
        try:
            while True:
                kind,value=self.messages.get_nowait()
                if kind=='progress':self.detail.config(text=value)
                elif kind=='error':
                    self.strings_choice.state(['!disabled'] if self.strings_available else ['disabled'])
                    self.busy=False;self.bar.stop();self.title.config(text='One step needs attention');self.detail.config(text=value[0])
                    self.retry.pack(side='left',before=self.browse,padx=(0,8))
                    if value[1]:self.allow.pack(side='left')
                elif kind=='done':self.finished()
        except queue.Empty:pass
        if not self.busy and ready():
            status=reputation_view();self.title.config(text=status['title']);self.detail.config(text=status['detail'])
            install=read(PROFILE/'installation.json');self.game.config(text='Game: '+install.get('game_dir','Detected automatically'))
        self.window.after(750,self.poll)


def main():
    PROFILE.mkdir(parents=True,exist_ok=True)
    from app_lifecycle import instance_running
    if instance_running('updating') and not any(flag in sys.argv for flag in ('--recover-update','--update-health','--uninstall')):return
    if '--recover-update' in sys.argv:
        from installation import INSTALL_ROOT
        from app_lifecycle import instance_running
        if instance_running('updating'):return
        from app_updates import recover,write
        try:recover(INSTALL_ROOT,PROFILE)
        except Exception as error:
            write(PROFILE/'app_update_status.json',dict(status='recovery_failed',detail=str(error)))
            return
        subprocess.Popen([str(INSTALL_ROOT/'SynthScan.exe'),'--autostart'],cwd=INSTALL_ROOT,creationflags=0x08000000)
        return
    if '--install-trigger' in sys.argv:
        from tools.setup_launch_trigger import install_trigger
        install_trigger(PROFILE)
        return
    if '--uninstall-trigger' in sys.argv:
        from tools.setup_launch_trigger import uninstall_trigger
        uninstall_trigger(PROFILE)
        return
    if '--uninstall' in sys.argv:
        from community_uninstall import cleanup
        cleanup();return
    if '--watch' in sys.argv or '--watch-active' in sys.argv:
        from native_control import watch
        watch(active_only=True)
        return
    from feature_modules import modular
    if modular() and not read(ROOT/'release.json').get('selection_configured'):
        from module_ui import main as choose_modules
        choose_modules(first_run=True);return
    if '--status' not in sys.argv and '--repair' not in sys.argv and ready():
        from community_startup import ensure_watcher
        ensure_watcher()
        from native_control import launch
        launch('--autostart' in sys.argv);return
    from app_lifecycle import SingleInstance,send_signal
    lock=SingleInstance('setup')
    if not lock.acquired:send_signal('setup-show');return
    window=tk.Tk();ui=SetupWindow(window,'--status' in sys.argv)
    if '--repair' in sys.argv:window.after(250,lambda:ui.start(force=True))
    try:window.mainloop()
    finally:ui.show.close();ui.stop.close();lock.close()


if __name__=='__main__':main()
