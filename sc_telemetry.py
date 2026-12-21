"""Star Citizen 5.0 local gRPC Game Telemetry client.

Connects to the game client's local gRPC server (127.0.0.1:2942) when
enabled with a passphrase and exposes the latest non-obvious server, network,
shard, location, and session metrics for SynthScan's HUDs and services.
"""
import json
import logging
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
DEFAULT_ENDPOINT = "127.0.0.1:2942"
STALE_AFTER_SEC = 5.0

LOG = logging.getLogger(__name__)


def _ensure_grpc_paths():
    for rel in ("third_party/python_services", "third_party/sc_telemetry"):
        p = str(ROOT / rel)
        if p not in sys.path:
            sys.path.insert(0, p)


def load_passphrase(data_dir=None):
    """Load the Star Citizen Game Telemetry passphrase from profile or config."""
    candidates = []
    if data_dir:
        candidates.append(Path(data_dir) / "sc_telemetry.json")
    candidates.append(ROOT / "data" / "sc_telemetry.json")
    candidates.append(ROOT / "config.json")
    for path in candidates:
        try:
            if not path.is_file():
                continue
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                continue
            val = raw.get("passphrase") or raw.get("sc_telemetry_passphrase") or ""
            if isinstance(val, str) and val.strip():
                return val.strip()
        except (OSError, ValueError, TypeError):
            continue
    return ""


def save_passphrase(data_dir, passphrase):
    """Persist the Star Citizen Game Telemetry passphrase in the profile folder."""
    target = Path(data_dir) / "sc_telemetry.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"passphrase": str(passphrase or "").strip(), "updated_at": time.time()}
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def extract_snapshot(frame, observed_at=None):
    """Extract server, network, shard, and location metrics from a TelemetryStreamResponse."""
    now = time.time() if observed_at is None else observed_at
    out = {
        "observed_at": now,
        "sequence": int(getattr(frame.header, "sequence", 0)) if frame.HasField("header") else 0,
        "game_time_unix_ms": int(getattr(frame.header, "game_time_unix_ms", 0)) if frame.HasField("header") else 0,
    }
    if frame.HasField("game"):
        g = frame.game
        out["game_state"] = int(g.state)
        out["menu_open"] = bool(g.menu_open)
        out["game_mode"] = str(g.game_mode or "")
        if g.HasField("debug"):
            d = g.debug
            if d.fps > 0:
                out["client_fps"] = round(float(d.fps), 1)
            if d.universe_time_unix_ms:
                out["universe_time_unix_ms"] = int(d.universe_time_unix_ms)
            if d.HasField("shard_id") and d.shard_id:
                out["shard_id"] = str(d.shard_id)
            if d.HasField("shard_name") and d.shard_name:
                out["shard_name"] = str(d.shard_name)
            if d.HasField("network"):
                net = d.network
                out["ping_ms"] = round(float(net.ping_ms), 1)
                out["loss_pct"] = round(float(net.packet_loss_percent), 2)
                out["bwin_kbps"] = round(float(net.bits_per_second_in) / 1000.0, 1)
            if d.HasField("server"):
                srv = d.server
                out["server_fps"] = round(float(srv.fps), 1)
                out["server_hitch_count"] = int(srv.hitch_count)
    if frame.HasField("actor"):
        st = frame.actor.state
        if st.player_name:
            out["player_name"] = str(st.player_name)
            # Proto3 scalar defaults on an empty/menu actor are not wallet samples.
            if getattr(st, "locomotion", 0) and getattr(st, "uec_balance", -1) >= 0:
                out["credit_balance"] = int(st.uec_balance)
        out["crime_stat"] = int(st.crime_stat)
        if st.HasField("location"):
            loc = st.location
            names = [place.display_name for place in loc.hierarchy if place.display_name]
            if names:
                out["location"] = names[-1]
                out["location_path"] = names
            if loc.jurisdiction.display_name:
                out["jurisdiction"] = loc.jurisdiction.display_name
            out["armistice_zone"] = loc.armistice_zone
        if st.HasField("tracked_contract") and st.tracked_contract.HasField("details"):
            details = st.tracked_contract.details
            out["contract"] = dict(title=details.title, giver=details.giver_name,
                                   objective=details.current_objective.text,
                                   completed=details.objectives_completed, total=details.objectives_total)
        if frame.actor.HasField("vitals"):
            vitals = frame.actor.vitals
            out["vitals"] = {key: dict(current=value.current, maximum=value.max)
                             for field, value in vitals.ListFields()
                             if (key := field.name) in ("health", "oxygen", "hunger", "thirst", "body_temperature")}
    if frame.HasField("vehicle") and frame.vehicle.HasField("state"):
        vehicle = frame.vehicle.state
        out["vehicle"] = dict(name=vehicle.name, health=vehicle.health)
        if vehicle.HasField("shields"):
            out["vehicle"]["shields"] = vehicle.shields.level
    return out


class GameTelemetryClient:
    """Background reader for Star Citizen's local gRPC telemetry stream."""

    def __init__(self, data_dir=None, endpoint=DEFAULT_ENDPOINT, passphrase=None):
        self.data_dir = Path(data_dir) if data_dir else None
        self.endpoint = endpoint
        self._explicit_passphrase = passphrase
        self._lock = threading.Lock()
        self._latest = {}
        self._status = "idle"
        self._error = ""
        self._stop = threading.Event()
        self._thread = None
        self._channel = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="sc-telemetry", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        with self._lock:
            channel = self._channel
        if channel is not None:
            channel.close()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def snapshot(self, now=None):
        now = time.time() if now is None else now
        with self._lock:
            snap = dict(self._latest)
            status = self._status
            error = self._error
        if not snap or (now - float(snap.get("observed_at", 0))) > STALE_AFTER_SEC:
            return {"connected": False, "status": status, "error": error}
        snap["connected"] = True
        snap["status"] = status
        return snap

    def _run(self):
        try:
            _ensure_grpc_paths()
            import grpc
            from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc
        except Exception as exc:
            with self._lock:
                self._status = "unavailable"
                self._error = str(exc)
            return

        while not self._stop.is_set():
            phrase = self._explicit_passphrase if self._explicit_passphrase is not None else load_passphrase(self.data_dir)
            if not phrase:
                with self._lock:
                    self._status = "no_passphrase"
                    self._error = ""
                self._stop.wait(2.0)
                continue

            channel = None
            try:
                channel = grpc.insecure_channel(self.endpoint)
                with self._lock:
                    self._channel = channel
                if self._stop.is_set():
                    break
                stub = api_pb2_grpc.GameTelemetryServiceStub(channel)
                meta = [("authorization", f"Bearer {phrase}")]
                with self._lock:
                    self._status = "connecting"
                    self._error = ""
                for frame in stub.TelemetryStream(api_pb2.TelemetryStreamRequest(), metadata=meta):
                    if self._stop.is_set():
                        break
                    snap = extract_snapshot(frame)
                    with self._lock:
                        self._latest = snap
                        self._status = "connected"
                        self._error = ""
            except grpc.RpcError as exc:
                code = exc.code()
                with self._lock:
                    self._status = "auth_error" if code == grpc.StatusCode.UNAUTHENTICATED else "waiting"
                    self._error = str(exc.details() or code.name)
            except Exception as exc:
                with self._lock:
                    self._status = "error"
                    self._error = str(exc)
            finally:
                with self._lock:
                    self._latest = {}
                    self._channel = None
                    if self._status == "connected":
                        self._status = "waiting"
                if channel is not None:
                    try:
                        channel.close()
                    except Exception:
                        pass
            self._stop.wait(2.0)
