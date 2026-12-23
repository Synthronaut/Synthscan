"""Exercise the actual merge path without opening Tk or writing user records."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from hud_controller import TopTelemetryHUD
from hud_appearance import render_original_bar
from telemetry_core import EvidenceHealth, IncrementalGameLog, MetricStore, ShardHistory, utc_iso
from session_store import ServerLogManager


class HudMergeTests(unittest.TestCase):
    def setUp(self):
        frame_patch = patch('hud_controller.read_client_fps', return_value=None)
        frame_patch.start()
        self.addCleanup(frame_patch.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.now = time.time()
        self.clock = lambda: self.now
        self.path = self.root / "Game.log"
        self.path.write_text(self.join(self.now))
        hud = TopTelemetryHUD.__new__(TopTelemetryHUD)
        hud.log_reader = IncrementalGameLog(self.path)
        hud.shard_tracker = ShardHistory(self.root / "shard_history.json", self.clock)
        hud.server_logger = ServerLogManager(self.root / "server_log.json", clock=self.clock)
        hud.metric_store = MetricStore()
        hud.health_evaluator = EvidenceHealth(self.clock)
        hud.medical_imprint = "USER PROVIDED"
        hud.on_health_alert_cb = None
        hud._server_identity = None
        hud.state = {}
        self.hud = hud
        self.update()

    def tearDown(self):
        self.directory.cleanup()

    def join(self, at):
        return f"<{utc_iso(at)}> [Notice] <Join PU> address[192.0.2.1] port[64000] shard[pub_use1b_100_020]\n"

    def update(self, sample=None, running=True):
        with patch("hud_controller.time.time", self.clock):
            self.hud.update_from_image_and_logs(redraw=False, game_running=running)

    def append(self, value):
        with self.path.open("a") as stream:
            stream.write(value)

    def test_no_telemetry_does_not_become_healthy(self):
        self.assertEqual(self.hud.state["health"]["status"], "UNKNOWN")
        self.assertIsNone(self.hud.state["ping_ms"])
        self.assertNotIn("shard_pop", self.hud.state)

    def test_disconnect_clears_visible_and_historical_active_state(self):
        self.append("Connection closed\n")
        self.update()
        self.assertEqual(self.hud.state["shard_id"], "--")
        self.assertIsNone(self.hud.state["server_fps"])
        self.assertIsNone(self.hud.server_logger.get_active_session())

    def test_game_exit_clears_without_needing_a_final_log_event(self):
        self.update(running=False)
        self.assertFalse(self.hud.state["session_token"])
        self.assertIsNone(self.hud.server_logger.get_active_session())

    def test_old_mining_result_is_cleared_on_session_change(self):
        self.hud.mining = dict(signature=3170,session_token=self.hud.state['session_token'])
        self.now += 1
        self.append(self.join(self.now))
        self.update()
        self.assertIsNone(self.hud.mining)

    def test_starting_companion_with_game_closed_does_not_create_a_join(self):
        self.hud.log_reader = IncrementalGameLog(self.path)
        self.hud.server_logger = ServerLogManager(self.root / "closed-game-sessions.json", clock=self.clock)
        self.update(running=False)
        self.assertEqual(self.hud.server_logger.sessions, [])
        self.assertEqual(self.hud.log_reader.last_pos, 0)

    def test_disabling_hud_does_not_disable_collection(self):
        self.hud.enabled = False
        self.append(f"<{utc_iso(self.now)}> Server FPS 10.0\n")
        self.update()
        self.assertEqual(self.hud.state["server_fps"], 10)

    def test_screen_capture_parser_has_been_removed(self):
        self.assertFalse(hasattr(self.hud, 'parse_captured_image_background'))
        self.assertFalse(hasattr(self.hud, 'get_capture_rect'))

    def rendered_text(self):
        """Inspect the real canvas output, without showing a window."""
        from tests.gui_guard import require_game_closed
        require_game_closed()
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            self.hud.bar_canvas = tk.Canvas(root)
            self.hud.bar_width = 1680
            self.hud.BAR_HEIGHT = 24
            self.hud.compact = True
            self.hud._last_rendered_key = None
            render_original_bar(self.hud)
            return [self.hud.bar_canvas.itemcget(item, "text")
                    for item in self.hud.bar_canvas.find_all()
                    if self.hud.bar_canvas.type(item) == "text"]
        finally:
            root.destroy()
            self.hud.bar_canvas = None

    def test_missing_metrics_are_explicit_and_manual_medical_note_is_not_displayed(self):
        # A reader can retain a historical count after the metric store expires.
        self.hud.log_reader.entities = 98765
        texts = self.rendered_text()
        combined = " | ".join(texts)
        self.assertIn("PING:", combined)
        self.assertIn("SRV FPS: --", combined)
        for unavailable in ("ENT:", "POP:", "HEALTH:",
                            "PU: ONLINE", "MED:", "USER PROVIDED", "98,765"):
            self.assertNotIn(unavailable, combined)
        self.assertIn("SHARD 020", combined)

    def test_expired_metrics_keep_fixed_slots_without_stale_values(self):
        sample = {'ping_ms': 25, 'source': 'game_udp_ping_pong', 'observed_at': self.now}
        with patch('hud_controller.read_network_ping', return_value=sample):
            self.update()
        texts = self.rendered_text()
        self.assertIn("NET RTT:", texts)
        self.assertNotIn("ENT:", texts)
        self.assertIn("25.0ms", texts)
        self.now += 6
        with patch('hud_controller.read_network_ping', return_value=None):
            self.update()
        combined = " | ".join(self.rendered_text())
        self.assertIn("NET RTT:", combined)
        self.assertIn("--", combined)
        self.assertNotIn("25.0ms", combined)
        self.assertIn("SRV FPS: --", combined)

    def test_unverified_connection_warning_is_not_shown_as_a_live_health_claim(self):
        self.hud.state["health"] = self.hud.health_evaluator.evaluate(
            is_in_server=True, connection_status="recovering")
        self.assertNotIn("SERVER RECOVERING", self.rendered_text())

    def test_packet_latency_reaches_canvas_with_its_source_label(self):
        sample = {'ping_ms': 12.5, 'source': 'game_udp_ping_pong', 'observed_at': self.now}
        with patch('hud_controller.read_network_ping', return_value=sample):
            self.update()
        texts = self.rendered_text()
        self.assertIn('NET RTT:', texts)
        self.assertIn('12.5ms', texts)
        self.assertNotIn('PING:', texts)
        self.now += 6
        with patch('hud_controller.read_network_ping', return_value=None):
            self.update()
        self.assertIn('NET RTT:', self.rendered_text())
        self.assertNotIn('12.5ms', self.rendered_text())

    def test_player_fps_has_an_independent_visible_field(self):
        sample = {'client_fps': 60, 'source': 'presentmon_application_presents', 'observed_at': self.now}
        with patch('hud_controller.read_client_fps', return_value=sample):
            self.update()
        texts = self.rendered_text()
        self.assertIn('PLAYER FPS:', texts)
        self.assertIn('60', texts)
        self.assertTrue(any(text.startswith('SRV FPS: --') for text in texts))


if __name__ == "__main__":
    unittest.main()
