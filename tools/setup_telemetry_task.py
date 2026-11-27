"""One-time sanctioned Windows setup for automatic FPS & network RTT telemetry.

Must be invoked elevated via UAC. Registers the SynthScanTelemetryHelper
Scheduled Task (RunLevel HIGHEST) so future SynthScan launches can start
PresentMon + passive UDP ping/pong without repeated UAC prompts, and adds the
launching user to Windows' built-in 'Performance Log Users' group.
"""
import argparse
import ctypes
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.sax.saxutils as xml_escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from installation import PROFILE
from refinery_orders import atomic_json

TASK_NAME = 'SynthScanTelemetryHelper'


def build_task_xml(pythonw: Path, script: Path, user_account: str) -> str:
    cmd = xml_escape.escape(str(pythonw))
    args = xml_escape.escape(f'"{script}" --seconds 0')
    cwd = xml_escape.escape(str(ROOT))
    user = xml_escape.escape(user_account)
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>false</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{cmd}</Command>
      <Arguments>{args}</Arguments>
      <WorkingDirectory>{cwd}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def run(user_account: str, owner: int = 0):
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise PermissionError('Administrator approval is required for one-time telemetry setup.')
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    if not pythonw.is_file():
        pythonw = Path(sys.executable)
    script = ROOT / 'tools' / 'live_network_probe.py'
    xml_path = PROFILE / 'telemetry_task.xml'
    PROFILE.mkdir(parents=True, exist_ok=True)
    xml_path.write_text(build_task_xml(pythonw, script, user_account), encoding='utf-16')
    try:
        res = subprocess.run(
            ['schtasks', '/Create', '/TN', TASK_NAME, '/XML', str(xml_path), '/F'],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or res.stdout.strip() or 'Failed to register scheduled task.')
    finally:
        xml_path.unlink(missing_ok=True)

    # Best-effort add to Performance Log Users for unelevated ETW access
    username = user_account.split('\\')[-1]
    subprocess.run(
        ['net', 'localgroup', 'Performance Log Users', username, '/add'],
        capture_output=True, text=True, timeout=10,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )

    # Start immediately via the newly registered task (or direct fallback)
    started = subprocess.run(
        ['schtasks', '/Run', '/TN', TASK_NAME],
        capture_output=True, text=True, timeout=10,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    atomic_json(PROFILE / 'control_status.json', {
        'at': __import__('time').time(),
        'ok': True,
        'auto_telemetry': True,
        'task_started': started.returncode == 0,
        'message': 'Automatic FPS & Network RTT telemetry enabled.',
    })


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user', default=f"{os.environ.get('USERDOMAIN', '')}\\{getpass.getuser()}".lstrip('\\'))
    parser.add_argument('--owner', type=int, default=0)
    args = parser.parse_args()
    try:
        run(args.user, args.owner)
    except Exception as exc:
        atomic_json(PROFILE / 'control_status.json', {
            'at': __import__('time').time(),
            'ok': False,
            'error': str(exc),
        })
        raise SystemExit(1)
