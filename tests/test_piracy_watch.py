import tempfile
import unittest
from unittest.mock import patch

from piracy_watch import ManualWaitTimer, PiracyReader


class ManualWaitTimerTests(unittest.TestCase):
    def test_timer_accumulates_only_while_running(self):
        timer = ManualWaitTimer()
        timer.session('join-a')
        timer.command('toggle_wait', 100)
        self.assertEqual(timer.view(115)['waiting_s'], 15)
        timer.command('toggle_wait', 120)
        self.assertEqual(timer.view(150)['waiting_s'], 20)
        self.assertFalse(timer.view(150)['waiting_active'])

    def test_reset_and_session_change_clear_timer(self):
        timer = ManualWaitTimer()
        timer.session('join-a')
        timer.command('toggle_wait', 100)
        timer.command('reset_wait', 110)
        self.assertEqual(timer.view(115)['waiting_s'], 5)
        timer.session('join-b')
        self.assertEqual(timer.view(115)['waiting_s'], 0)
        self.assertFalse(timer.view(115)['waiting_active'])

    def test_piracy_view_has_no_retired_population_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            reader = PiracyReader(folder)
            with patch.object(reader.flight, 'tick', return_value={}):
                view = reader.tick(True, 'join-a', now=100)
            self.assertEqual(view['source'], 'Game logs and manual timer')
            self.assertFalse({'metrics', 'shard_pop', 'srv_pop', 'delta_5m', 'delta_15m'} & set(view))


if __name__ == '__main__':
    unittest.main()
