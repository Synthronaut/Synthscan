import tempfile
import unittest
from pathlib import Path

from telemetry_change_journal import TelemetryChangeJournal


class TelemetryChangeJournalTests(unittest.TestCase):
    def test_change_splits_metrics_and_crashes_by_observation_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = TelemetryChangeJournal(Path(tmp))
            journal.record_sample({'t': 100, 'fps': 40, 'fps_1pct': 22, 'ft_ms': 25, 'rtt': 50}, True, '5.0.0')
            old_id = journal.summary()['configurations'][0]['id']
            change = journal.add_change('Graphics renderer', 'Vulkan', 'DirectX 11', at=101, patch='5.0.0')
            journal.record_sample({'t': 102, 'fps': 60, 'fps_1pct': 38, 'ft_ms': 16, 'rtt': 42}, True, '5.0.0')
            journal.observe_crashes([{'id': 'old-crash', 'at': 100.5}, {'id': 'new-crash', 'at': 101.5}])

            summary = journal.summary()
            self.assertEqual(change['from_period_id'], old_id)
            self.assertEqual(summary['configurations'][0]['label'], 'Graphics renderer: DirectX 11')
            self.assertEqual(summary['configurations'][1]['label'], 'Graphics renderer: Vulkan')
            self.assertEqual(summary['configurations'][0]['avg_fps'], 60)
            self.assertEqual(summary['configurations'][0]['avg_1pct_fps'], 38)
            self.assertEqual(summary['configurations'][0]['crashes'], 1)
            self.assertEqual(summary['configurations'][1]['crashes'], 1)
            self.assertIsNone(summary['configurations'][0]['crashes_per_hour'])

            restored = TelemetryChangeJournal(Path(tmp))
            self.assertEqual(restored.summary()['changes'][0]['after'], 'DirectX 11')
            self.assertEqual(restored.summary()['configurations'][0]['avg_frametime_ms'], 16)

    def test_invalid_change_is_not_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = TelemetryChangeJournal(Path(tmp))
            with self.assertRaises(ValueError):
                journal.add_change('Graphics renderer', 'Vulkan', '', at=100)
            self.assertEqual(journal.summary()['changes'], [])


if __name__ == '__main__':
    unittest.main()
