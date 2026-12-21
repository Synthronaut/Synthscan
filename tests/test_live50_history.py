from pathlib import Path
import tempfile
import unittest

from flight_tracker import FlightTracker
from session_store import ServerLogManager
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
