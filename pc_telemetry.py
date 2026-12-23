"""Unelevated PC hardware telemetry, frame-pacing correlation, and location/activity rollups.

Reads system/process CPU, RAM, PDH GPU/VRAM, optional read-only NVIDIA NVML sensors,
and StarCitizen.exe I/O without elevation or process memory injection. Integrates with
PresentMon (frame_source) and passive UDP ping/pong (network_source) when active.
"""
from __future__ import annotations

from collections import Counter, deque
import csv
import ctypes
from ctypes import wintypes as w
import io
import json
import math
import os
from pathlib import Path
import subprocess
import time
import uuid

from telemetry_ipc import publish_json
from crash_monitor import CrashMonitor

TASK_NAME = 'SynthScanTelemetryHelper'

DEFAULT_PREFS = {
    'show_hud_fps': True,
    'show_hud_net_rtt': True,
    'visible_cards': {
        'fps': True,
        'gpu': True,
        'vram': True,
        'cpu': True,
        'ram': True,
        'net_io': True,
    },
}


def load_telemetry_preferences(directory: Path) -> dict:
    path = Path(directory) / 'telemetry_preferences.json'
    prefs = {
        'show_hud_fps': True,
        'show_hud_net_rtt': True,
        'visible_cards': dict(DEFAULT_PREFS['visible_cards']),
    }
    try:
        if path.exists():
            raw = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                if isinstance(raw.get('show_hud_fps'), bool):
                    prefs['show_hud_fps'] = raw['show_hud_fps']
                if isinstance(raw.get('show_hud_net_rtt'), bool):
                    prefs['show_hud_net_rtt'] = raw['show_hud_net_rtt']
                vc = raw.get('visible_cards')
                if isinstance(vc, dict):
                    for k in DEFAULT_PREFS['visible_cards']:
                        if isinstance(vc.get(k), bool):
                            prefs['visible_cards'][k] = vc[k]
    except (OSError, ValueError):
        pass
    return prefs


def save_telemetry_preferences(directory: Path, prefs: dict) -> bool:
    return publish_json(Path(directory) / 'telemetry_preferences.json', prefs)


class _FILETIME(ctypes.Structure):
    _fields_ = [('dwLowDateTime', w.DWORD), ('dwHighDateTime', w.DWORD)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ('dwLength', w.DWORD),
        ('dwMemoryLoad', w.DWORD),
        ('ullTotalPhys', ctypes.c_uint64),
        ('ullAvailPhys', ctypes.c_uint64),
        ('ullTotalPageFile', ctypes.c_uint64),
        ('ullAvailPageFile', ctypes.c_uint64),
        ('ullTotalVirtual', ctypes.c_uint64),
        ('ullAvailVirtual', ctypes.c_uint64),
        ('ullAvailExtendedVirtual', ctypes.c_uint64),
    ]


class _PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ('cb', w.DWORD),
        ('PageFaultCount', w.DWORD),
        ('PeakWorkingSetSize', ctypes.c_size_t),
        ('WorkingSetSize', ctypes.c_size_t),
        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
        ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
        ('PagefileUsage', ctypes.c_size_t),
        ('PeakPagefileUsage', ctypes.c_size_t),
        ('PrivateUsage', ctypes.c_size_t),
    ]


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ('ReadOperationCount', ctypes.c_uint64),
        ('WriteOperationCount', ctypes.c_uint64),
        ('OtherOperationCount', ctypes.c_uint64),
        ('ReadTransferCount', ctypes.c_uint64),
        ('WriteTransferCount', ctypes.c_uint64),
        ('OtherTransferCount', ctypes.c_uint64),
    ]


class _PDH_FMT_COUNTERVALUE_DOUBLE(ctypes.Structure):
    _fields_ = [('CStatus', w.DWORD), ('doubleValue', ctypes.c_double)]


class _PDH_FMT_COUNTERVALUE_ITEM_DOUBLE(ctypes.Structure):
    _fields_ = [('szName', w.LPWSTR), ('FmtValue', _PDH_FMT_COUNTERVALUE_DOUBLE)]


def _ft_to_int(ft: _FILETIME) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def _cpu_brand_name() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            val, _ = winreg.QueryValueEx(key, 'ProcessorNameString')
            return ' '.join(str(val).split())
    except OSError:
        return ''


