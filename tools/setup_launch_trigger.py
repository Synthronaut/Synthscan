"""Zero-background Windows launch trigger for SynthScan (Event ID 4688).

Registers the SynthScanGameTrigger Scheduled Task so Windows itself launches
SynthScan only when RSI Launcher or Star Citizen starts, with no 24/7 polling
watcher running in the background.
"""
import argparse
import ctypes
from ctypes import wintypes as w
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.sax.saxutils as xml_escape

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app_lifecycle import helper_command, send_signal
from installation import INSTALL_ROOT, PROFILE, RELEASE, game_directory
from refinery_orders import atomic_json

TASK_NAME = 'SynthScanGameTrigger'
PROCESS_CREATION_SUBCATEGORY_GUID = '{0CCE922B-69AE-11D9-BED3-505054503030}'
AUTO_LAUNCH_MODES = {'launcher', 'game', 'off'}


def _canonical_exe(path: Path) -> Path | None:
    try:
        candidate = Path(path)
        if candidate.is_file():
            return candidate.resolve(strict=True)
    except OSError:
        pass
    return None


def discover_rsi_launcher() -> list[Path]:
    candidates: list[Path] = []
    if os.name == 'nt':
        import winreg
        roots = [
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'),
            (winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
        ]
        for hive, subkey in roots:
            try:
                with winreg.OpenKey(hive, subkey) as root:
                    index = 0
                    while True:
                        try:
                            name = winreg.EnumKey(root, index)
                            index += 1
                        except OSError:
                            break
                        try:
                            with winreg.OpenKey(root, name) as item:
                                display, _ = winreg.QueryValueEx(item, 'DisplayName')
                                if 'rsi launcher' not in str(display).casefold():
                                    continue
                                for value_name in ('InstallLocation', 'DisplayIcon'):
                                    try:
                                        raw, _ = winreg.QueryValueEx(item, value_name)
                                    except OSError:
                                        continue
                                    text = str(raw).strip().strip('"').split(',')[0]
                                    if not text:
                                        continue
                                    p = Path(text)
                                    candidates.append(p if p.suffix.casefold() == '.exe' else p / 'RSI Launcher.exe')
                        except OSError:
                            continue
            except OSError:
                continue
    for env_var, rel in (
        ('ProgramFiles', r'Roberts Space Industries\RSI Launcher\RSI Launcher.exe'),
        ('ProgramFiles(x86)', r'Roberts Space Industries\RSI Launcher\RSI Launcher.exe'),
        ('LOCALAPPDATA', r'Programs\RSI Launcher\RSI Launcher.exe'),
    ):
        base = os.environ.get(env_var)
        if base:
            candidates.append(Path(base) / rel)

    seen: set[str] = set()
    found: list[Path] = []
    for candidate in candidates:
        resolved = _canonical_exe(candidate)
        if not resolved:
            continue
        norm = os.path.normcase(str(resolved))
        if norm not in seen:
            seen.add(norm)
            found.append(resolved)
    return found


def discover_game_executables(profile: Path = PROFILE) -> list[Path]:
    from synthstrings_guard import channels
    game_dirs: list[Path] = []
    for ch in channels(profile):
        game_dirs.append(Path(ch))
    try:
        game_dirs.append(game_directory(True))
    except (OSError, ValueError):
        pass

    seen: set[str] = set()
    found: list[Path] = []
    for game_dir in game_dirs:
        for exe in (game_dir / 'Bin64' / 'StarCitizen.exe',):
            resolved = _canonical_exe(exe)
            if not resolved:
                continue
            norm = os.path.normcase(str(resolved))
            if norm not in seen:
                seen.add(norm)
                found.append(resolved)
    return found


def discover_trigger_targets(profile: Path = PROFILE, mode: str = 'launcher') -> list[Path]:
    if mode not in AUTO_LAUNCH_MODES - {'off'}:
        return []
    seen: set[str] = set()
    targets: list[Path] = []
    paths = discover_rsi_launcher() if mode == 'launcher' else discover_game_executables(profile)
    for path in paths:
        norm = os.path.normcase(str(path))
        if norm not in seen:
            seen.add(norm)
            targets.append(path)
    return targets


def trigger_command() -> tuple[Path, list[str], Path]:
    if RELEASE:
        return INSTALL_ROOT / 'SynthScan.exe', ['--watch-active'], INSTALL_ROOT
    native_exe = ROOT / 'dist' / 'native' / 'SynthScan.exe'
    if native_exe.is_file():
        return native_exe, ['--watch-active'], ROOT
    cmd = helper_command('native_control.py', '--watch-active')
    return Path(cmd[0]), cmd[1:], ROOT


def build_event_subscription(target_exes: list[Path]) -> str:
    if not target_exes:
        raise ValueError('No Star Citizen or RSI Launcher executables were found for the launch trigger.')
    clauses = []
    for exe in target_exes:
        escaped_path = str(exe).replace("'", "&apos;")
        clauses.append(f"Data='{escaped_path}'")
    or_expr = ' or '.join(clauses)
    query = f"*[System[(EventID=4688)]] and *[EventData[Data[@Name='NewProcessName'] and ({or_expr})]]"
    return (
        '<QueryList>'
        '<Query Id="0" Path="Security">'
        f'<Select Path="Security">{query}</Select>'
        '</Query>'
        '</QueryList>'
    )


def build_trigger_task_xml(
    executable: Path,
    arguments: list[str],
    cwd: Path,
    user_account: str,
    target_exes: list[Path],
) -> str:
    cmd = xml_escape.escape(str(executable))
    args = xml_escape.escape(subprocess.list2cmdline(arguments))
    workdir = xml_escape.escape(str(cwd))
    user = xml_escape.escape(user_account)
    subscription = xml_escape.escape(build_event_subscription(target_exes))
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Triggers>
    <EventTrigger>
      <Enabled>true</Enabled>
      <Subscription>{subscription}</Subscription>
    </EventTrigger>
  </Triggers>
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
      <WorkingDirectory>{workdir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def trigger_installed() -> bool:
    if os.name != 'nt':
        return False
    try:
        res = subprocess.run(
            ['schtasks', '/Query', '/TN', TASK_NAME],
            capture_output=True, text=True, timeout=3,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def trigger_xml() -> str:
    if os.name != 'nt':
        return ''
    try:
        res = subprocess.run(
            ['schtasks', '/Query', '/TN', TASK_NAME, '/XML'],
            capture_output=True, text=True, timeout=3,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        return res.stdout if res.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def trigger_needs_refresh(profile: Path = PROFILE, mode: str | None = None) -> bool:
    if not trigger_installed():
        return False
    if mode is None:
        try:
            mode = json.loads((Path(profile) / 'auto_launch_mode.json').read_text(encoding='utf-8')).get('mode', 'launcher')
        except (OSError, ValueError, AttributeError):
            mode = 'launcher'
    if mode not in AUTO_LAUNCH_MODES - {'off'}:
        return True
    xml = trigger_xml()
    if not xml:
        return True
    executable, _, _ = trigger_command()
    if str(executable).casefold() not in xml.casefold():
        return True
    expected = discover_trigger_targets(profile, mode)
    all_targets = [*discover_rsi_launcher(), *discover_game_executables(profile)]
    for target in expected:
        if str(target).casefold() not in xml.casefold():
            return True
    expected_names = {os.path.normcase(str(target)) for target in expected}
    if any(os.path.normcase(str(target)) not in expected_names and str(target).casefold() in xml.casefold() for target in all_targets):
        return True
    return False


def _run_elevated_sync(args: list[str]) -> None:
    if os.name != 'nt':
        raise OSError('Windows Scheduled Task triggers require Windows')

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ('cbSize', w.DWORD),
            ('fMask', w.ULONG),
            ('hwnd', w.HWND),
            ('lpVerb', w.LPCWSTR),
            ('lpFile', w.LPCWSTR),
            ('lpParameters', w.LPCWSTR),
            ('lpDirectory', w.LPCWSTR),
            ('nShow', ctypes.c_int),
            ('hInstApp', w.HINSTANCE),
            ('lpIDList', ctypes.c_void_p),
            ('lpClass', w.LPCWSTR),
            ('hkeyClass', w.HKEY),
            ('dwHotKey', w.DWORD),
            ('hIconOrMonitor', w.HANDLE),
            ('hProcess', w.HANDLE),
        ]

    executable, *cmd_args = helper_command('tools/setup_launch_trigger.py', *args)
    parameters = subprocess.list2cmdline(cmd_args)
    shell32 = ctypes.WinDLL('shell32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = w.BOOL
    kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel32.WaitForSingleObject.restype = w.DWORD
    kernel32.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    kernel32.GetExitCodeProcess.restype = w.BOOL
    kernel32.CloseHandle.argtypes = [w.HANDLE]

    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = 'runas'
    info.lpFile = str(executable)
    info.lpParameters = parameters
    info.lpDirectory = str(ROOT)
    info.nShow = 0
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        raise PermissionError('Windows permission was not granted to configure the zero-background launch trigger.')
    try:
        if info.hProcess:
            kernel32.WaitForSingleObject(info.hProcess, 30000)
            code = w.DWORD(1)
            kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
            if code.value != 0:
                raise RuntimeError(f'Launch trigger configuration failed (exit code {code.value}).')
    finally:
        if info.hProcess:
            kernel32.CloseHandle(info.hProcess)


def _apply_install_elevated(user_account: str, profile: Path = PROFILE, mode: str = 'launcher') -> None:
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise PermissionError('Administrator approval is required to register the launch trigger.')
    if mode not in AUTO_LAUNCH_MODES - {'off'}:
        raise ValueError(f'Unsupported automatic launch mode: {mode}')
    targets = discover_trigger_targets(profile, mode)
    if not targets:
        raise ValueError('No matching RSI Launcher or Star Citizen executable was found for this launch choice.')
    audit = subprocess.run(
        ['auditpol', '/set', f'/subcategory:{PROCESS_CREATION_SUBCATEGORY_GUID}', '/success:enable'],
        capture_output=True, text=True, timeout=15,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    if audit.returncode != 0:
        raise RuntimeError(audit.stderr.strip() or audit.stdout.strip() or 'Failed to enable Process Creation auditing.')
    executable, arguments, cwd = trigger_command()
    xml_path = profile / 'launch_trigger_task.xml'
    profile.mkdir(parents=True, exist_ok=True)
    xml_path.write_text(build_trigger_task_xml(executable, arguments, cwd, user_account, targets), encoding='utf-16')
    try:
        res = subprocess.run(
            ['schtasks', '/Create', '/TN', TASK_NAME, '/XML', str(xml_path), '/F'],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or res.stdout.strip() or 'Failed to register launch trigger task.')
    finally:
        xml_path.unlink(missing_ok=True)


def _apply_uninstall_elevated() -> None:
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise PermissionError('Administrator approval is required to remove the launch trigger.')
    subprocess.run(
        ['schtasks', '/Delete', '/TN', TASK_NAME, '/F'],
        capture_output=True, text=True, timeout=15,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )


def _remove_legacy_startup_watcher() -> None:
    from auto_launch import shortcut_path
    from app_lifecycle import instance_running
    shortcut_path().unlink(missing_ok=True)
    send_signal('watcher-stop')
    send_signal('watcher-active-stop')
    deadline = time.monotonic() + 3
    while (instance_running('watcher') or instance_running('watcher-active')) and time.monotonic() < deadline:
        time.sleep(0.05)


def install_trigger(profile: Path = PROFILE, mode: str | None = None) -> None:
    _remove_legacy_startup_watcher()
    if mode is None:
        try:
            mode = json.loads((Path(profile) / 'auto_launch_mode.json').read_text(encoding='utf-8')).get('mode', 'launcher')
        except (OSError, ValueError, AttributeError):
            mode = 'launcher'
    if mode not in AUTO_LAUNCH_MODES - {'off'}:
        raise ValueError(f'Unsupported automatic launch mode: {mode}')
    user_acct = f"{os.environ.get('USERDOMAIN', '')}\\{getpass.getuser()}".lstrip('\\')
    if ctypes.windll.shell32.IsUserAnAdmin():
        _apply_install_elevated(user_acct, profile, mode)
    else:
        _run_elevated_sync(['--install', '--user', user_acct, '--profile', str(profile), '--mode', mode])
    atomic_json(Path(profile) / 'watcher_status.json', dict(at=time.time(), running=False, trigger_installed=True, error=''))


def uninstall_trigger(profile: Path = PROFILE) -> None:
    _remove_legacy_startup_watcher()
    send_signal('watcher-active-stop')
    if trigger_installed():
        if ctypes.windll.shell32.IsUserAnAdmin():
            _apply_uninstall_elevated()
        else:
            _run_elevated_sync(['--uninstall', '--profile', str(profile)])
    atomic_json(Path(profile) / 'watcher_status.json', dict(at=time.time(), running=False, trigger_installed=False, error=''))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--install', action='store_true')
    group.add_argument('--uninstall', action='store_true')
    parser.add_argument('--user', default=f"{os.environ.get('USERDOMAIN', '')}\\{getpass.getuser()}".lstrip('\\'))
    parser.add_argument('--profile', type=Path, default=PROFILE)
    parser.add_argument('--mode', choices=('launcher', 'game'), default='launcher')
    args = parser.parse_args()
    try:
        if args.install:
            _apply_install_elevated(args.user, args.profile, args.mode)
        else:
            _apply_uninstall_elevated()
    except Exception as exc:
        atomic_json(Path(args.profile) / 'control_status.json', {
            'at': time.time(),
            'ok': False,
            'error': str(exc),
        })
        raise SystemExit(1)


if __name__ == '__main__':
    main()
