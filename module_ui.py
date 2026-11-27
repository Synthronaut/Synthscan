"""Simple two-option install mode switcher. Installs only signed release packages."""
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

from feature_modules import DEFAULTS, NON_OCR_DEFAULTS, NOTICES, installed, resolve, modular
from installation import ROOT, PROFILE, INSTALL_ROOT


def start_agent():
    from app_updates import prepare_agent
    agent=prepare_agent(ROOT,PROFILE)
    subprocess.Popen([str(agent/'runtime/pythonw.exe'),'-I','-B',str(agent/'update_agent.py'),
        '--root',str(INSTALL_ROOT),'--current',str(ROOT),'--profile',str(PROFILE)],cwd=agent,
        creationflags=0x08000000|0x01000000,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def main(first_run=False):
    from app_lifecycle import SingleInstance
    lock=SingleInstance('module-manager')
    if not lock.acquired:return
    window=tk.Tk()
    from branding import window_icon
    window_icon(window)
    window.title('SynthScan — Install mode')
    from setup_viewport import size
    size(window,760,540)
    style=ttk.Style(window);style.theme_use('clam');window.configure(bg='#0f1013')
    style.configure('.',background='#0f1013',foreground='#e8eef5',font=('Segoe UI',10))
    style.configure('Card.TFrame',background='#161b24')
    style.configure('TButton',background='#243448',padding=(14,8));style.map('TButton',background=[('active','#344c66')])
    style.configure('TRadiobutton',background='#161b24',padding=(4,5));style.map('TRadiobutton',background=[('active','#1f2836')])
    outer=ttk.Frame(window,padding=24);outer.pack(fill='both',expand=True)
    ttk.Label(outer,text='Choose your SynthScan setup',font=('Bahnschrift',20,'bold')).pack(anchor='w')
    ttk.Label(outer,text='Both options include the full SynthScan app and keep your saved records in AppData.',wraplength=680).pack(anchor='w',pady=(6,16))

    current=set(DEFAULTS) if first_run else installed()
    if first_run:
        from app_updates import load
        saved=load(PROFILE/'module_selection.json')
        if saved.get('schema')==1:current=set(resolve(saved.get('modules',[])))
    mode_var=tk.StringVar(value='complete' if 'mining_recognition' in current else 'standard')

    def add_mode_card(mode_id, title, desc, notice=None):
        card=tk.Frame(outer,bg='#161b24',highlightbackground='#2a394d',highlightthickness=1,padx=16,pady=14)
        card.pack(fill='x',pady=(0,12))
        rb=ttk.Radiobutton(card,text=title,value=mode_id,variable=mode_var)
        rb.pack(anchor='w')
        lbl=tk.Label(card,text=desc,bg='#161b24',fg='#adbed0',justify='left',wraplength=650,font=('Segoe UI',10))
        lbl.pack(anchor='w',padx=(24,0),pady=(4,0))
        for w in (card,lbl):
            w.bind('<Button-1>',lambda _e,m=mode_id:mode_var.set(m))
        if notice:
            nl=tk.Label(card,text=notice,bg='#161b24',fg='#f6b95e',justify='left',wraplength=650,font=('Segoe UI',9))
            nl.pack(anchor='w',padx=(24,0),pady=(6,0))
            nl.bind('<Button-1>',lambda _e,m=mode_id:mode_var.set(m))

    add_mode_card(
        'complete',
        'Complete SynthScan (Includes Local Mining OCR)  [SCREEN READING]',
        'Installs everything in SynthScan — HUDs, Citizens, SynthStrings, Blueprints, Missions, Hangars, Mining Tools, Piracy, Daylight, Patch Prep — plus local Live Mining Recognition.',
        NOTICES['screen_reading'],
    )
    add_mode_card(
        'standard',
        'Standard SynthScan (No OCR / Screen-Free)',
        'Installs everything in SynthScan with zero OCR engines, ONNX models, or window capture components.',
    )

    status=ttk.Label(outer,text='Changing mode uses signed release packages and keeps your player records.',wraplength=680,foreground='#adbed0');status.pack(fill='x',pady=10)
    controls=ttk.Frame(outer);controls.pack(fill='x')
    messages=queue.Queue();busy=False
    def finish():
        if not busy:window.destroy()
    window.protocol('WM_DELETE_WINDOW',finish)
    def apply():
        nonlocal busy
        if busy:return
        if not modular():
            status.config(text='This development/legacy build is not a modular installation. Install the unified installer to switch modes. No files were changed.');return
        selected=resolve(DEFAULTS if mode_var.get()=='complete' else NON_OCR_DEFAULTS)
        busy=True;button.state(['disabled']);status.config(text='Checking signed release catalog…')
        def work():
            try:
                from module_distribution import prepare
                result=prepare(ROOT,PROFILE,selected,progress=lambda text:messages.put(('progress',text)))
                messages.put(('done',result))
            except Exception as error:messages.put(('error',str(error)))
        threading.Thread(target=work,daemon=True,name='feature-downloads').start()
    button=ttk.Button(controls,text='Apply selected mode',command=apply);button.pack(side='left')
    ttk.Button(controls,text='Close',command=finish).pack(side='right')
    def poll():
        nonlocal busy
        try:
            while True:
                kind,value=messages.get_nowait()
                if kind=='progress':status.config(text=value)
                elif kind=='error':
                    busy=False;button.state(['!disabled']);status.config(text='Unable to apply selection: '+value+' Your current app and records were kept.')
                else:
                    busy=False;button.state(['!disabled']);status.config(text=value['detail'])
                    if value['status']=='staged':
                        start_agent()
                        if first_run:window.destroy();return
        except queue.Empty:pass
        window.after(150,poll)
    try:poll();window.mainloop()
    finally:lock.close()


if __name__=='__main__':main('--first-run' in sys.argv)
