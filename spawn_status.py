"""Verified Star Citizen Primary Residence, Active Spawn Anchor, and Zone Safety state.

Reads only own-character CIG entity documents (player_home_location and player_spawn_location)
when account_access is granted, combines them with live Game.log Armistice/Jurisdiction state,
and persists the last verified state so Home can explain spawn & death expectations offline too.
Never uses OCR or process memory reading.
"""
from __future__ import annotations

import logging
from pathlib import Path
import threading
import time

from account_permission import require_account_access
from knick_knacks import KnickKnacksCatalog
from telemetry_ipc import publish_json, read_shared_json

LOG = logging.getLogger(__name__)


def _resolve_loc(catalog: KnickKnacksCatalog, loc_id: int | None) -> dict[str, str]:
    if not loc_id or int(loc_id) <= 0:
        return {'location_id': '', 'name': '', 'system': ''}
    info = catalog.resolve_inventory_location(f'0:Location:{int(loc_id)}')
    return {
        'location_id': str(int(loc_id)),
        'name': str(info.get('location_name') or f'Location {int(loc_id)}'),
        'system': str(info.get('system') or ''),
    }


def parse_spawn_documents(
    catalog: KnickKnacksCatalog,
    docs_by_class: dict[str, dict],
) -> dict:
    """Decode PlayerHomeLocationDocument + PlayerSpawnLocationDocument into plain-English state."""
    home_doc = docs_by_class.get('player_home_location') or {}
    home_id = int(((home_doc.get('body') or {}).get('player_home_location') or {}).get('home_location_id') or 0)
    home = _resolve_loc(catalog, home_id)

    spawn_doc = docs_by_class.get('player_spawn_location') or {}
    psl = ((spawn_doc.get('body') or {}).get('player_spawn_location') or {})

    spawn_kind = 'unknown'
    spawn_loc: dict[str, str] = {'location_id': '', 'name': '', 'system': ''}
    fallback_loc: dict[str, str] = {'location_id': '', 'name': '', 'system': ''}
    ship_id = ''

    if psl.get('spawn_location'):
        spawn_kind = 'location'
        spawn_loc = _resolve_loc(catalog, int((psl['spawn_location'] or {}).get('location_id') or 0))
    elif psl.get('spawn_in_ship'):
        spawn_kind = 'ship'
        sis = psl['spawn_in_ship'] or {}
        ship_id = str(sis.get('ship_id') or '')
        spawn_loc = _resolve_loc(catalog, int(sis.get('location_id') or 0))
        fb_id = int(((sis.get('fallback_location') or {}).get('location_id')) or 0)
        fallback_loc = _resolve_loc(catalog, fb_id)
    elif psl.get('spawn_zone_position'):
        spawn_kind = 'zone'
        spawn_loc = _resolve_loc(catalog, int((psl['spawn_zone_position'] or {}).get('location_id') or 0))
    elif psl.get('spawn_in_place'):
        spawn_kind = 'in_place'
        sip = psl['spawn_in_place'] or {}
        fb_id = int(((sip.get('fallback_location') or {}).get('location_id')) or 0)
        fallback_loc = _resolve_loc(catalog, fb_id)
        if sip.get('stowed_vehicle_location_id'):
            spawn_loc = _resolve_loc(catalog, int(sip.get('stowed_vehicle_location_id') or 0))
    elif psl.get('spawn_stowed_parent'):
        spawn_kind = 'stowed_parent'
        ssp = psl['spawn_stowed_parent'] or {}
        fb_id = int(((ssp.get('fallback_location') or {}).get('location_id')) or 0)
        fallback_loc = _resolve_loc(catalog, fb_id)

    home_label = home['name']
    if home_label and home['system']:
        home_label = f"{home['name']} ({home['system']})"

    if spawn_kind == 'ship':
        base = f"Onboard Ship ({spawn_loc['name']})" if spawn_loc['name'] else 'Onboard Ship Bed'
        if fallback_loc['name']:
            spawn_label = f"{base} · fallback {fallback_loc['name']}"
        else:
            spawn_label = base
    elif spawn_kind == 'in_place':
        if spawn_loc['name']:
            spawn_label = f"In-Place ({spawn_loc['name']})"
        elif fallback_loc['name']:
            spawn_label = f"In-Place · fallback {fallback_loc['name']}"
        else:
            spawn_label = 'In-Place Recovery'
    elif spawn_loc['name']:
        spawn_label = f"{spawn_loc['name']} ({spawn_loc['system']})" if spawn_loc['system'] else spawn_loc['name']
    elif home_label:
        spawn_label = f'{home_label} (Home fallback)'
    else:
        spawn_label = ''

    return {
        'home_location_id': home['location_id'],
        'home_location_name': home['name'],
        'home_system': home['system'],
        'home_label': home_label,
        'spawn_kind': spawn_kind,
        'spawn_location_id': spawn_loc['location_id'],
        'spawn_location_name': spawn_loc['name'],
        'spawn_system': spawn_loc['system'],
        'spawn_label': spawn_label,
        'fallback_location_id': fallback_loc['location_id'],
        'fallback_location_name': fallback_loc['name'],
        'ship_id': ship_id,
    }


