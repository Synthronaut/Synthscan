"""Star Citizen 5.0 local gRPC Game Telemetry client.

Connects to the game client's local gRPC server (127.0.0.1:2942) when
enabled with a passphrase and exposes the latest non-obvious server, network,
shard, location, and session metrics for SynthScan's HUDs and services.
"""
import base64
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
    # Resolve grpcio from the app runtime before exposing python_services.
    # That directory contains generated service protos plus a source-only
    # grpc package without grpc._cython.cygrpc; putting it first shadows the
    # compiled grpcio wheel and makes the telemetry stream unavailable.
    import grpc  # noqa: F401
    p = str(ROOT / "third_party/sc_telemetry")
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
            if isinstance(raw.get("protected"), str):
                from update_signing import protect
                return protect(base64.b64decode(raw["protected"], validate=True), decrypt=True).decode("utf8")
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
    from update_signing import protect
    blob = protect(str(passphrase or "").strip().encode("utf8"), description="SynthScan local telemetry")
    payload = {"protected": base64.b64encode(blob).decode("ascii"), "updated_at": time.time()}
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    return target


def enum_label(message, field, prefix):
    values = message.DESCRIPTOR.fields_by_name[field].enum_type.values_by_number
    value = values.get(getattr(message, field))
    return value.name.removeprefix(prefix).replace("_", " ") if value and value.number else ""


def vehicle_readings(state):
    values = {"name": state.name or state.class_name}
    if state.HasField("health"):
        values["health"] = state.health
    if state.HasField("shields"):
        values.update(shields=state.shields.level, faces=list(state.shields.faces))
    if state.HasField("master_mode"):
        values["mode"] = enum_label(state.master_mode, "mode", "VEHICLE_MASTER_MODE_")
    if state.HasField("quantum_travel"):
        qt = state.quantum_travel
        values.update(quantum=enum_label(qt, "state", "QUANTUM_TRAVEL_STATE_"),
                      destination=qt.destination.display_name, spool=qt.spool_ratio,
                      calibration=qt.calibration_ratio)
        for key in ("eta_seconds", "remaining_distance_m"):
            if qt.HasField(key):
                values[key] = getattr(qt, key)
    if state.HasField("power"):
        values["power"] = {f.name: getattr(state.power, f.name) for f in state.power.DESCRIPTOR.fields}
    if state.HasField("annunciators"):
        values["alerts"] = [field.name.upper() for field, value in state.annunciators.ListFields()
                            if enum_label(state.annunciators, field.name, "ANNUNCIATOR_STATE_").startswith(("MAJOR", "MINOR"))]
    flight = state.flight
    if flight.HasField("state"):
        values["landed"] = flight.state.is_landed
        for key in ("gear", "vtol"):
            if flight.state.HasField(key):
                values[key] = enum_label(flight.state, key, "VEHICLE_COMPONENT_DEPLOYMENT_STATE_")
    if flight.HasField("instruments"):
        ins = flight.instruments
        values.update(speed=ins.speed, hydrogen=ins.hydrogen_fuel, heading=ins.heading,
                      vertical_speed=ins.vertical_speed_indicator)
        for key in ("altitude", "quantum_fuel"):
            if ins.HasField(key):
                values[key] = getattr(ins, key)
        if ins.HasField("boost"):
            values["boost"] = ins.boost.reserves
        if ins.HasField("g_meter"):
            values["g_force"] = ins.g_meter.current
    return values


