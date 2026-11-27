"""Star Citizen crash detector, Windows fault correlation, and plain-language explainer.

Read-only inspection of Star Citizen's crash dump metadata (crashes/game.log,
crashes/build.info), recent logbackups tails, live unexpected process exits,
and Windows Application event log entries when an unexpected exit occurs.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from telemetry_ipc import publish_json


CLEAN_EXIT_MARKERS = (
    'SystemQuit',
    'FastShutdown',
    'CSystem::Quit',
    'RequestQuitLobby',
    'CGame::Shutdown',
)


def _parse_iso(ts: str) -> float | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (ValueError, TypeError):
        return None


def parse_build_info(text: str) -> dict:
    info = {}
    for key, field in (
        ('Version', 'version'),
        ('Build Changelist', 'changelist'),
        ('Crash Digest', 'digest'),
        ('Initial Crash Owner', 'crash_owner'),
        ('Initial Crash Team', 'crash_team'),
    ):
        m = re.search(rf'^{re.escape(key)}:\s*(.+)$', text, re.M)
        if m:
            info[field] = m.group(1).strip()
    for tag, field in (
        ('up', 'uptime'),
        ('GFX-GPU', 'gpu_name'),
        ('GFX-API', 'renderer'),
        ('GFX-API-Version', 'api_version'),
        ('GFX-Driver-Version', 'driver_version'),
        ('game-mode', 'game_mode'),
    ):
        m = re.search(rf'<{re.escape(tag)}>(.*?)</>', text)
        if m:
            info[field] = m.group(1).strip()
    return info


def parse_crash_log_text(text: str, build_info: dict | None = None) -> dict | None:
    """Extract structured crash fields from the tail of a Star Citizen game.log."""
    if not text:
        return None
    has_handler = 'Cloud Imperium Games public crash handler' in text or 'Exception ' in text or 'Is GPU crash:' in text
    if not has_handler:
        return None

    out = dict(build_info or {})
    exc = re.search(r'Exception\s+([A-Z0-9_]+)\((0x[0-9A-Fa-f]+)\)\s+addr=([^\s]+)(?:\s+digest=([0-9a-fA-F]+))?', text)
    if exc:
        out['exception_name'] = exc.group(1)
        out['exception_code'] = exc.group(2)
        out['exception_addr'] = exc.group(3)
        if exc.group(4):
            out['digest'] = exc.group(4)

    for label, key in (
        ('Is fatal error', 'is_fatal'),
        ('Is GPU crash', 'is_gpu_crash'),
        ('Is Timeout', 'is_timeout'),
        ('Is out of system memory', 'is_oom_system'),
        ('Is out of video memory', 'is_oom_vram'),
    ):
        m = re.search(rf'^{re.escape(label)}:\s*(Yes|No)', text, re.M | re.I)
        if m:
            out[key] = m.group(1).strip().lower() == 'yes'

    fatal = re.search(r'^-\s*Fatal error message:\s*(.+)$', text, re.M)
    if fatal:
        out['fatal_message'] = fatal.group(1).strip()

    pmem = re.search(
        r'Process Memory Status:\s*(\d+)MB working set size,\s*(\d+)MB commit size \((\d+)MB peak\),\s*(\d+)MB left to commit',
        text,
    )
    if pmem:
        out['process_ram_mb'] = int(pmem.group(1))
        out['process_commit_mb'] = int(pmem.group(2))
        out['peak_commit_mb'] = int(pmem.group(3))
        out['commit_left_mb'] = int(pmem.group(4))

    smem = re.search(
        r'System Memory Status:\s*(\d+)MB total physical,\s*(\d+)MB free physical,\s*(\d+)MB system wide commit limit',
        text,
    )
    if smem:
        out['system_ram_mb'] = int(smem.group(1))
        out['free_ram_mb'] = int(smem.group(2))
        out['commit_limit_mb'] = int(smem.group(3))

    cam = re.search(r'^\s*-\s*Camera position:\s*(.+)$', text, re.M)
    if cam:
        out['camera_pos'] = cam.group(1).strip()

    # Last timestamped log line before the crash handler took over
    timestamps = re.findall(r'^<(\d{4}-\d{2}-\d{2}T[^>\s]+)>', text, re.M)
    if timestamps:
        out['last_log_utc'] = timestamps[-1]
        parsed_ts = _parse_iso(timestamps[-1])
        if parsed_ts is not None:
            out['at'] = parsed_ts

    # Capture any error/warning lines right before crash handler
    pre_crash = text.split('Cloud Imperium Games public crash handler', 1)[0]
    err_lines = [
        ln.strip() for ln in pre_crash.splitlines()
        if any(tag in ln for tag in ('[Error]', 'FATAL', 'VK_ERROR', 'DXGI_ERROR', 'GPU', 'Out of'))
    ]
    if err_lines:
        out['recent_errors'] = err_lines[-5:]

    return out


def explain_crash(raw: dict) -> dict:
    """Translate raw crash telemetry/log fields into plain, actionable language."""
    exc_name = str(raw.get('exception_name') or '')
    exc_code = str(raw.get('exception_code') or '')
    owner = str(raw.get('crash_owner') or raw.get('crash_team') or '')
    renderer = str(raw.get('renderer') or '')
    driver = str(raw.get('driver_version') or '')
    uptime = str(raw.get('uptime') or '')
    fatal_msg = str(raw.get('fatal_message') or '')
    commit_mb = raw.get('process_commit_mb')
    commit_left = raw.get('commit_left_mb')
    free_ram = raw.get('free_ram_mb')
    ctx = raw.get('context') or {}
    loc = ctx.get('location') or ''

    is_oom_vram = bool(raw.get('is_oom_vram'))
    is_oom_sys = bool(raw.get('is_oom_system')) or (commit_left is not None and commit_left < 256)
    is_gpu = bool(raw.get('is_gpu_crash')) or any(
        k in (fatal_msg + ' ' + ' '.join(raw.get('recent_errors') or [])).upper()
        for k in ('DXGI_ERROR_DEVICE', 'VK_ERROR_DEVICE_LOST', 'NVLDDMKM', 'GPU CRASH', 'TDR')
    )
    is_timeout = bool(raw.get('is_timeout'))

    if is_oom_vram:
        category = 'VRAM Exhaustion'
        title = 'Ran Out of Graphics Memory (VRAM)'
        reason = (
            'Star Citizen requested more video memory than your GPU had available, forcing the graphics driver to drop the game.'
        )
        tips = [
            'Lower Texture Quality or Planet Volumetric Clouds one step.',
            'Close hardware-accelerated browser tabs, Discord streams, or recording overlays using VRAM.',
            f'If running {renderer or "Vulkan"}, test DX11 (or vice versa) to compare VRAM allocation.',
        ]
    elif is_oom_sys:
        category = 'System Memory'
        title = 'Ran Out of System RAM / Pagefile Memory'
        used_txt = f' (game commit reached {commit_mb / 1024:.1f} GB with {commit_left} MB left)' if commit_mb else ''
        reason = (
            f'Windows and Star Citizen hit your system commit limit{used_txt}, so memory allocation failed.'
        )
        tips = [
            'Make sure your Windows pagefile is System Managed on a fast SSD with at least 32 GB of free space.',
            'Close heavy background browsers/apps when visiting dense landing zones like Orison or Lorville.',
            'Lower Object View Distance or Planet Terrain Virtual Textures slightly.',
        ]
    elif is_gpu or is_timeout:
        category = 'GPU / Driver'
        title = 'Graphics Driver Stopped Responding (GPU Reset)'
        api_txt = f' using {renderer}' if renderer else ''
        drv_txt = f' (driver {driver})' if driver else ''
        reason = (
            f'Your GPU stopped responding to rendering commands{api_txt}{drv_txt}, triggering a Windows display driver recovery.'
        )
        tips = [
            'Switch between Vulkan and DirectX 11 in Star Citizen graphics settings to see which is steadier on your driver.',
            'If your GPU is overclocked or undervolted, test stock clocks.',
            'Clear Star Citizen shader cache folders under AppData\\Local\\Star Citizen if crashes started after a patch or driver update.',
        ]
    elif 'Not enough storage reserved' in fatal_msg or exc_name == 'STATUS_CRYENGINE_FATAL_ERROR':
        category = 'Engine Bug'
        title = 'Game Engine Internal Memory Pool Full'
        reason = (
            'Star Citizen hit an internal hard-coded container limit inside the engine ("Not enough storage reserved for thread safe container"). '
            'This is a Star Citizen client bug, not a problem with your PC hardware.'
        )
        if uptime:
            reason += f' Occurred after {uptime} of continuous play.'
        tips = [
            'Restarting the game periodically during very long sessions helps avoid filling internal entity/render pools.',
            'No PC hardware setting fixes this engine limit—it requires a CIG client patch.',
        ]
    elif exc_code.upper() == '0XC0000005' or exc_name == 'EXCEPTION_ACCESS_VIOLATION':
        if owner.lower() == 'graphics':
            category = 'Renderer Crash'
            title = f'Graphics Renderer Crash ({renderer or "Access Violation"})'
            reason = (
                f'The game\'s Graphics subsystem read invalid memory (0xC0000005)'
                f'{f" while running {renderer}" if renderer else ""}'
                f'{f" after {uptime}" if uptime else ""}.'
                ' Under Vulkan/early patches this is most commonly a renderer/shader cache bug rather than failing hardware.'
            )
            tips = [
                'If this keeps repeating on Vulkan, switch Graphics Renderer to DirectX 11 (or delete the AppData\\Local\\Star Citizen\\*\\vulkanshadercache folder).',
                'Check if it happens in the same area; lowering Volumetric Clouds or Shading one tier can bypass specific shader paths.',
            ]
        else:
            category = 'Access Violation'
            title = f'Unexpected Memory Crash{f" ({owner})" if owner else ""}'
            reason = (
                f'Star Citizen tried to access an invalid memory address (0xC0000005)'
                f'{f" in the {owner} subsystem" if owner else ""}'
                f'{f" after {uptime}" if uptime else ""}.'
            )
            tips = [
                'Verify game files in the RSI Launcher if it repeats in the same spot.',
                'If 0xC0000005 happens randomly across different areas, check RAM XMP/EXPO stability and Windows system memory pressure.',
            ]
    elif raw.get('win_event_summary'):
        category = 'Windows Fault'
        title = raw.get('win_event_title') or 'Windows Recorded a Game Crash'
        reason = str(raw['win_event_summary'])
        tips = [
            'Check whether Windows or EasyAntiCheat flagged a driver/overlay conflict.',
            'Review your last recorded FPS/RAM/GPU temps in the crash card below.',
        ]
    else:
        category = 'Unexpected Exit'
        title = 'Game Closed Unexpectedly (No Clean Shutdown)'
        hw_bits = []
        if ctx.get('sc_commit_mb'):
            hw_bits.append(f"game commit {ctx['sc_commit_mb'] / 1024:.1f} GB")
        if ctx.get('vram_pct'):
            hw_bits.append(f"VRAM {ctx['vram_pct']:.0f}%")
        if ctx.get('gpu_temp_c'):
            hw_bits.append(f"GPU {ctx['gpu_temp_c']}°C")
        hw_str = f" Last recorded stats: {', '.join(hw_bits)}." if hw_bits else ''
        reason = (
            'Star Citizen exited without writing a normal shutdown or CIG crash report (for example, a hard hang, Windows kill, or anti-cheat/driver termination).'
            + hw_str
        )
        tips = [
            'If the game froze and you killed it or it vanished, check whether RAM commit or GPU temperature spiked right before exit.',
            'Check Windows Reliability Monitor or RSI Launcher logs if it repeats.',
        ]

    if loc and loc not in ('--', 'Game Closed'):
        reason += f' Location at crash: {loc}.'

    return {
        'category': category,
        'title': title,
        'reason': reason,
        'suggestions': tips,
    }


def _query_windows_crash_event(since_epoch: float) -> dict | None:
    """One-shot query of Windows Application log around a suspected crash time."""
    if os.name != 'nt':
        return None
    try:
        res = subprocess.run(
            [
                'wevtutil', 'qe', 'Application',
                '/q:*[System[Provider[@Name=\'Application Error\' or @Name=\'Application Hang\'] and TimeCreated[timediff(@SystemTime) <= 120000]]]',
                '/c:5', '/rd:true', '/f:text',
            ],
            capture_output=True, text=True, timeout=4,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        if res.returncode != 0 or not res.stdout:
            return None
        blocks = res.stdout.split('Event[')
        for blk in blocks:
            if 'StarCitizen' not in blk:
                continue
            exc_m = re.search(r'Exception code:\s*(0x[0-9a-fA-F]+)', blk)
            mod_m = re.search(r'Faulting module name:\s*([^\r\n,]+)', blk)
            is_hang = 'Application Hang' in blk or 'stopped interacting with Windows' in blk
            code = exc_m.group(1) if exc_m else ''
            mod = mod_m.group(1).strip() if mod_m else ''
            if is_hang:
                return {
                    'win_event_title': 'Game Froze / Stopped Responding (Hang)',
                    'win_event_summary': 'Windows reported that StarCitizen.exe stopped responding to messages (Application Hang).',
                    'exception_code': code or 'APP_HANG',
                    'fault_module': mod,
                }
            return {
                'win_event_title': f'Windows Application Fault ({code or "Crash"})',
                'win_event_summary': f'Windows logged a StarCitizen.exe fault{f" in {mod}" if mod else ""}{f" with code {code}" if code else ""}.',
                'exception_code': code,
                'fault_module': mod,
            }
    except (OSError, subprocess.SubprocessError):
        pass
    return None


class CrashMonitor:
    """Scans Star Citizen crash artifacts, detects live crashes, and explains them."""
    def __init__(self, directory: Path, game_dir: Path | None = None):
        self.directory = Path(directory)
        self.path = self.directory / 'crash_history.json'
        self.game_dir = Path(game_dir) if game_dir else None
        self.local_sc = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Star Citizen'
        self.crashes: list[dict] = []
        self._seen_ids: set[str] = set()
        self._was_running = False
        self._last_live_context: dict = {}
        self._last_crashes_sig = None
        self._bootstrapped = False
        self._load()

    def _load(self):
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding='utf-8'))
                if isinstance(data, dict) and data.get('schema') == 1 and isinstance(data.get('crashes'), list):
                    self.crashes = data['crashes'][-100:]
                    self._seen_ids = {str(c.get('id') or '') for c in self.crashes}
        except (OSError, ValueError):
            self.crashes = []

    def _save(self):
        publish_json(self.path, {'schema': 1, 'crashes': self.crashes[-100:]})

    def _record(self, entry: dict) -> bool:
        cid = str(entry.get('id') or '')
        if not cid or cid in self._seen_ids:
            return False
        self._seen_ids.add(cid)
        self.crashes.append(entry)
        self.crashes.sort(key=lambda c: float(c.get('at') or 0))
        self.crashes = self.crashes[-100:]
        self._save()
        return True

    def _make_entry(self, raw: dict, source: str, fallback_at: float) -> dict:
        at = float(raw.get('at') or fallback_at)
        digest = str(raw.get('digest') or '')
        exc_code = str(raw.get('exception_code') or '')
        ident = f"{int(round(at))}|{digest}|{exc_code}|{raw.get('source_file', '')}"
        cid = hashlib.sha256(ident.encode('utf-8')).hexdigest()[:16]
        explained = explain_crash(raw)
        return {
            'id': cid,
            'at': at,
            'source': source,
            'source_file': raw.get('source_file', ''),
            'category': explained['category'],
            'title': explained['title'],
            'reason': explained['reason'],
            'suggestions': explained['suggestions'],
            'exception_name': raw.get('exception_name', ''),
            'exception_code': exc_code,
            'exception_addr': raw.get('exception_addr', ''),
            'digest': digest,
            'crash_owner': raw.get('crash_owner', ''),
            'version': raw.get('version', ''),
            'changelist': raw.get('changelist', ''),
            'renderer': raw.get('renderer', ''),
            'driver_version': raw.get('driver_version', ''),
            'gpu_name': raw.get('gpu_name', ''),
            'uptime': raw.get('uptime', ''),
            'fatal_message': raw.get('fatal_message', ''),
            'is_gpu_crash': bool(raw.get('is_gpu_crash')),
            'is_timeout': bool(raw.get('is_timeout')),
            'is_oom_system': bool(raw.get('is_oom_system')),
            'is_oom_vram': bool(raw.get('is_oom_vram')),
            'process_ram_mb': raw.get('process_ram_mb'),
            'process_commit_mb': raw.get('process_commit_mb'),
            'peak_commit_mb': raw.get('peak_commit_mb'),
            'commit_left_mb': raw.get('commit_left_mb'),
            'free_ram_mb': raw.get('free_ram_mb'),
            'fault_module': raw.get('fault_module', ''),
            'context': raw.get('context') or {},
        }

    def scan_crashes_folder(self, live_context: dict | None = None) -> dict | None:
        crashes_dir = self.local_sc / 'crashes'
        glog = crashes_dir / 'game.log'
        binfo = crashes_dir / 'build.info'
        if not glog.is_file():
            return None
        try:
            st = glog.stat()
            sig = (st.st_mtime_ns, st.st_size)
            if sig == self._last_crashes_sig:
                return None
            self._last_crashes_sig = sig
            with glog.open('rb') as stream:
                stream.seek(max(0, st.st_size - 32768))
                tail = stream.read(32768).decode('utf-8', errors='replace')
            build = parse_build_info(binfo.read_text(encoding='utf-8', errors='replace')) if binfo.is_file() else {}
            parsed = parse_crash_log_text(tail, build)
            if not parsed:
                return None
            parsed['source_file'] = 'crashes/game.log'
            if live_context and abs((parsed.get('at') or st.st_mtime) - time.time()) < 180:
                parsed['context'] = live_context
            entry = self._make_entry(parsed, 'sc_crash_folder', st.st_mtime)
            if self._record(entry):
                return entry
        except OSError:
            pass
        return None

    def scan_logbackups(self, limit: int = 12):
        if not self.game_dir:
            return
        bk_dir = self.game_dir / 'logbackups'
        if not bk_dir.is_dir():
            return
        try:
            files = sorted(bk_dir.glob('*.log'), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
        except OSError:
            return
        for p in files:
            try:
                st = p.stat()
                with p.open('rb') as stream:
                    stream.seek(max(0, st.st_size - 24576))
                    tail = stream.read(24576).decode('utf-8', errors='replace')
                parsed = parse_crash_log_text(tail)
                if not parsed:
                    continue
                parsed['source_file'] = p.name
                entry = self._make_entry(parsed, 'game_log_backup', st.st_mtime)
                self._record(entry)
            except OSError:
                continue

    def _game_log_clean_exit(self) -> bool:
        if not self.game_dir:
            return False
        glog = self.game_dir / 'Game.log'
        if not glog.is_file():
            return False
        try:
            size = glog.stat().st_size
            with glog.open('rb') as stream:
                stream.seek(max(0, size - 16384))
                tail = stream.read(16384).decode('utf-8', errors='replace')
            return any(m in tail for m in CLEAN_EXIT_MARKERS)
        except OSError:
            return False

    def tick(self, game_running: bool, live_context: dict | None = None, now: float | None = None) -> list[dict]:
        now = time.time() if now is None else now
        if not self._bootstrapped:
            self._bootstrapped = True
            self.scan_crashes_folder()
            self.scan_logbackups()

        if game_running:
            if live_context:
                self._last_live_context = dict(live_context)
            self._was_running = True
        else:
            # Check crash folder first (SC writes crashes/game.log right when crashing)
            new_crash = self.scan_crashes_folder(self._last_live_context if self._was_running else None)
            if self._was_running:
                self._was_running = False
                if new_crash is None and not self._game_log_clean_exit():
                    # Check Game.log tail directly for crash block before checking Windows Event Log
                    raw = None
                    if self.game_dir and (self.game_dir / 'Game.log').is_file():
                        try:
                            glog = self.game_dir / 'Game.log'
                            sz = glog.stat().st_size
                            with glog.open('rb') as stream:
                                stream.seek(max(0, sz - 24576))
                                tail = stream.read(24576).decode('utf-8', errors='replace')
                            raw = parse_crash_log_text(tail)
                        except OSError:
                            raw = None
                    if not raw:
                        win = _query_windows_crash_event(now) or {}
                        raw = dict(win)
                        raw['at'] = now
                    raw['source_file'] = 'live_exit_watch'
                    raw['context'] = dict(self._last_live_context)
                    self._record(self._make_entry(raw, 'live_process_exit', now))
                self._last_live_context = {}

        return list(reversed(self.crashes[-30:]))

    def clear(self):
        self.crashes = []
        self._seen_ids.clear()
        self._save()