def _user_in_perf_log_users() -> bool:
    if os.name != 'nt':
        return False
    try:
        out = subprocess.run(
            ['whoami', '/groups'],
            capture_output=True, text=True, timeout=2,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        return 'Performance Log Users' in (out.stdout or '') or 'S-1-5-32-559' in (out.stdout or '')
    except (OSError, subprocess.SubprocessError):
        return False


def scheduled_task_installed() -> bool:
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


def launch_scheduled_helper() -> bool:
    if os.name != 'nt':
        return False
    try:
        res = subprocess.run(
            ['schtasks', '/Run', '/TN', TASK_NAME],
            capture_output=True, text=True, timeout=4,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class _NvmlReader:
    """Optional read-only NVIDIA NVML telemetry (temp, power, clocks, VRAM, name)."""
    def __init__(self):
        self.lib = None
        self.handle = None
        self.gpu_name = ''
        self.vram_total_mb = 0.0
        if os.name != 'nt':
            return
        try:
            lib = ctypes.WinDLL('nvml.dll')
            if lib.nvmlInit_v2() != 0:
                return
            count = ctypes.c_uint()
            if lib.nvmlDeviceGetCount_v2(ctypes.byref(count)) != 0 or count.value == 0:
                lib.nvmlShutdown()
                return
            dev = ctypes.c_void_p()
            if lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev)) != 0:
                lib.nvmlShutdown()
                return
            buf = ctypes.create_string_buffer(96)
            if lib.nvmlDeviceGetName(dev, buf, 96) == 0:
                self.gpu_name = buf.value.decode('utf-8', errors='replace').strip()
            mem = (ctypes.c_uint64 * 3)()  # total, free, used
            if lib.nvmlDeviceGetMemoryInfo(dev, mem) == 0:
                self.vram_total_mb = round(mem[0] / (1024 * 1024), 1)
            self.lib = lib
            self.handle = dev
        except OSError:
            self.lib = None
            self.handle = None

    def sample(self) -> dict:
        if not self.lib or not self.handle:
            return {}
        out = {}
        if self.gpu_name:
            out['gpu_name'] = self.gpu_name
        if self.vram_total_mb > 0:
            out['vram_total_mb'] = self.vram_total_mb
        try:
            temp = ctypes.c_uint()
            if self.lib.nvmlDeviceGetTemperature(self.handle, 0, ctypes.byref(temp)) == 0:
                out['gpu_temp_c'] = int(temp.value)
        except Exception:
            pass
        try:
            pwr = ctypes.c_uint()
            if self.lib.nvmlDeviceGetPowerUsage(self.handle, ctypes.byref(pwr)) == 0:
                out['gpu_power_w'] = round(pwr.value / 1000.0, 1)
            lim = ctypes.c_uint()
            if self.lib.nvmlDeviceGetEnforcedPowerLimit(self.handle, ctypes.byref(lim)) == 0:
                out['gpu_power_limit_w'] = round(lim.value / 1000.0, 1)
        except Exception:
            pass
        try:
            clk = ctypes.c_uint()
            if self.lib.nvmlDeviceGetClockInfo(self.handle, 0, ctypes.byref(clk)) == 0:
                out['gpu_clock_mhz'] = int(clk.value)
            mclk = ctypes.c_uint()
            if self.lib.nvmlDeviceGetClockInfo(self.handle, 2, ctypes.byref(mclk)) == 0:
                out['gpu_mem_clock_mhz'] = int(mclk.value)
        except Exception:
            pass
        try:
            fan = ctypes.c_uint()
            if self.lib.nvmlDeviceGetFanSpeed(self.handle, ctypes.byref(fan)) == 0:
                out['gpu_fan_pct'] = int(fan.value)
        except Exception:
            pass
        try:
            util = (ctypes.c_uint * 2)()  # gpu, memory
            if self.lib.nvmlDeviceGetUtilizationRates(self.handle, util) == 0:
                out['nvml_gpu_pct'] = float(util[0])
                out['nvml_mem_ctrl_pct'] = float(util[1])
        except Exception:
            pass
        try:
            mem = (ctypes.c_uint64 * 3)()
            if self.lib.nvmlDeviceGetMemoryInfo(self.handle, mem) == 0:
                out['vram_total_mb'] = round(mem[0] / (1024 * 1024), 1)
                out['vram_used_mb'] = round(mem[2] / (1024 * 1024), 1)
        except Exception:
            pass
        try:
            reasons = ctypes.c_uint64()
            if self.lib.nvmlDeviceGetCurrentClocksThrottleReasons(self.handle, ctypes.byref(reasons)) == 0:
                r = reasons.value
                out['gpu_thermal_throttle'] = bool(r & (0x20 | 0x40))
                out['gpu_power_throttle'] = bool(r & (0x04 | 0x08))
        except Exception:
            pass
        return out

    def close(self):
        if self.lib:
            try:
                self.lib.nvmlShutdown()
            except Exception:
                pass
            self.lib = None
            self.handle = None


