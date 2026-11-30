"""Tests for zero-background Event 4688 launch trigger and single-exe helper routing."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app_lifecycle import helper_command
from tools.setup_launch_trigger import build_event_subscription, build_trigger_task_xml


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


if __name__ == '__main__':
    unittest.main()
