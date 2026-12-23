from pathlib import Path
import tempfile
import unittest

from flight_tracker import FlightTracker
from session_store import ServerLogManager
from session_timeline import shard_performance_index
from mining_planner import MiningPlanner


class Live50Tests(unittest.TestCase):
    def test_repeated_and_prior_join_frames_do_not_change_history(self):
        with tempfile.TemporaryDirectory() as directory:
            book = ServerLogManager(Path(directory)/'server_log.json')
            visit = book.start_new_session('us', 'live', '123', joined_at=100)
            for at in [99, 100, 100, 110]:
                book.record_live_frame(dict(connected=True, observed_at=at, server_fps=20, location=str(at)),
                                       dict(observed_at=at, ping_ms=40), 100, 101)
            self.assertEqual(visit['telemetry']['sfps_samples'], 1)
            self.assertEqual(visit['telemetry']['ping_samples'], 1)
            self.assertEqual([loc['name'] for loc in visit['locations']], ['100'])

    def test_server_and_pc_metrics_are_kept_separately_per_visit(self):
        with tempfile.TemporaryDirectory() as directory:
            book = ServerLogManager(Path(directory)/'server_log.json')
            visit = book.start_new_session('us', 'live', '123', joined_at=100)
            frame = dict(connected=True, observed_at=100.2, server_fps=22, client_fps=48,
                         ping_ms=38, loss_pct=0.5, bwin_kbps=12, bwout_kbps=4,
                         client_frame_ms=20, server_min_frame_ms=35, server_max_frame_ms=50,
                         server_hitch_count=3)
            book.record_live_frame(frame, dict(ping_ms=38, observed_at=100.2), 100, 101)
            frame.update(observed_at=100.8, server_fps=24, client_fps=52, ping_ms=42)
            book.record_live_frame(frame, dict(ping_ms=42, observed_at=100.8), 100, 101)
            book.record_pc_sample(dict(fps=50, fps_1pct=30, cpu_pct=55, gpu_pct=80,
                                       ram_used_mb=16000, vram_used_mb=12000), observed_at=101)
            self.assertEqual(visit['telemetry']['sfps_samples'], 1)
            self.assertEqual(visit['telemetry']['avg_sfps'], 22)
            self.assertEqual(visit['telemetry']['client_fps_samples'], 1)
            self.assertEqual(visit['telemetry']['avg_client_fps'], 48)
            self.assertEqual(visit['telemetry']['avg_ping'], 38)
            self.assertEqual(visit['telemetry']['server_hitch_count_peak'], 3)
            self.assertEqual(visit['telemetry']['avg_pc_fps'], 50)
            self.assertEqual(visit['telemetry']['avg_pc_cpu_pct'], 55)

    def test_shard_history_uses_sample_weighted_visit_averages(self):
        sessions = [
            {'full_shard_id': 'pub_us_live_123', 'telemetry': {'avg_sfps': 20, 'sfps_samples': 10}},
            {'full_shard_id': 'pub_us_live_123', 'telemetry': {'avg_sfps': 30, 'sfps_samples': 30}},
            {'full_shard_id': 'pub_us_live_456', 'telemetry': {'avg_sfps': 10, 'sfps_samples': 5}},
        ]
        stats = shard_performance_index(sessions)
        self.assertEqual(stats['pub_us_live_123']['visits'], 2)
        self.assertEqual(stats['pub_us_live_123']['server_fps'], {'average': 27.5, 'samples': 40})
        self.assertEqual(stats['pub_us_live_456']['server_fps'], {'average': 10.0, 'samples': 5})

    def test_other_actor_death_does_not_create_pilot_loss(self):
        with tempfile.TemporaryDirectory() as directory:
            tracker = FlightTracker(Path(directory), player_id='42')
            tracker.feed(b"<2026-12-21T03:17:15.949Z> <[ActorState] Dead> Actor 'Other' [77] destroyed vehicle\n")
            self.assertFalse(tracker.combat_events)

    def test_shipping_deposit_table(self):
        data = MiningPlanner(Path(__file__).resolve().parents[1]/'data/mining_presets.json')
        self.assertEqual(str(data.data['provenance']['build']['RequestedP4ChangeNum']), '13468618')
        self.assertFalse(data.data['provenance']['failures'])
        self.assertEqual((len(data.locations), len(data.compositions)), (46,56))
