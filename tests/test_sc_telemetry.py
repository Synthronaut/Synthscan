import tempfile
import subprocess
import sys
import time
import unittest
from pathlib import Path

from companion_features import CompanionStore
from sc_telemetry import extract_snapshot, load_passphrase, save_passphrase


class _Msg:
    def __init__(self, fields=None, **kwargs):
        self._fields = set(fields or ())
        for k, v in kwargs.items():
            setattr(self, k, v)

    def HasField(self, name):
        return name in self._fields


class ScTelemetryTests(unittest.TestCase):
    def test_grpcio_wheel_is_loaded_before_service_proto_path(self):
        root = Path(__file__).resolve().parents[1]
        code = ('from sc_telemetry import _ensure_grpc_paths; _ensure_grpc_paths(); '
                'import grpc; print(grpc.__file__)')
        result = subprocess.run([sys.executable, '-B', '-c', code], cwd=root,
                                check=True, capture_output=True, text=True)
        self.assertNotIn(str(root / 'third_party' / 'python_services' / 'grpc').casefold(),
                         result.stdout.casefold())

    def test_passphrase_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            save_passphrase(tmp, "juniper-tundra-triton")
            self.assertEqual(load_passphrase(tmp), "juniper-tundra-triton")

    def test_live_schema(self):
        from sc_telemetry import _ensure_grpc_paths
        _ensure_grpc_paths()
        from sc.game.telemetry.v1.api_pb2 import TelemetryStreamResponse
        frame = TelemetryStreamResponse()
        state = frame.actor.state
        state.uec_balance = 123456
        self.assertNotIn('credit_balance', extract_snapshot(frame))
        state.player_name = 'Test'
        state.locomotion = 1
        self.assertEqual(extract_snapshot(frame)['credit_balance'], 123456)
        state.uec_balance = 0
        self.assertEqual(extract_snapshot(frame)['credit_balance'], 0)
        state.location.hierarchy.add(display_name="Nyx")
        state.location.hierarchy.add(display_name="Levski")
        state.location.jurisdiction.display_name = "Test"
        state.tracked_contract.details.current_objective.text = "Deliver"
        frame.actor.vitals.health.current = 78
        frame.actor.environment.external_temperature = -24.5
        frame.actor.environment.ambient_radiation_rate = 0.0125
        frame.actor.environment.breathable_atmosphere = False
        frame.vehicle.state.shields.level = 0.5
        snap = extract_snapshot(frame)
        self.assertEqual(snap["location"], "Levski")
        self.assertEqual(snap["jurisdiction"], "Test")
        self.assertEqual(snap["vitals"]["health"]["current"], 78)
        self.assertEqual(snap["environment"]["external_temperature_c"], -24.5)
        self.assertAlmostEqual(snap["environment"]["ambient_radiation_rate"], 0.0125, places=6)
        self.assertFalse(snap["environment"]["breathable_atmosphere"])
        self.assertEqual(snap["contract"]["objective"], "Deliver")
        self.assertEqual(snap["vehicle"]["shields"], 0.5)
        state.location.Clear()
        self.assertNotIn("location", extract_snapshot(frame))

    def test_extract_snapshot_debug_and_actor(self):
        frame = _Msg(
            fields={"header", "game", "actor"},
            header=_Msg(sequence=42, game_time_unix_ms=1700000000000),
            game=_Msg(
                fields={"debug"},
                state=3,
                menu_open=False,
                game_mode="SC_Default",
                debug=_Msg(
                    fields={"shard_id", "shard_name", "network", "server"},
                    fps=87.4,
                    universe_time_unix_ms=1700000000000,
                    shard_id="pub_use1b_1234",
                    shard_name="us-east-1b-1234",
                    network=_Msg(ping_ms=34.2, packet_loss_percent=0.5, bits_per_second_in=256000, bits_per_second_out=64000),
                    server=_Msg(fps=29.8, hitch_count=1, min_frame_time_ms=30, max_frame_time_ms=55),
                    frame_time_ms=11.5, main_thread_ms=9.0, render_thread_ms=8.0, gpu_ms=7.0,
                ),
            ),
            actor=_Msg(
                state=_Msg(
                    fields={"location"},
                    player_name="SynthPilot",
                    crime_stat=0,
                    location=_Msg(hierarchy=[_Msg(display_name="Levski")],
                                  jurisdiction=_Msg(display_name="Nyx"), armistice_zone=True),
                )
            ),
        )
        snap = extract_snapshot(frame, observed_at=1000.0)
        self.assertEqual(snap["server_fps"], 29.8)
        self.assertEqual(snap["ping_ms"], 34.2)
        self.assertEqual(snap["loss_pct"], 0.5)
        self.assertEqual(snap["bwin_kbps"], 256.0)
        self.assertEqual(snap["bwout_kbps"], 64.0)
        self.assertEqual(snap["client_fps"], 87.4)
        self.assertEqual(snap["client_frame_ms"], 11.5)
        self.assertEqual(snap["main_thread_ms"], 9.0)
        self.assertEqual(snap["render_thread_ms"], 8.0)
        self.assertEqual(snap["gpu_ms"], 7.0)
        self.assertEqual(snap["server_min_frame_ms"], 30.0)
        self.assertEqual(snap["server_max_frame_ms"], 55.0)
        self.assertEqual(snap["shard_id"], "pub_use1b_1234")
        self.assertEqual(snap["shard_name"], "us-east-1b-1234")
        self.assertEqual(snap["location"], "Levski")
        self.assertEqual(snap["jurisdiction"], "Nyx")

    def test_prune_old_player_join_notices(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CompanionStore(Path(tmp) / "companion.json")
            now = time.time()
            store.notice("player_join", "Friend joined: Old", "detail", now=now - 90000)
            store.notice("player_join", "Friend joined: Recent", "detail", now=now - 60)
            store.notice("uex_buyer", "UEX Alert", "detail", now=now - 200000)
            kept = store.prune_notifications(now=now)
            titles = [n["title"] for n in kept]
            self.assertEqual(titles, ["Friend joined: Recent", "UEX Alert"])


if __name__ == "__main__":
    unittest.main()