class _PdhGpuReader:
    """Vendor-agnostic Windows PDH GPU engine & GPU memory reader (unelevated)."""
    def __init__(self):
        self.pdh = None
        self.query = None
        self.counters = {}
        self.primed = False
        if os.name != 'nt':
            return
        try:
            pdh = ctypes.WinDLL('pdh')
            pdh.PdhOpenQueryW.argtypes = [w.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(w.HANDLE)]
            pdh.PdhOpenQueryW.restype = w.DWORD
            pdh.PdhAddEnglishCounterW.argtypes = [w.HANDLE, w.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(w.HANDLE)]
            pdh.PdhAddEnglishCounterW.restype = w.DWORD
            pdh.PdhCollectQueryData.argtypes = [w.HANDLE]
            pdh.PdhCollectQueryData.restype = w.DWORD
            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                w.HANDLE, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD), ctypes.c_void_p
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = w.DWORD
            pdh.PdhCloseQuery.argtypes = [w.HANDLE]

            q = w.HANDLE()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0:
                return
            specs = {
                'gpu_3d': r'\GPU Engine(*engtype_3D)\Utilization Percentage',
                'gpu_copy': r'\GPU Engine(*engtype_Copy)\Utilization Percentage',
                'gpu_proc_ded': r'\GPU Process Memory(*)\Dedicated Usage',
                'gpu_adp_ded': r'\GPU Adapter Memory(*)\Dedicated Usage',
                'gpu_adp_shr': r'\GPU Adapter Memory(*)\Shared Usage',
            }
            for key, path in specs.items():
                hc = w.HANDLE()
                if pdh.PdhAddEnglishCounterW(q, path, 0, ctypes.byref(hc)) == 0:
                    self.counters[key] = hc
            if not self.counters:
                pdh.PdhCloseQuery(q)
                return
            self.pdh = pdh
            self.query = q
            self.pdh.PdhCollectQueryData(self.query)
        except OSError:
            self.pdh = None
            self.query = None

    def _read_array(self, handle) -> list[tuple[str, float]]:
        buf_size = w.DWORD(0)
        item_count = w.DWORD(0)
        PDH_FMT_DOUBLE = 0x00000200
        PDH_MORE_DATA = 0x800007D2
        status = self.pdh.PdhGetFormattedCounterArrayW(handle, PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), None)
        if status != PDH_MORE_DATA or buf_size.value == 0:
            return []
        buf = ctypes.create_string_buffer(buf_size.value)
        status = self.pdh.PdhGetFormattedCounterArrayW(handle, PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), buf)
        if status != 0:
            return []
        items = ctypes.cast(buf, ctypes.POINTER(_PDH_FMT_COUNTERVALUE_ITEM_DOUBLE))
        results = []
        for idx in range(item_count.value):
            entry = items[idx]
            if entry.FmtValue.CStatus == 0:
                val = float(entry.FmtValue.doubleValue)
                if math.isfinite(val):
                    results.append((str(entry.szName or ''), val))
        return results

    def sample(self, sc_pid: int | None) -> dict:
        if not self.pdh or not self.query:
            return {}
        if self.pdh.PdhCollectQueryData(self.query) != 0:
            return {}
        if not self.primed:
            self.primed = True
            return {}
        out = {}
        pid_tag = f'pid_{sc_pid}_' if sc_pid else None
        if 'gpu_3d' in self.counters:
            rows = self._read_array(self.counters['gpu_3d'])
            total_3d = sum(v for _, v in rows)
            out['pdh_gpu_3d_pct'] = round(min(100.0, max(0.0, total_3d)), 1)
            if pid_tag:
                sc_3d = sum(v for name, v in rows if pid_tag in name.lower())
                out['sc_gpu_pct'] = round(min(100.0, max(0.0, sc_3d)), 1)
        if 'gpu_proc_ded' in self.counters and pid_tag:
            rows = self._read_array(self.counters['gpu_proc_ded'])
            sc_vram = sum(v for name, v in rows if pid_tag in name.lower())
            if sc_vram > 0:
                out['sc_vram_mb'] = round(sc_vram / (1024 * 1024), 1)
        if 'gpu_adp_ded' in self.counters:
            rows = self._read_array(self.counters['gpu_adp_ded'])
            if rows:
                out['pdh_vram_used_mb'] = round(max(v for _, v in rows) / (1024 * 1024), 1)
        if 'gpu_adp_shr' in self.counters:
            rows = self._read_array(self.counters['gpu_adp_shr'])
            if rows:
                out['vram_shared_mb'] = round(max(v for _, v in rows) / (1024 * 1024), 1)
        return out

    def close(self):
        if self.pdh and self.query:
            try:
                self.pdh.PdhCloseQuery(self.query)
            except Exception:
                pass
            self.query = None