class StreamFrames:
    """One accumulator per RPC. Contract details are sparse, even at 20 Hz."""
    def __init__(self):
        self.key = self.details = None

    def read(self, frame, observed_at=None):
        snap = extract_snapshot(frame, observed_at)
        state = frame.actor.state
        key = None
        if state.HasField("tracked_contract"):
            key = (state.player_name, snap.get("shard_id"), state.tracked_contract.revision)
        if key != self.key or key is None:
            self.key, self.details = key, None
        if "contract" in snap:
            self.details = snap["contract"]
        elif self.details is not None:
            snap["contract"] = self.details
        return snap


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
            if getattr(d, "frame_time_ms", 0) > 0:
                out["client_frame_ms"] = round(float(d.frame_time_ms), 2)
            if getattr(d, "main_thread_ms", 0) > 0:
                out["main_thread_ms"] = round(float(d.main_thread_ms), 2)
            if getattr(d, "render_thread_ms", 0) > 0:
                out["render_thread_ms"] = round(float(d.render_thread_ms), 2)
            if getattr(d, "gpu_ms", 0) > 0:
                out["gpu_ms"] = round(float(d.gpu_ms), 2)
            if d.HasField("vram"):
                out["vram_used_mb"] = int(d.vram.used_mb)
                out["vram_budget_mb"] = int(d.vram.budget_mb)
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
                out["bwout_kbps"] = round(float(getattr(net, "bits_per_second_out", 0)) / 1000.0, 1)
            if d.HasField("server"):
                srv = d.server
                out["server_fps"] = round(float(srv.fps), 1)
                out["server_hitch_count"] = int(srv.hitch_count)
                if getattr(srv, "min_frame_time_ms", 0) > 0:
                    out["server_min_frame_ms"] = round(float(srv.min_frame_time_ms), 2)
                if getattr(srv, "max_frame_time_ms", 0) > 0:
                    out["server_max_frame_ms"] = round(float(srv.max_frame_time_ms), 2)
    if frame.HasField("actor"):
        st = frame.actor.state
        if st.player_name:
            out["player_name"] = str(st.player_name)
            # Proto3 scalar defaults on an empty/menu actor are not wallet samples.
            if getattr(st, "locomotion", 0) and getattr(st, "uec_balance", -1) >= 0:
                out["credit_balance"] = int(st.uec_balance)
        out["crime_stat"] = int(st.crime_stat)
        if getattr(st, "crew_role", 0):
            out["role"] = enum_label(st, "crew_role", "ACTOR_CREW_ROLE_")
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
            out["contract"] = dict(definition_id=details.contract_id.lower(),
                                   title=details.title, giver=details.giver_name,
                                   objective=details.current_objective.text,
                                   completed=details.objectives_completed, total=details.objectives_total)
            if details.HasField("ends_at_unix_ms"):
                out["contract"]["ends_at_unix_ms"] = details.ends_at_unix_ms
        if frame.actor.HasField("vitals"):
            vitals = frame.actor.vitals
            if vitals.heart_rate:
                out["heart_rate"] = vitals.heart_rate
            out["vitals"] = {key: dict(current=value.current, maximum=value.max)
                             for field, value in vitals.ListFields()
                             if (key := field.name) in ("health", "oxygen", "hunger", "thirst", "body_temperature")}
        if frame.actor.HasField("environment"):
            environment = frame.actor.environment
            out["environment"] = {
                "external_temperature_c": float(environment.external_temperature),
                "ambient_radiation_rate": float(environment.ambient_radiation_rate),
                "breathable_atmosphere": bool(environment.breathable_atmosphere),
            }
    if frame.HasField("vehicle") and frame.vehicle.HasField("state"):
        out["vehicle"] = vehicle_readings(frame.vehicle.state)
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
        if not snap or not 0 <= now - float(snap.get("observed_at", 0)) <= STALE_AFTER_SEC:
            return {"connected": False, "status": status, "error": error}
        snap["connected"] = True
        snap["status"] = status
        return snap

    def emotes(self, name=None):
        """One user request. Query the current game's allowlist before any action."""
        from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc
        with self._lock:
            channel = self._channel
            if self._status != "connected" or channel is None:
                raise RuntimeError("Telemetry disconnected")
        phrase = self._explicit_passphrase if self._explicit_passphrase is not None else load_passphrase(self.data_dir)
        meta = [("authorization", f"Bearer {phrase}")]
        stub = api_pb2_grpc.GameTelemetryServiceStub(channel)
        response = stub.ListTriggerableActions(api_pb2.ListTriggerableActionsRequest(), metadata=meta, timeout=2)
        allowed = sorted({a.action_name for a in response.actions if a.action_name and
                          (a.category.casefold() in ('emote', 'emotes') or a.action_name.startswith('emote_'))})
        if name is None:
            return allowed
        if name not in allowed:
            raise ValueError("Unavailable emote")
        request = api_pb2.TriggerGameActionRequest(action_name=name)
        result = stub.TriggerGameAction(request, metadata=meta, timeout=2)
        return enum_label(result, "status", "TRIGGER_GAME_ACTION_STATUS_") or "UNKNOWN"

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
                stream = StreamFrames()
                for frame in stub.TelemetryStream(api_pb2.TelemetryStreamRequest(), metadata=meta):
                    if self._stop.is_set():
                        break
                    snap = stream.read(frame)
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
