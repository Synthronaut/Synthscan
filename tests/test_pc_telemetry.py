import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from crash_monitor import CrashMonitor, explain_crash, parse_build_info, parse_crash_log_text
from frame_telemetry import FrameWindow
from hud_appearance import render_original_bar
from native_bridge import ribbon_snapshot
from pc_telemetry import (
    HardwareSensorReader,
    TelemetryLedger,
    TelemetryMonitor,
    classify_bottleneck,
    derive_activity,
    load_telemetry_preferences,
)
from tools.setup_telemetry_task import build_task_xml


class PcTelemetryTests(unittest.TestCase):
    def test_hardware_sensor_reader_samples_system_metrics(self):
        reader = HardwareSensorReader()
        try:
            first = reader.sample(None, now=100.0)
            second = reader.sample(None, now=101.0)
            self.assertIn('ram_total_mb', second)
            self.assertGreater(second['ram_total_mb'], 0)
            self.assertIn('cpu_cores', second)
            self.assertGreaterEqual(second['cpu_cores'], 1)
            self.assertIsNotNone(first)
        finally:
            reader.close()

    def test_bottleneck_and_activity_classification(self):
        self.assertEqual(classify_bottleneck({'sc_pid': None}), 'Idle')
        self.assertEqual(classify_bottleneck({'sc_pid': 10, 'vram_pct': 95.0}), 'VRAM Pressure')
        self.assertEqual(classify_bottleneck({'sc_pid': 10, 'ram_pct': 93.0}), 'RAM Pressure')
        self.assertEqual(
            classify_bottleneck({'sc_pid': 10, 'frametime_avg_ms': 16.0, 'gpu_busy_ms': 14.5, 'gpu_pct': 95.0}),
            'GPU-Bound',
        )
        self.assertEqual(
            classify_bottleneck({'sc_pid': 10, 'frametime_avg_ms': 20.0, 'gpu_busy_ms': 9.0, 'gpu_pct': 52.0}),
            'CPU-Bound',
        )
        self.assertEqual(derive_activity(False, None, False, {}, ''), 'Game Closed')
        self.assertEqual(derive_activity(True, 'tok', True, {}, 'ORISON'), 'Loading Screen')
        self.assertEqual(derive_activity(True, 'tok', False, {'state': 'QUANTUM'}, 'ORISON'), 'Quantum Travel')
        self.assertEqual(derive_activity(True, 'tok', False, {}, 'SERAPHIM STATION'), 'Station Ops')

    def test_ledger_rollups_persist_and_export_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            ledger = TelemetryLedger(directory)
            ledger.record({
                't': 100.0, 'sc_pid': 42, 'loc': 'ORISON', 'act': 'Landing Zone', 'ship': 'Corsair',
                'fps': 40.0, 'fps_1pct': 28.0, 'cpu': 55.0, 'sc_cpu': 22.0,
                'gpu': 96.0, 'gpu_temp': 74, 'vram_mb': 8192.0, 'ram_mb': 24576.0,
                'sc_ram_mb': 16384.0, 'rtt': 42.0, 'io_mb_s': 12.5, 'bottleneck': 'GPU-Bound',
            }, patch='4.10.2')
            ledger.record({
                't': 101.0, 'sc_pid': 42, 'loc': 'SERAPHIM STATION', 'act': 'Station Ops', 'ship': 'Corsair',
                'fps': 72.0, 'fps_1pct': 54.0, 'cpu': 40.0, 'sc_cpu': 14.0,
                'gpu': 78.0, 'gpu_temp': 66, 'vram_mb': 6144.0, 'ram_mb': 22000.0,
                'sc_ram_mb': 14000.0, 'rtt': 38.0, 'io_mb_s': 2.0, 'bottleneck': 'Balanced',
            }, patch='4.10.2')
            ledger.add_snapshot('Orison Cloud Check', {
                't': 102.0, 'loc': 'ORISON', 'act': 'Landing Zone', 'ship': 'Corsair',
                'fps': 41.0, 'fps_1pct': 29.0, 'cpu': 54.0, 'gpu': 95.0,
                'vram_mb': 8192.0, 'sc_ram_mb': 16384.0, 'rtt': 41.0, 'bottleneck': 'GPU-Bound',
            }, patch='4.10.2')

            reloaded = TelemetryLedger(directory)
            summary = reloaded.summary()
            loc_names = {r['name']: r for r in summary['locations']}
            self.assertIn('ORISON', loc_names)
            self.assertIn('SERAPHIM STATION', loc_names)
            self.assertEqual(loc_names['ORISON']['avg_fps'], 40.0)
            self.assertEqual(loc_names['SERAPHIM STATION']['avg_fps'], 72.0)
            self.assertEqual(len(summary['snapshots']), 1)
            csv_text = reloaded.export_csv()
            self.assertIn('ORISON', csv_text)
            self.assertIn('SERAPHIM STATION', csv_text)
            reloaded.reset()
            self.assertEqual(reloaded.summary()['locations'], [])

    def test_monitor_tick_correlates_location_and_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('pc_telemetry.scheduled_task_installed', return_value=False), \
                 patch('pc_telemetry._user_in_perf_log_users', return_value=False):
                monitor = TelemetryMonitor(Path(tmp))
                try:
                    state = monitor.tick(
                        game_pids=[os.getpid()],
                        session_token='sess-1',
                        is_loading=False,
                        location='ORISON',
                        jurisdiction='Crusader Security',
                        shard_name='SOLAR FALCON',
                        region='US-EAST',
                        flight={'state': 'IN_FLIGHT', 'active_ship': 'Drake Corsair'},
                        frames={'client_fps': 52.4, 'fps_1pct_low': 36.2, 'frametime_avg_ms': 19.1, 'gpu_busy_ms': 17.2},
                        ping={'ping_ms': 44.5},
                        shard_group_members=198,
                        patch='4.10.2',
                        now=500.0,
                    )
                    self.assertEqual(state['context']['location'], 'ORISON')
                    self.assertEqual(state['context']['ship'], 'Drake Corsair')
                    self.assertEqual(state['context']['shard_group_members'], 198)
                    self.assertEqual(state['live']['fps'], 52.4)
                    self.assertEqual(state['live']['fps_1pct'], 36.2)
                    self.assertEqual(state['live']['rtt_ms'], 44.5)
                    self.assertEqual(state['sources']['presentmon'], 'capturing')
                    self.assertEqual(state['sources']['network_rtt'], 'capturing')
                    self.assertEqual(len(state['timeline']), 1)
                    self.assertEqual(len(state['session_comparison']['locations']), 1)
                finally:
                    monitor.close()

    def test_frame_window_computes_1pct_low_and_gpu_busy(self):
        window = FrameWindow(42, 10_000_000)
        for index in range(60):
            stamp = 100.0 + index / 60.0
            window.add({
                'ProcessID': '42',
                'SwapChainAddress': 'main',
                'QPCTime': str(round(stamp * 10_000_000)),
                'MsBetweenPresents': '16.67',
                'MsUntilRenderComplete': '12.50',
            }, stamp + 0.01)
        sample = window.sample(101.0, 201.0)
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample['frametime_avg_ms'], 16.67, places=1)
        self.assertAlmostEqual(sample['gpu_busy_ms'], 12.50, places=1)
        self.assertGreater(sample['fps_1pct_low'], 50.0)

    def test_task_xml_escapes_paths_cleanly(self):
        xml = build_task_xml(Path(r'C:\SynthScan\SynthScanHelper.exe'),
                             [r'C:\Python314\pythonw.exe', '-B', r'C:\SynthScan Test\tools\live_network_probe.py', '--seconds', '0'],
                             r'PC\Dev')
        self.assertIn('<RunLevel>HighestAvailable</RunLevel>', xml)
        self.assertIn(r'<Command>C:\SynthScan\SynthScanHelper.exe</Command>', xml)
        self.assertIn(r'<Arguments>C:\Python314\pythonw.exe -B "C:\SynthScan Test\tools\live_network_probe.py" --seconds 0</Arguments>', xml)

    def test_crash_parser_and_plain_language_explanations(self):
        binfo = parse_build_info(
            'Version: 4.10.2-live\n'
            'Build Changelist: 10023456\n'
            'Crash Digest: abcd1234\n'
            'Initial Crash Owner: Graphics\n'
            '<up>0h 42m 11s</><GFX-API>Vulkan</><GFX-Driver-Version>572.83</>\n'
        )
        parsed = parse_crash_log_text(
            'Cloud Imperium Games public crash handler\n'
            'Exception EXCEPTION_ACCESS_VIOLATION(0xC0000005) addr=0x00001234 digest=abcd1234\n'
            'Is fatal error: No\n'
            'Is GPU crash: No\n'
            'Is Timeout: No\n'
            'Is out of system memory: No\n'
            'Is out of video memory: No\n'
            'Process Memory Status: 12000MB working set size, 18000MB commit size (20000MB peak), 4000MB left to commit\n',
            binfo,
        )
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['exception_code'], '0xC0000005')
        self.assertEqual(parsed['renderer'], 'Vulkan')
        exp = explain_crash(parsed)
        self.assertEqual(exp['category'], 'Renderer Crash')
        self.assertIn('Graphics subsystem', exp['reason'])
        self.assertTrue(len(exp['suggestions']) >= 1)

        engine = explain_crash({
            'exception_name': 'STATUS_CRYENGINE_FATAL_ERROR',
            'exception_code': '0x2BADF00D',
            'fatal_message': 'Not enough storage reserved for thread safe container',
            'uptime': '2h 15m',
        })
        self.assertEqual(engine['category'], 'Engine Bug')
        self.assertIn('client bug', engine['reason'])

        oom = explain_crash({'is_oom_vram': True, 'renderer': 'Vulkan'})
        self.assertEqual(oom['category'], 'VRAM Exhaustion')
        sys_oom = explain_crash({'is_oom_system': True, 'process_commit_mb': 28672, 'commit_left_mb': 120})
        self.assertEqual(sys_oom['category'], 'System Memory')

    def test_crash_monitor_scans_folders_detects_ungraceful_exit_and_clears(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / 'data'
            data_dir.mkdir()
            sc_local = root / 'sc_local'
            (sc_local / 'crashes').mkdir(parents=True)
            game_dir = root / 'game'
            (game_dir / 'logbackups').mkdir(parents=True)
            (sc_local / 'crashes' / 'build.info').write_text(
                'Version: 4.10.2\nInitial Crash Owner: Graphics\n<GFX-API>Vulkan</>\n<up>0h 12m</>\n',
                encoding='utf-8',
            )
            (sc_local / 'crashes' / 'game.log').write_text(
                'Cloud Imperium Games public crash handler\n'
                'Exception EXCEPTION_ACCESS_VIOLATION(0xC0000005) addr=0x7ff0 digest=deadbeef\n'
                'Is fatal error: No\nIs GPU crash: No\nIs Timeout: No\n'
                'Is out of system memory: No\nIs out of video memory: No\n',
                encoding='utf-8',
            )
            (game_dir / 'Game.log').write_text('<2026-11-19T10:00:00Z> Booted\n<2026-11-19T10:05:00Z> Loaded Lorville\n', encoding='utf-8')
            cm = CrashMonitor(data_dir, game_dir=game_dir)
            cm.local_sc = sc_local
            with patch('crash_monitor._query_windows_crash_event', return_value=None):
                crashes = cm.tick(True, live_context={'location': 'Lorville', 'gpu_temp_c': 71}, now=1000.0)
                self.assertEqual(len(crashes), 1)
                self.assertEqual(crashes[0]['digest'], 'deadbeef')
                # Simulate game closing unexpectedly without clean exit marker or crash handler
                crashes = cm.tick(False, live_context={'location': 'Lorville', 'gpu_temp_c': 71}, now=1002.0)
                self.assertEqual(len(crashes), 2)
                self.assertEqual(crashes[-1]['category'], 'Unexpected Exit')
                cm.clear()
                self.assertEqual(cm.crashes, [])

    def test_preferences_and_hud_alert_hide_and_rounding(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            with patch('pc_telemetry.scheduled_task_installed', return_value=False), \
                 patch('pc_telemetry._user_in_perf_log_users', return_value=False):
                monitor = TelemetryMonitor(data_dir, game_dir=data_dir)
                try:
                    monitor.set_preference('show_hud_net_rtt', False)
                    monitor.set_preference('card_net_io', False)
                    loaded = load_telemetry_preferences(data_dir)
                    self.assertFalse(loaded['show_hud_net_rtt'])
                    self.assertFalse(loaded['visible_cards']['net_io'])
                    self.assertTrue(loaded['show_hud_fps'])
                finally:
                    monitor.close()

        snap = ribbon_snapshot({
            'owner_pid': 1, 'written_at': 10,
            'sessions': [{'token': 'a', 'locations': [{'name': 'big'}]}],
        })
        self.assertNotIn('locations', snap['sessions'][0])

        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 100, 16)
        canvas.find_all.return_value = (1, 2)
        hud = SimpleNamespace(
            state={
                'connection_status': 'connected',
                'session_token': 'tok',
                'game_running': True,
                'ping_ms': 202.7,
                'client_fps': 60.2,
                'metric_meta': {'ping_ms': {'source': 'game_udp_ping_pong'}},
                'health': {},
            },
            bar_canvas=canvas,
            bar_width=1400,
            BAR_HEIGHT=24,
            compact=True,
            hide_hud_alerts=True,
            notification_history=object(),
            notifications_history=[{'id': 'n1', 'title': 'Hi'}],
        )
        render_original_bar(hud)
        texts = [str(call.kwargs.get('text', '')) for call in canvas.create_text.call_args_list]
        self.assertIn('202.7ms', texts)
        self.assertFalse(any('ALERTS:' in t for t in texts), texts)


if __name__ == '__main__':
    unittest.main()