class HardwareSensorReader:
    """Samples Windows CPU, RAM, GPU, VRAM, and StarCitizen.exe process metrics unelevated."""
    def __init__(self):
        self.cpu_cores = os.cpu_count() or 1
        self.cpu_name = _cpu_brand_name() if os.name == 'nt' else ''
        self._prev_sys_times = None
        self._prev_proc_pid = None
        self._prev_proc_cpu = None
        self._prev_proc_io = None
        self._nvml = _NvmlReader()
        self._pdh = _PdhGpuReader()
        if os.name == 'nt':
            self._kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
            self._psapi = ctypes.WinDLL('psapi', use_last_error=True)
            self._kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
            self._kernel32.OpenProcess.restype = w.HANDLE
            self._kernel32.CloseHandle.argtypes = [w.HANDLE]
            self._kernel32.GetSystemTimes.argtypes = [ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME)]
            self._kernel32.GetProcessTimes.argtypes = [w.HANDLE, ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME)]
            self._kernel32.GetProcessIoCounters.argtypes = [w.HANDLE, ctypes.POINTER(_IO_COUNTERS)]
            self._kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
            self._psapi.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(_PROCESS_MEMORY_COUNTERS_EX), w.DWORD]
        else:
            self._kernel32 = None
            self._psapi = None

    def sample(self, sc_pid: int | None, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        out = {
            'observed_at': now,
            'cpu_name': self.cpu_name,
            'cpu_cores': self.cpu_cores,
            'sc_pid': sc_pid,
        }
        if os.name != 'nt' or not self._kernel32:
            return out

        # System CPU
        idle_ft, kernel_ft, user_ft = _FILETIME(), _FILETIME(), _FILETIME()
        if self._kernel32.GetSystemTimes(ctypes.byref(idle_ft), ctypes.byref(kernel_ft), ctypes.byref(user_ft)):
            idle = _ft_to_int(idle_ft)
            total = _ft_to_int(kernel_ft) + _ft_to_int(user_ft)
            if self._prev_sys_times is not None:
                p_idle, p_total = self._prev_sys_times
                dt = total - p_total
                di = idle - p_idle
                if dt > 0:
                    out['cpu_pct'] = round(max(0.0, min(100.0, (1.0 - di / dt) * 100.0)), 1)
            self._prev_sys_times = (idle, total)

        # System RAM
        mem = _MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(mem)
        if self._kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            total_mb = mem.ullTotalPhys / (1024 * 1024)
            avail_mb = mem.ullAvailPhys / (1024 * 1024)
            used_mb = max(0.0, total_mb - avail_mb)
            out['ram_total_mb'] = round(total_mb, 1)
            out['ram_used_mb'] = round(used_mb, 1)
            out['ram_pct'] = round((used_mb / total_mb) * 100.0, 1) if total_mb > 0 else 0.0
            commit_total = mem.ullTotalPageFile / (1024 * 1024)
            commit_avail = mem.ullAvailPageFile / (1024 * 1024)
            out['commit_total_mb'] = round(commit_total, 1)
            out['commit_used_mb'] = round(max(0.0, commit_total - commit_avail), 1)

        # StarCitizen.exe process CPU, RAM, and I/O (PROCESS_QUERY_LIMITED_INFORMATION = 0x1000)
        if sc_pid != self._prev_proc_pid:
            self._prev_proc_pid = sc_pid
            self._prev_proc_cpu = None
            self._prev_proc_io = None
        if sc_pid:
            handle = self._kernel32.OpenProcess(0x1000, False, int(sc_pid))
            if handle:
                try:
                    c_ft, e_ft, k_ft, u_ft = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
                    if self._kernel32.GetProcessTimes(handle, ctypes.byref(c_ft), ctypes.byref(e_ft), ctypes.byref(k_ft), ctypes.byref(u_ft)):
                        proc_ticks = _ft_to_int(k_ft) + _ft_to_int(u_ft)
                        mono = time.monotonic()
                        if self._prev_proc_cpu is not None:
                            p_ticks, p_mono = self._prev_proc_cpu
                            dt = mono - p_mono
                            if dt > 0.05:
                                # 100ns ticks -> seconds; normalize by logical core count
                                cpu_sec = (proc_ticks - p_ticks) / 10_000_000.0
                                pct = (cpu_sec / (dt * self.cpu_cores)) * 100.0
                                out['sc_cpu_pct'] = round(max(0.0, min(100.0, pct)), 1)
                        self._prev_proc_cpu = (proc_ticks, mono)

                    pmc = _PROCESS_MEMORY_COUNTERS_EX()
                    pmc.cb = ctypes.sizeof(pmc)
                    if self._psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                        out['sc_ram_mb'] = round(pmc.WorkingSetSize / (1024 * 1024), 1)
                        out['sc_commit_mb'] = round(pmc.PrivateUsage / (1024 * 1024), 1)

                    ioc = _IO_COUNTERS()
                    if self._kernel32.GetProcessIoCounters(handle, ctypes.byref(ioc)):
                        mono = time.monotonic()
                        if self._prev_proc_io is not None:
                            p_r, p_w, p_mono = self._prev_proc_io
                            dt = mono - p_mono
                            if dt > 0.05:
                                out['sc_io_read_mb_s'] = round(max(0.0, (ioc.ReadTransferCount - p_r) / (1024 * 1024) / dt), 2)
                                out['sc_io_write_mb_s'] = round(max(0.0, (ioc.WriteTransferCount - p_w) / (1024 * 1024) / dt), 2)
                        self._prev_proc_io = (ioc.ReadTransferCount, ioc.WriteTransferCount, mono)
                finally:
                    self._kernel32.CloseHandle(handle)

        # GPU (NVML + PDH)
        nvml = self._nvml.sample()
        pdh = self._pdh.sample(sc_pid)
        out.update(nvml)
        out.update(pdh)
        if 'pdh_gpu_3d_pct' in out or 'nvml_gpu_pct' in out:
            out['gpu_pct'] = out.get('pdh_gpu_3d_pct') if out.get('pdh_gpu_3d_pct') is not None else out.get('nvml_gpu_pct')
        vram_used = out.get('vram_used_mb') or out.get('pdh_vram_used_mb')
        if vram_used is not None:
            out['vram_used_mb'] = vram_used
            total_vram = out.get('vram_total_mb')
            if total_vram and total_vram > 0:
                out['vram_pct'] = round(min(100.0, (vram_used / total_vram) * 100.0), 1)
        return out

    def close(self):
        self._nvml.close()
        self._pdh.close()


def classify_bottleneck(sample: dict) -> str:
    if not sample.get('sc_pid'):
        return 'Idle'
    vram_pct = sample.get('vram_pct') or 0.0
    ram_pct = sample.get('ram_pct') or 0.0
    gpu_pct = sample.get('gpu_pct')
    cpu_pct = sample.get('cpu_pct') or 0.0
    sc_cpu = sample.get('sc_cpu_pct') or 0.0
    ft_ms = sample.get('frametime_avg_ms')
    gpu_busy = sample.get('gpu_busy_ms')
    if vram_pct >= 93.0:
        return 'VRAM Pressure'
    if ram_pct >= 91.0:
        return 'RAM Pressure'
    if ft_ms and gpu_busy and ft_ms > 0:
        ratio = gpu_busy / ft_ms
        if ratio >= 0.86 or (gpu_pct is not None and gpu_pct >= 93.0):
            return 'GPU-Bound'
        if ratio <= 0.62 and (gpu_pct is None or gpu_pct < 78.0):
            return 'CPU-Bound'
    if gpu_pct is not None:
        if gpu_pct >= 92.0:
            return 'GPU-Bound'
        if gpu_pct < 70.0 and (cpu_pct >= 65.0 or sc_cpu >= 25.0):
            return 'CPU-Bound'
    return 'Balanced'


def derive_activity(game_running: bool, session_token: str | None, is_loading: bool,
                    flight: dict, location: str) -> str:
    if not game_running:
        return 'Game Closed'
    if is_loading:
        return 'Loading Screen'
    if not session_token:
        return 'Main Menu'
    fstate = str((flight or {}).get('state') or '').strip().lower()
    if fstate in ('quantum', 'quantum_travel', 'qt'):
        return 'Quantum Travel'
    if fstate in ('combat', 'in_combat'):
        return 'Combat'
    if fstate in ('piloting', 'flight', 'helm', 'cockpit'):
        return 'In Flight'
    if fstate in ('aboard', 'boarded', 'ship'):
        return 'Aboard Ship'
    if fstate in ('on_foot', 'eva', 'fps'):
        return 'On Foot'
    if fstate and fstate not in ('idle', 'unknown', 'none', '--'):
        return fstate.replace('_', ' ').title()
    loc_low = (location or '').lower()
    if any(k in loc_low for k in ('station', 'harbor', 'tressler', 'seraphim', 'baijini', 'grim hex', 'checkmate', 'orbituary', 'ruin')):
        return 'Station Ops'
    if any(k in loc_low for k in ('lorville', 'area18', 'orison', 'new babbage')):
        return 'Landing Zone'
    return 'In Verse'


def _empty_bucket(name: str, kind: str) -> dict:
    return {
        'name': name,
        'kind': kind,
        'samples': 0,
        'fps_sum': 0.0,
        'fps_count': 0,
        'fps_min': None,
        'fps_max': None,
        'fps_1pct_sum': 0.0,
        'fps_1pct_count': 0,
        'cpu_sum': 0.0,
        'sc_cpu_sum': 0.0,
        'gpu_sum': 0.0,
        'gpu_count': 0,
        'gpu_temp_sum': 0.0,
        'gpu_temp_count': 0,
        'vram_sum': 0.0,
        'vram_count': 0,
        'vram_peak_mb': 0.0,
        'ram_sum': 0.0,
        'ram_peak_mb': 0.0,
        'sc_ram_sum': 0.0,
        'sc_ram_peak_mb': 0.0,
        'rtt_sum': 0.0,
        'rtt_count': 0,
        'io_sum': 0.0,
        'bottlenecks': {},
        'last_seen': 0.0,
        'last_patch': '',
    }


def _update_bucket(bucket: dict, sample: dict, patch: str):
    bucket['samples'] += 1
    bucket['last_seen'] = sample['t']
    if patch:
        bucket['last_patch'] = patch
    fps = sample.get('fps')
    if fps is not None and fps > 0:
        bucket['fps_sum'] += fps
        bucket['fps_count'] += 1
        bucket['fps_min'] = fps if bucket['fps_min'] is None else min(bucket['fps_min'], fps)
        bucket['fps_max'] = fps if bucket['fps_max'] is None else max(bucket['fps_max'], fps)
    p1 = sample.get('fps_1pct')
    if p1 is not None and p1 > 0:
        bucket['fps_1pct_sum'] += p1
        bucket['fps_1pct_count'] += 1
    if sample.get('cpu') is not None:
        bucket['cpu_sum'] += sample['cpu']
    if sample.get('sc_cpu') is not None:
        bucket['sc_cpu_sum'] += sample['sc_cpu']
    if sample.get('gpu') is not None:
        bucket['gpu_sum'] += sample['gpu']
        bucket['gpu_count'] += 1
    if sample.get('gpu_temp') is not None:
        bucket['gpu_temp_sum'] += sample['gpu_temp']
        bucket['gpu_temp_count'] += 1
    if sample.get('vram_mb') is not None:
        bucket['vram_sum'] += sample['vram_mb']
        bucket['vram_count'] += 1
        bucket['vram_peak_mb'] = max(bucket['vram_peak_mb'], sample['vram_mb'])
    if sample.get('ram_mb') is not None:
        bucket['ram_sum'] += sample['ram_mb']
        bucket['ram_peak_mb'] = max(bucket['ram_peak_mb'], sample['ram_mb'])
    if sample.get('sc_ram_mb') is not None:
        bucket['sc_ram_sum'] += sample['sc_ram_mb']
        bucket['sc_ram_peak_mb'] = max(bucket['sc_ram_peak_mb'], sample['sc_ram_mb'])
    if sample.get('rtt') is not None:
        bucket['rtt_sum'] += sample['rtt']
        bucket['rtt_count'] += 1
    if sample.get('io_mb_s') is not None:
        bucket['io_sum'] += sample['io_mb_s']
    bn = sample.get('bottleneck') or 'Balanced'
    bmap = bucket['bottlenecks']
    bmap[bn] = bmap.get(bn, 0) + 1


def _summarize_bucket(bucket: dict) -> dict:
    n = max(1, bucket['samples'])
    bmap = bucket.get('bottlenecks') or {}
    dominant = max(bmap.items(), key=lambda kv: kv[1])[0] if bmap else 'Balanced'
    return {
        'name': bucket['name'],
        'kind': bucket['kind'],
        'samples': bucket['samples'],
        'duration_s': bucket['samples'],
        'avg_fps': round(bucket['fps_sum'] / bucket['fps_count'], 1) if bucket['fps_count'] else None,
        'min_fps': round(bucket['fps_min'], 1) if bucket['fps_min'] is not None else None,
        'max_fps': round(bucket['fps_max'], 1) if bucket['fps_max'] is not None else None,
        'avg_1pct_fps': round(bucket['fps_1pct_sum'] / bucket['fps_1pct_count'], 1) if bucket['fps_1pct_count'] else None,
        'avg_cpu_pct': round(bucket['cpu_sum'] / n, 1),
        'avg_sc_cpu_pct': round(bucket['sc_cpu_sum'] / n, 1),
        'avg_gpu_pct': round(bucket['gpu_sum'] / bucket['gpu_count'], 1) if bucket['gpu_count'] else None,
        'avg_gpu_temp_c': round(bucket['gpu_temp_sum'] / bucket['gpu_temp_count'], 1) if bucket['gpu_temp_count'] else None,
        'avg_vram_mb': round(bucket['vram_sum'] / bucket['vram_count'], 0) if bucket['vram_count'] else None,
        'peak_vram_mb': round(bucket['vram_peak_mb'], 0) if bucket['vram_peak_mb'] > 0 else None,
        'avg_ram_mb': round(bucket['ram_sum'] / n, 0),
        'peak_ram_mb': round(bucket['ram_peak_mb'], 0),
        'avg_sc_ram_mb': round(bucket['sc_ram_sum'] / n, 0),
        'peak_sc_ram_mb': round(bucket['sc_ram_peak_mb'], 0),
        'avg_rtt_ms': round(bucket['rtt_sum'] / bucket['rtt_count'], 1) if bucket['rtt_count'] else None,
        'avg_io_mb_s': round(bucket['io_sum'] / n, 2),
        'bottleneck': dominant,
        'last_seen': bucket['last_seen'],
        'last_patch': bucket.get('last_patch', ''),
    }


class TelemetryLedger:
    """Persists hardware vs. location/activity/ship rollups and snapshots."""
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.path = self.directory / 'telemetry_history.json'
        self.read_only = False
        self.dirty = False
        self._last_save = 0.0
        self.data = {
            'schema': 1,
            'by_location': {},
            'by_activity': {},
            'by_ship': {},
            'snapshots': [],
        }
        try:
            if self.path.exists():
                loaded = json.loads(self.path.read_text(encoding='utf-8'))
                if isinstance(loaded, dict) and loaded.get('schema') == 1:
                    for k in ('by_location', 'by_activity', 'by_ship'):
                        if isinstance(loaded.get(k), dict):
                            self.data[k] = loaded[k]
                    if isinstance(loaded.get('snapshots'), list):
                        self.data['snapshots'] = loaded['snapshots'][-50:]
        except (OSError, ValueError):
            self.read_only = True

    def record(self, sample: dict, patch: str = ''):
        if not sample.get('sc_pid'):
            return
        loc = sample.get('loc') or 'Unknown Sector'
        act = sample.get('act') or 'In Verse'
        ship = sample.get('ship') or ''
        for group, key, kind in (
            ('by_location', loc, 'location'),
            ('by_activity', act, 'activity'),
            ('by_ship', ship, 'ship'),
        ):
            if not key or key in ('--', 'Game Closed'):
                continue
            table = self.data[group]
            bucket = table.get(key)
            if bucket is None:
                if len(table) >= 120:
                    oldest = min(table, key=lambda name: table[name].get('last_seen', 0.0))
                    del table[oldest]
                bucket = _empty_bucket(key, kind)
                table[key] = bucket
            _update_bucket(bucket, sample, patch)
            self.dirty = True

    def add_snapshot(self, label: str, sample: dict, patch: str = '') -> dict:
        snap = {
            'id': uuid.uuid4().hex[:10],
            'at': sample['t'],
            'label': (label or f"{sample.get('loc') or 'Sector'} · {sample.get('act') or 'Sample'}")[:80],
            'loc': sample.get('loc') or '--',
            'act': sample.get('act') or '--',
            'ship': sample.get('ship') or '--',
            'patch': patch,
            'fps': sample.get('fps'),
            'fps_1pct': sample.get('fps_1pct'),
            'ft_ms': sample.get('ft_ms'),
            'gpu_busy_ms': sample.get('gpu_busy_ms'),
            'cpu': sample.get('cpu'),
            'sc_cpu': sample.get('sc_cpu'),
            'gpu': sample.get('gpu'),
            'gpu_temp': sample.get('gpu_temp'),
            'vram_mb': sample.get('vram_mb'),
            'ram_mb': sample.get('ram_mb'),
            'sc_ram_mb': sample.get('sc_ram_mb'),
            'rtt': sample.get('rtt'),
            'bottleneck': sample.get('bottleneck') or 'Balanced',
        }
        self.data['snapshots'] = (self.data['snapshots'] + [snap])[-50:]
        self.dirty = True
        self.save(force=True)
        return snap

    def reset(self):
        self.data = {'schema': 1, 'by_location': {}, 'by_activity': {}, 'by_ship': {}, 'snapshots': []}
        self.dirty = True
        self.save(force=True)

    def save(self, force: bool = False):
        if self.read_only or not self.dirty:
            return
        now = time.time()
        if not force and now - self._last_save < 12.0:
            return
        if publish_json(self.path, self.data):
            self.dirty = False
            self._last_save = now

    def summary(self) -> dict:
        def ranked(table: dict) -> list[dict]:
            rows = [_summarize_bucket(b) for b in table.values() if b.get('samples', 0) > 0]
            rows.sort(key=lambda r: (-r['samples'], -r['last_seen']))
            return rows[:50]
        return {
            'locations': ranked(self.data['by_location']),
            'activities': ranked(self.data['by_activity']),
            'ships': ranked(self.data['by_ship']),
            'snapshots': list(reversed(self.data['snapshots'][-30:])),
        }

    def export_csv(self) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            'Category', 'Name', 'Samples (s)', 'Avg FPS', '1% Low FPS', 'Min FPS', 'Max FPS',
            'Avg CPU %', 'Game CPU %', 'Avg GPU %', 'Avg GPU Temp C',
            'Avg VRAM MB', 'Peak VRAM MB', 'Avg RAM MB', 'Game RAM MB', 'Avg Net RTT ms', 'Bottleneck', 'Last Patch'
        ])
        for label, table in (('Location', self.data['by_location']), ('Activity', self.data['by_activity']), ('Ship', self.data['by_ship'])):
            for b in sorted(table.values(), key=lambda x: -x.get('samples', 0)):
                r = _summarize_bucket(b)
                writer.writerow([
                    label, r['name'], r['samples'], r['avg_fps'], r['avg_1pct_fps'], r['min_fps'], r['max_fps'],
                    r['avg_cpu_pct'], r['avg_sc_cpu_pct'], r['avg_gpu_pct'], r['avg_gpu_temp_c'],
                    r['avg_vram_mb'], r['peak_vram_mb'], r['avg_ram_mb'], r['avg_sc_ram_mb'], r['avg_rtt_ms'],
                    r['bottleneck'], r['last_patch']
                ])
        return buf.getvalue()


