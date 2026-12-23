"""Tests for zero-background Event 4688 launch trigger and single-exe helper routing."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from app_lifecycle import helper_command
import native_control
from native_control import active_session_present
from tools.setup_launch_trigger import build_event_subscription, build_trigger_task_xml, discover_trigger_targets


class LaunchTriggerTests(unittest.TestCase):
    def test_event_subscription_uses_exact_event_4688_and_target_paths(self):
        xml_sub = build_event_subscription([
            Path(r'C:\Program Files\Roberts Space Industries\RSI Launcher\RSI Launcher.exe'),
            Path(r'E:\StarCitizen\LIVE\Bin64\StarCitizen.exe'),
        ])
        self.assertIn('EventID=4688', xml_sub)
        self.assertIn("Data[@Name='NewProcessName']", xml_sub)
        self.assertIn(r"Data='C:\Program Files\Roberts Space Industries\RSI Launcher\RSI Launcher.exe'", xml_sub)
        self.assertIn(r"Data='E:\StarCitizen\LIVE\Bin64\StarCitizen.exe'", xml_sub)

    def test_task_xml_uses_interactive_least_privilege_and_ignore_new(self):
        xml = build_trigger_task_xml(
            Path(r'C:\Users\Dev\AppData\Local\Programs\SynthScan\SynthScan.exe'),
            ['--watch-active'],
            Path(r'C:\Users\Dev\AppData\Local\Programs\SynthScan'),
            r'PC\Dev',
            [Path(r'C:\Program Files\Roberts Space Industries\RSI Launcher\RSI Launcher.exe')],
        )
        self.assertIn('<LogonType>InteractiveToken</LogonType>', xml)
        self.assertIn('<RunLevel>LeastPrivilege</RunLevel>', xml)
        self.assertIn('<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>', xml)
        self.assertIn(r'<Command>C:\Users\Dev\AppData\Local\Programs\SynthScan\SynthScan.exe</Command>', xml)
        self.assertIn('<Arguments>--watch-active</Arguments>', xml)
        self.assertIn('&lt;QueryList&gt;', xml)

    def test_helper_command_prefers_synthscan_exe_over_helper_or_pythonw(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            synth = folder / 'SynthScan.exe'
            helper = folder / 'SynthScanHelper.exe'
            synth.write_bytes(b'MZ')
            helper.write_bytes(b'MZ')
            cmd = helper_command('native_control.py', '--status', native=synth)
            self.assertEqual(cmd[0], str(synth))
            self.assertEqual(cmd[1], '--py')
            self.assertTrue(cmd[-1] == '--status')

    def test_trigger_mode_targets_only_the_selected_executable_family(self):
        launcher = Path(r'C:\RSI\RSI Launcher.exe')
        game = Path(r'E:\LIVE\Bin64\StarCitizen.exe')
        with patch('tools.setup_launch_trigger.discover_rsi_launcher', return_value=[launcher]), \
             patch('tools.setup_launch_trigger.discover_game_executables', return_value=[game]):
            self.assertEqual(discover_trigger_targets(Path('.'), 'launcher'), [launcher])
            self.assertEqual(discover_trigger_targets(Path('.'), 'game'), [game])
            self.assertEqual(discover_trigger_targets(Path('.'), 'off'), [])

    def test_active_launcher_waits_for_game_then_game_exit_ends_session(self):
        self.assertTrue(active_session_present([], [100], False))
        self.assertTrue(active_session_present([200], [100], True))
        self.assertFalse(active_session_present([], [100], True))
        self.assertFalse(active_session_present([], [], False))

    def test_auto_launch_choice_persists_and_off_removes_trigger(self):
        with tempfile.TemporaryDirectory() as d, \
             patch.object(native_control, 'DATA', Path(d)), \
             patch('tools.setup_launch_trigger.install_trigger') as install, \
             patch('tools.setup_launch_trigger.uninstall_trigger') as uninstall:
            native_control.configure_auto_launch('game')
            install.assert_called_once_with(Path(d), 'game')
            self.assertEqual(json.loads((Path(d) / 'auto_launch_mode.json').read_text())['mode'], 'game')
            native_control.configure_auto_launch('off')
            uninstall.assert_called_once_with(Path(d))
            self.assertEqual(json.loads((Path(d) / 'auto_launch_mode.json').read_text())['mode'], 'off')

    def test_enabling_during_an_active_game_starts_the_session_helper_once(self):
        with tempfile.TemporaryDirectory() as d, \
             patch.object(native_control, 'DATA', Path(d)), \
             patch.object(native_control, 'game_process_ids', return_value={200}), \
             patch.object(native_control, 'launcher_process_ids', return_value=set()), \
             patch.object(native_control, 'start_active_watcher') as spawn, \
             patch('tools.setup_launch_trigger.install_trigger'):
            native_control.configure_auto_launch('game')
            spawn.assert_called_once()


if __name__ == '__main__':
    unittest.main()
