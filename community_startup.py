"""Honor the installer's per-user startup choice in the current Windows session."""
from pathlib import Path
import json
import subprocess

def owns_shortcut():
    from auto_launch import shortcut_path, watcher_shortcut
    shortcut=shortcut_path()
    if not shortcut.exists():return False
    literal=lambda s:"'"+str(s).replace("'","''")+"'"
    script="[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding;$s=(New-Object -ComObject WScript.Shell).CreateShortcut("+literal(shortcut)+");[PSCustomObject]@{target=$s.TargetPath;arguments=$s.Arguments}|ConvertTo-Json -Compress"
    try:
        value=json.loads(subprocess.check_output(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],text=True,encoding='utf-8',creationflags=0x08000000,timeout=10))
        command, _ = watcher_shortcut()
        expected = subprocess.list2cmdline(command[1:])
        return Path(value.get('target','')).resolve()==Path(command[0]).resolve() and value.get('arguments','').strip()==expected
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):return False

def ensure_watcher():
    from tools.setup_launch_trigger import install_trigger, trigger_installed, trigger_needs_refresh
    if owns_shortcut():
        install_trigger()
        return
    if trigger_installed() and trigger_needs_refresh():
        install_trigger()