class TelemetryMonitor:
    """Orchestrates live hardware sampling, frame/net correlation, crash logging, and rollups."""
    def __init__(self, directory: Path, game_dir: Path | None = None):
        import threading
        self.directory = Path(directory)
        self.sensors = HardwareSensorReader()
        self.ledger = TelemetryLedger(self.directory)
        self.crashes = CrashMonitor(self.directory, game_dir=game_dir)
        self.prefs = load_telemetry_preferences(self.directory)
        self.timeline = deque(maxlen=300)
        self.events = deque(maxlen=60)
        self.session_by_location = {}
        self.session_by_activity = {}
        self.session_by_ship = {}
        self._last_loc = None
        self._last_act = None
        self._last_ship = None
        self._last_task_check = 0.0
        self._task_installed = False
        self._task_checking = False
        self._in_perf_group = _user_in_perf_log_users()
        self._action_note = ''
        self._last_export = ''
        threading.Thread(target=self._refresh_task_async, daemon=True, name='SynthScanTaskCheck').start()

    def _refresh_task_async(self):
        try:
            self._task_installed = scheduled_task_installed()
            self._last_task_check = time.time()
        finally:
            self._task_checking = False

    def check_helper_capabilities(self, force: bool = False) -> dict:
        import threading
        now = time.time()
        if (force or now - self._last_task_check >= 300.0) and not self._task_checking:
            self._task_checking = True
            threading.Thread(target=self._refresh_task_async, daemon=True, name='SynthScanTaskCheck').start()
        return {
            'auto_task_installed': self._task_installed,
            'in_perf_log_users': self._in_perf_group,
        }

    def set_preference(self, key: str, value) -> dict:
        if key in ('show_hud_fps', 'show_hud_net_rtt'):
            self.prefs[key] = bool(value)
        elif key.startswith('card_'):
            card = key[5:]
            if card in self.prefs['visible_cards']:
                self.prefs['visible_cards'][card] = bool(value)
        save_telemetry_preferences(self.directory, self.prefs)
        return self.prefs

    def tick(self, *, game_pids: list[int], session_token: str | None, is_loading: bool,
             location: str, jurisdiction: str, shard_name: str, region: str,
             flight: dict, frames: dict | None, ping: dict | None,
             shard_group_members: int | None = None, patch: str = '', now: float | None = None,
             frame_status: str = '', network_status: str = '') -> dict:
        now = time.time() if now is None else now
        sc_pid = int(game_pids[0]) if game_pids else None
        hw = self.sensors.sample(sc_pid, now=now)

        act = derive_activity(bool(sc_pid), session_token, is_loading, flight, location)
        loc = (location or '').strip()
        if not loc or loc == '--':
            loc = 'Game Closed' if not sc_pid else ('Loading Screen' if is_loading else ('Main Menu' if not session_token else 'Space / Unmapped'))
        ship = str((flight or {}).get('active_ship') or '').strip()
        if ship == '--':
            ship = ''

        fps = round(float(frames['client_fps']), 1) if frames and frames.get('client_fps') else None
        fps_1pct = round(float(frames['fps_1pct_low']), 1) if frames and frames.get('fps_1pct_low') else None
        ft_ms = frames.get('frametime_avg_ms') if frames else None
        gpu_busy_ms = frames.get('gpu_busy_ms') if frames else None
        rtt = round(float(ping['ping_ms']), 1) if ping and ping.get('ping_ms') is not None else None

        merged = dict(hw)
        merged.update({
            'fps': fps,
            'fps_1pct': fps_1pct,
            'frametime_avg_ms': ft_ms,
            'gpu_busy_ms': gpu_busy_ms,
            'rtt': rtt,
        })
        bottleneck = classify_bottleneck(merged)

        point = {
            't': round(now, 2),
            'fps': fps,
            'fps_1pct': fps_1pct,
            'ft_ms': ft_ms,
            'gpu_busy_ms': gpu_busy_ms,
            'cpu': hw.get('cpu_pct'),
            'sc_cpu': hw.get('sc_cpu_pct'),
            'gpu': hw.get('gpu_pct'),
            'gpu_temp': hw.get('gpu_temp_c'),
            'vram_mb': hw.get('vram_used_mb'),
            'vram_pct': hw.get('vram_pct'),
            'sc_vram_mb': hw.get('sc_vram_mb'),
            'ram_mb': hw.get('ram_used_mb'),
            'ram_pct': hw.get('ram_pct'),
            'sc_ram_mb': hw.get('sc_ram_mb'),
            'sc_commit_mb': hw.get('sc_commit_mb'),
            'io_mb_s': hw.get('sc_io_read_mb_s'),
            'rtt': rtt,
            'loc': loc,
            'act': act,
            'ship': ship,
            'bottleneck': bottleneck,
        }
        self.timeline.append(point)

        # Record notable transition markers for the oscilloscope chart
        if sc_pid:
            if self._last_loc and loc != self._last_loc and loc not in ('Space / Unmapped', 'Main Menu'):
                self.events.append({'t': round(now, 2), 'kind': 'location', 'label': f'Entered {loc}'})
            if self._last_act != act and act in ('Quantum Travel', 'Combat', 'Loading Screen'):
                self.events.append({'t': round(now, 2), 'kind': 'activity', 'label': act})
            if ship and ship != self._last_ship:
                self.events.append({'t': round(now, 2), 'kind': 'ship', 'label': f'Ship: {ship}'})
        self._last_loc, self._last_act, self._last_ship = loc, act, ship

        if sc_pid:
            self.ledger.record(point, patch=patch)
            for table, key, kind in (
                (self.session_by_location, loc, 'location'),
                (self.session_by_activity, act, 'activity'),
                (self.session_by_ship, ship, 'ship'),
            ):
                if key and key not in ('--', 'Game Closed'):
                    b = table.setdefault(key, _empty_bucket(key, kind))
                    _update_bucket(b, point, patch)
            self.ledger.save()

        caps = self.check_helper_capabilities()
        if not sc_pid:
            pm_state = 'capturing' if frame_status == 'capturing' else ('waiting_for_game' if frame_status in ('waiting_for_game', 'starting') else ('ready' if caps['auto_task_installed'] or caps['in_perf_log_users'] else 'needs_permission'))
            net_state = 'waiting_for_game' if network_status in ('waiting_for_game', 'starting') else ('ready' if caps['auto_task_installed'] else 'needs_permission')
        else:
            pm_state = 'capturing' if fps is not None else (frame_status or ('ready' if caps['auto_task_installed'] else 'needs_permission'))
            net_state = 'capturing' if rtt is not None else (network_status or ('ready' if caps['auto_task_installed'] else 'needs_permission'))

        def _session_list(table: dict) -> list[dict]:
            rows = [_summarize_bucket(b) for b in table.values() if b.get('samples', 0) > 0]
            rows.sort(key=lambda r: (-r['samples'], -r['last_seen']))
            return rows[:30]

        crash_ctx = {
            'configuration_id': self.ledger.data.get('active_configuration_id') or '',
            'location': loc,
            'activity': act,
            'ship': ship or '--',
            'fps': fps,
            'cpu_pct': hw.get('cpu_pct'),
            'gpu_pct': hw.get('gpu_pct'),
            'gpu_temp_c': hw.get('gpu_temp_c'),
            'vram_used_mb': hw.get('vram_used_mb'),
            'vram_pct': hw.get('vram_pct'),
            'sc_ram_mb': hw.get('sc_ram_mb'),
            'sc_commit_mb': hw.get('sc_commit_mb'),
            'rtt_ms': rtt,
        }
        recent_crashes = self.crashes.tick(bool(sc_pid), live_context=crash_ctx, now=now)
        comparison = self.ledger.summary()
        crash_counts = Counter()
        for entry in self.crashes.crashes:
            ctx = entry.get('context') or {}
            config_id = str(ctx.get('configuration_id') or '')
            if not config_id:
                crash_at = float(entry.get('at') or 0)
                match = next((row for row in reversed(self.ledger.data.get('configurations', []))
                              if float(row.get('started_at') or 0) <= crash_at
                              and (row.get('ended_at') is None or crash_at <= float(row['ended_at']))), None)
                config_id = str(match.get('id') or '') if match else ''
            if config_id:
                crash_counts[config_id] += 1
        for config in comparison.get('configurations', []):
            config['crashes'] = crash_counts.get(config['id'], 0)
            config['exposure_hours'] = round(float(config.get('duration_s') or 0) / 3600.0, 2)
            config['crashes_per_hour'] = round(config['crashes'] / config['exposure_hours'], 2) if config['exposure_hours'] >= 1 else None

        return {
            'schema': 1,
            'written_at': now,
            'game_running': bool(sc_pid),
            'sc_pid': sc_pid,
            'session_token': session_token or '',
            'patch': patch,
            'preferences': self.prefs,
            'context': {
                'location': loc,
                'activity': act,
                'ship': ship or '--',
                'jurisdiction': jurisdiction or '--',
                'shard_name': shard_name or '--',
                'region': region or '--',
                'shard_group_members': shard_group_members,
                'is_loading': bool(is_loading),
            },
            'live': {
                **hw,
                'fps': fps,
                'fps_1pct': fps_1pct,
                'frametime_avg_ms': ft_ms,
                'gpu_busy_ms': gpu_busy_ms,
                'rtt_ms': rtt,
                'bottleneck': bottleneck,
            },
            'sources': {
                'hardware': 'live',
                'presentmon': pm_state,
                'network_rtt': net_state,
                'auto_task_installed': caps['auto_task_installed'],
                'in_perf_log_users': caps['in_perf_log_users'],
                'action_note': self._action_note,
                'last_export': self._last_export,
            },
            'timeline': list(self.timeline),
            'events': list(self.events),
            'crashes': recent_crashes,
            'session_comparison': {
                'locations': _session_list(self.session_by_location),
                'activities': _session_list(self.session_by_activity),
                'ships': _session_list(self.session_by_ship),
            },
            'comparison': comparison,
        }

    def close(self):
        self.ledger.save(force=True)
        self.sensors.close()