def evaluate_death_expectation(
    spawn_info: dict,
    *,
    jurisdiction: dict | None = None,
    location: str = '',
    connected: bool = False,
) -> dict:
    """Build clean plain-English respawn + safe-zone expectations for Home."""
    jur = jurisdiction if isinstance(jurisdiction, dict) else {}
    armistice = bool(jur.get('armistice'))
    monitored = bool(jur.get('monitored'))
    jur_name = str(jur.get('jurisdiction') or '').strip()
    jur_label = str(jur.get('label') or '').strip()
    loc_name = str(location or '').strip()

    spawn_target = str(spawn_info.get('spawn_location_name') or spawn_info.get('home_location_name') or '').strip()
    home_target = str(spawn_info.get('home_location_name') or '').strip()
    target_note = f'Active spawn: {spawn_target}' if spawn_target else 'Check account session for active spawn'
    if home_target and spawn_target and home_target != spawn_target:
        target_note += f' (Primary home: {home_target})'

    if not connected:
        return {
            'zone_kind': 'offline',
            'zone_badge': 'NOT IN SERVER',
            'safety_summary': f'Saved home & spawn shown from last verified CIG read. {target_note}.',
        }
    if armistice:
        place = loc_name or jur_name or 'station/city'
        return {
            'zone_kind': 'safe_armistice',
            'zone_badge': 'SAFE ZONE · ARMISTICE',
            'safety_summary': f'Weapons locked at {place}. Nearby clinic/hangar services; medical regen returns to your imprinted hospital or {spawn_target or "primary residence"}.',
        }
    if monitored:
        law = jur_name or 'Monitored Space'
        return {
            'zone_kind': 'monitored',
            'zone_badge': f'MONITORED · {law.upper()}',
            'safety_summary': f'Comm Array active ({law}). Aggressive acts carry CrimeStat risk; criminals regen at Klescher instead of {spawn_target or "home"}.',
        }
    zone = jur_name or jur_label or 'Unmonitored Space'
    return {
        'zone_kind': 'lawless',
        'zone_badge': 'LAWLESS · NO ARMISTICE',
        'safety_summary': f'{zone}: Unrestricted PvP/combat zone. Death triggers medical regen (your active hospital/ship imprint, or {home_target or "primary residence"} fallback).',
    }


class SpawnStatusService:
    """Non-blocking reader/cache for own-character Home & Spawn documents."""

    def __init__(self, directory: Path | str) -> None:
        self.directory = Path(directory)
        self.state_path = self.directory / 'spawn_state.json'
        self._lock = threading.Lock()
        self._catalog: KnickKnacksCatalog | None = None
        self._thread: threading.Thread | None = None
        self._last_attempt_at = 0.0
        self._last_loc = ''
        saved = None
        if self.state_path.exists():
            try:
                saved = read_shared_json(self.state_path)
            except (OSError, ValueError):
                saved = None
        self.state: dict = saved if isinstance(saved, dict) and saved.get('schema') == 1 else {'schema': 1, 'verified': False}

    def _get_catalog(self) -> KnickKnacksCatalog:
        if self._catalog is None:
            self._catalog = KnickKnacksCatalog()
        return self._catalog

    def refresh_sync(self) -> dict:
        from google.protobuf.json_format import MessageToDict
        from game_account import OwnAccount

        require_account_access()
        acct = OwnAccount()
        try:
            own_geid = acct.subject.rsplit(':', 1)[-1]
            req = acct.message('sc.external.services.entity_document.v1.FetchRequest')
            req.owner_id = int(own_geid)
            for cls_name in ('player_home_location', 'player_spawn_location'):
                q = req.queries.add()
                q.query.entity_id = int(own_geid)
                setattr(q.query, 'class', cls_name)
            resp = acct.read('entity_document', 'ExternalEntityDocumentService', 'Fetch', req)
            raw = MessageToDict(resp, preserving_proto_field_name=True)
        finally:
            acct.close()

        docs_by_class: dict[str, dict] = {}
        for doc in raw.get('documents') or ():
            body = doc.get('body') or {}
            if 'player_home_location' in body:
                docs_by_class['player_home_location'] = doc
            elif 'player_spawn_location' in body:
                docs_by_class['player_spawn_location'] = doc

        decoded = parse_spawn_documents(self._get_catalog(), docs_by_class)
        next_state = {
            'schema': 1,
            'verified': bool(decoded.get('home_location_id') or decoded.get('spawn_location_id') or decoded.get('spawn_kind') != 'unknown'),
            'checked_at': time.time(),
            'error': '',
            **decoded,
        }
        with self._lock:
            self.state = next_state
        publish_json(self.state_path, next_state)
        return next_state

    def _run_background(self) -> None:
        try:
            self.refresh_sync()
        except Exception as exc:
            LOG.debug('Spawn document refresh skipped/unavailable: %s', exc)
            with self._lock:
                self.state['error'] = str(exc)[:160]

    def maybe_refresh(self, *, game_running: bool, location: str = '', now: float | None = None) -> None:
        if not game_running:
            return
        now = time.time() if now is None else now
        loc_changed = bool(location and location != self._last_loc)
        interval = 8.0 if loc_changed else 45.0
        if now - self._last_attempt_at < interval:
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._last_attempt_at = now
        if location:
            self._last_loc = location
        self._thread = threading.Thread(target=self._run_background, daemon=True, name='spawn-status-refresh')
        self._thread.start()

    def view(self, *, jurisdiction: dict | None = None, location: str = '', connected: bool = False) -> dict:
        with self._lock:
            base = dict(self.state)
        safety = evaluate_death_expectation(base, jurisdiction=jurisdiction, location=location, connected=connected)
        base.update(safety)
        return base
