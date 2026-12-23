"""Read-only Main Menu intelligence: online friends' region/shard, party state, and wallet.

Uses only allowlisted own-account read RPCs when account_access is permitted.
Never modifies CIG contacts/notes/party state and never writes credentials.
"""
from __future__ import annotations

import logging
from pathlib import Path
import threading
import time

from account_permission import require_account_access
from telemetry_core import SHARD_RE
from telemetry_ipc import publish_json, read_shared_json
from telemetry_labels import translate_region

LOG = logging.getLogger(__name__)

_SHORT_REGION = {
    'US-EAST': 'US',
    'US-WEST': 'US',
    'US-CENTRAL': 'US',
    'EU-WEST': 'EU',
    'EU-CENTRAL': 'EU',
    'ASIA-SE': 'ASIA',
    'ASIA-NE': 'ASIA',
    'ASIA-EAST': 'ASIA',
    'AUS-SYD': 'AUS',
}

_ACTIVITY_LABELS = {
    'persistent_universe': 'In Verse',
    'menu': 'Menu',
    'arena_commander': 'Arena Cmd',
    'star_marine': 'Star Marine',
}


def decode_friend_shard(
    shard_id_full: str,
    activity_state: str = '',
    *,
    history=None,
) -> dict[str, str]:
    """Parse CIG ShardInfo.id (e.g. pub_use1b_13165946_020) into clean display fields."""
    full = str(shard_id_full or '').strip()
    m = SHARD_RE.fullmatch(full.lower())
    region_raw = m.group(1) if m else ''
    shard_num = m.group(3) if m else ''
    region_full = translate_region(region_raw) if region_raw else ''
    region_base = region_full.split(' (', 1)[0].strip() if region_full else ''
    region_short = _SHORT_REGION.get(region_base, region_base or (region_raw.upper() if region_raw else ''))
    known_name = ''
    if history is not None and full:
        try:
            known_name = str(history.get_known_name(region_raw, shard_num, full.lower()) or '')
        except Exception:
            known_name = ''
    act_low = str(activity_state or '').strip().lower()
    act_label = _ACTIVITY_LABELS.get(act_low, act_low.replace('_', ' ').title() if act_low else 'Online')
    return {
        'full_shard_id': full.lower(),
        'region_raw': region_raw,
        'region_label': region_full or region_short,
        'region_short': region_short,
        'shard_num': shard_num,
        'shard_name': known_name,
        'activity_state': act_low,
        'activity_label': act_label,
    }


def _short_region_color(region_short: str, region_raw: str = '') -> str:
    low = (region_raw or region_short or '').lower()
    if 'apse2' in low or low == 'aus':
        return '#eab308'
    if any(k in low for k in ('apse1', 'apne', 'ape', 'asia')):
        return '#ef4444'
    if any(k in low for k in ('use', 'usw', 'usc', 'us')):
        return '#38bdf8'
    if any(k in low for k in ('euw', 'euc', 'eu')):
        return '#94a3b8'
    return '#cbd5e1'


class MainMenuStatusService:
    """Non-blocking background reader for online friends' server/region, party, and wallet."""

    def __init__(self, directory: Path | str, history=None) -> None:
        self.directory = Path(directory)
        self.history = history
        self.state_path = self.directory / 'main_menu_state.json'
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._last_attempt_at = 0.0
        saved = None
        if self.state_path.exists():
            try:
                saved = read_shared_json(self.state_path)
            except (OSError, ValueError):
                saved = None
        self.state: dict = saved if isinstance(saved, dict) and saved.get('schema') == 1 else {
            'schema': 1,
            'verified': False,
            'online_friends': [],
            'total_friends': 0,
            'party': [],
            'party_count': 0,
            'auec': None,
            'checked_at': 0,
            'error': '',
        }

    def refresh_sync(self) -> dict:
        from google.protobuf.json_format import MessageToDict
        from game_account import OwnAccount

        require_account_access()
        acct = OwnAccount()
        try:
            # Friend presence, friend shard details and party membership belong
            # to Citizens and are paused. Keep this independent own-wallet read.
            contacts: list[dict] = []
            online_rows: list[dict] = []
            party_members: list[dict] = []
            auec_val: int | None = None
            try:
                lreq = acct.message('sc.external.services.ledger.v1.GetFundsRequest')
                lresp = acct.read('ledger', 'LedgerService', 'GetFunds', lreq)
                ld = MessageToDict(lresp, preserving_proto_field_name=True)
                for led in ld.get('ledgers') or ():
                    funds = led.get('funds') or {}
                    cur_val = funds.get('currency')
                    cur = str(cur_val.get('name') if isinstance(cur_val, dict) else cur_val or led.get('name') or '').lower()
                    amt = funds.get('amount')
                    if amt is not None:
                        if 'auec' in cur or led.get('name') == 'AUEC_LEDGER' or auec_val is None:
                            auec_val = int(amt)
            except Exception:
                pass

        finally:
            acct.close()

        next_state = {
            'schema': 1,
            'verified': True,
            'checked_at': time.time(),
            'error': '',
            'total_friends': len(contacts),
            'online_friends': online_rows,
            'party': party_members,
            'party_count': len(party_members),
            'auec': auec_val,
        }
        with self._lock:
            self.state = next_state
        publish_json(self.state_path, next_state)
        return next_state

    def _run_background(self) -> None:
        try:
            self.refresh_sync()
        except Exception as exc:
            LOG.debug('Main menu status refresh skipped/unavailable: %s', exc)
            with self._lock:
                self.state['error'] = str(exc)[:160]

    def maybe_refresh(self, *, game_running: bool, in_server: bool = False, now: float | None = None) -> None:
        if not game_running:
            return
        now = time.time() if now is None else now
        interval = 12.0 if not in_server else 45.0
        if now - self._last_attempt_at < interval:
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._last_attempt_at = now
        self._thread = threading.Thread(target=self._run_background, daemon=True, name='main-menu-status')
        self._thread.start()

    def view(self, *, spawn_state: dict | None = None) -> dict:
        with self._lock:
            out = dict(self.state)
        if isinstance(spawn_state, dict):
            out['home_label'] = str(spawn_state.get('home_label') or '')
            out['spawn_label'] = str(spawn_state.get('spawn_label') or '')
        else:
            out.setdefault('home_label', '')
            out.setdefault('spawn_label', '')
        return out
