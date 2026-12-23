"""Local play-session recap & multi-session ROI archive from verified observations."""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import time


MAX_HISTORY = 35


def stamp(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError, AttributeError):
        return None


def play_events(line):
    match = re.search(r'^<([^>]+)>.*<SHUDEvent_OnNotification> Added notification "(.*?)" \[\d+\] to queue', line)
    if not match:
        return []
    at = stamp(match[1])
    if at is None:
        return []
    text = re.sub(r'<[^>]*>', '', match[2]).strip().removesuffix(':').strip()
    event = None
    if text.startswith('Received Blueprint: '):
        event = dict(type='blueprint_received', name=re.sub(r'\[BP\]\s*', '', text.split(': ', 1)[1]).strip(), at=at)
    elif text.startswith('Contract Complete: '):
        title = re.sub(r'\s*\[(?:\d+ Rep|BP).*$', '', text.split(': ', 1)[1]).strip()
        mission = re.search(r'MissionId: \[([^\]]+)\]', line)
        event = dict(type='contract_completed', name=title, at=at, mission_id=mission[1] if mission else '')
    else:
        refinery = re.fullmatch(r'(A|\d+) Refinery Work Orders? (?:has|have) been Completed at (.+)', text, re.I)
        if refinery:
            event = dict(type='refinery_completed', station=refinery[2].strip(),
                         count=1 if refinery[1].lower() == 'a' else int(refinery[1]), at=at)
    if not event:
        return []
    event['id'] = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()[:24]
    return [event]


def _normalize_session(value):
    if not isinstance(value, dict) or not value.get('id'):
        return None
    sess = dict(value)
    if not isinstance(sess.get('blueprints'), dict):
        sess['blueprints'] = {}
    if not isinstance(sess.get('contracts'), dict):
        sess['contracts'] = {}
    if not isinstance(sess.get('deaths'), list):
        sess['deaths'] = []
    if not isinstance(sess.get('ships'), dict):
        sess['ships'] = {}
    sess.setdefault('wallet_start', None)
    sess.setdefault('wallet_latest', None)
    sess.setdefault('rep_start', None)
    sess.setdefault('rep_latest', None)
    return sess


def _clean_ship_label(raw_zone_or_ship: str) -> str:
    text = str(raw_zone_or_ship or '').strip()
    if not text:
        return ''
    # Strip trailing vehicle entity ID like `_938385752024`
    text = re.sub(r'_\d{6,}$', '', text)
    text = text.replace('_', ' ').strip()
    return text


def _extract_auec(balances: dict) -> float | None:
    if not isinstance(balances, dict):
        return None
    for k, v in balances.items():
        if str(k).casefold() == 'auec' and isinstance(v, (int, float)) and math.isfinite(v) and v >= 0:
            return float(v)
    return None


def _format_duration_compact(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    if s < 60:
        return f'{s}s'
    mins = s // 60
    if mins < 60:
        return f'{mins}m'
    hours = mins // 60
    rem = mins % 60
    return f'{hours}h {rem:02d}m' if rem else f'{hours}h'


def _format_session_label(started_at: float, ended_at: float | None, is_live: bool, now: float) -> str:
    try:
        dt = datetime.fromtimestamp(float(started_at), tz=timezone.utc).astimezone()
        now_dt = datetime.fromtimestamp(float(now), tz=timezone.utc).astimezone()
        clock = dt.strftime('%H:%M')
        if dt.date() == now_dt.date():
            day = 'Today'
        elif (now_dt.date() - dt.date()).days == 1:
            day = 'Yesterday'
        else:
            day = dt.strftime('%d %b')
    except (OSError, ValueError, TypeError, OverflowError):
        day = 'Session'
        clock = '--:--'
    dur = _format_duration_compact((ended_at or now) - float(started_at or now))
    if is_live:
        return f'Live · {clock} ({dur})'
    return f'{day} · {clock} ({dur})'


class SessionOverview:
    def __init__(self, directory, log):
        self.path = Path(directory) / 'session_overview.json'
        self.log = Path(log)
        self.read_only = False
        self.dirty = False
        try:
            self.data = json.loads(self.path.read_text(encoding='utf-8'))
            if self.data.get('schema') != 1:
                raise ValueError('Unknown session history')
            for key in ('current', 'previous'):
                value = self.data.get(key)
                if value is not None and (not isinstance(value, dict) or not isinstance(value.get('blueprints'), dict) or not isinstance(value.get('contracts'), dict)):
                    raise ValueError('Invalid session history')
            if not isinstance(self.data.get('refinery'), dict):
                raise ValueError('Invalid refinery history')
            if not isinstance(self.data.get('rep_prefs'), dict):
                self.data['rep_prefs'] = dict(hide_negative=False, muted=[])
            self.data['current'] = _normalize_session(self.data.get('current'))
            prev_norm = _normalize_session(self.data.get('previous'))
            hist_raw = self.data.get('history')
            history = []
            seen_ids = set()
            if isinstance(hist_raw, list):
                for item in hist_raw:
                    norm = _normalize_session(item)
                    if norm and norm['id'] not in seen_ids:
                        history.append(norm)
                        seen_ids.add(norm['id'])
            if prev_norm and prev_norm['id'] not in seen_ids:
                history.insert(0, prev_norm)
            self.data['history'] = history[:MAX_HISTORY]
            self.data['previous'] = self.data['history'][0] if self.data['history'] else prev_norm
        except FileNotFoundError:
            self.data = dict(schema=1, current=None, previous=None, history=[], balances=None,
                             refinery={}, pu_spawn_at=None, rep_prefs=dict(hide_negative=False, muted=[]))
        except (OSError, ValueError):
            self.read_only = True
            self.data = dict(schema=1, current=None, previous=None, history=[], balances=None,
                             refinery={}, pu_spawn_at=None, rep_prefs=dict(hide_negative=False, muted=[]))
        self.rotate(True)

    def _push_history(self, session):
        norm = _normalize_session(session)
        if not norm:
            return
        history = [h for h in (self.data.get('history') or []) if isinstance(h, dict) and h.get('id') != norm['id']]
        history.insert(0, norm)
        history = history[:MAX_HISTORY]
        self.data['history'] = history
        self.data['previous'] = history[0]

    def rotate(self, running, now=None):
        now = time.time() if now is None else now
        current = self.data.get('current')
        if not running:
            if current and not current.get('ended_at'):
                current['ended_at'] = now
                self.dirty = True
            return
        try:
            with self.log.open('rb') as stream:
                head = stream.read(8192).decode('utf-8', errors='replace')
            match = re.search(r'^<([^>]+)>', head, re.M)
            started = stamp(match[1]) if match else None
        except OSError:
            return
        if started is None:
            return
        key = hashlib.sha256((str(self.log.resolve()) + '|' + str(started)).encode()).hexdigest()[:24]
        if current and current['id'] == key:
            return
        if current:
            if not current.get('ended_at'):
                current['ended_at'] = now
            self._push_history(current)
        self.data['current'] = dict(
            id=key, started_at=started, ended_at=None,
            blueprints={}, contracts={}, rep_start=None, rep_latest=None,
            wallet_start=None, wallet_latest=None, deaths=[], ships={},
        )
        self.dirty = True

    def consume(self, event):
        kind = event.get('type')
        current = self.data.get('current')
        if kind == 'pu_spawned':
            at = float(event.get('at') or 0)
            if at > float(self.data.get('pu_spawn_at') or 0):
                self.data['pu_spawn_at'] = at
                self.dirty = True
            return
        if kind == 'refinery_completed':
            station = event['station']
            old = self.data['refinery'].get(station)
            if not old or event['at'] > old['at']:
                self.data['refinery'][station] = dict(event, dismissed=False)
                self.dirty = True
        if not current or event.get('at', 0) < current['started_at']:
            return
        current = _normalize_session(current)
        self.data['current'] = current
        if kind == 'blueprint_received':
            key = re.sub(r'\W+', '', event['name']).casefold()
            if key not in current['blueprints']:
                current['blueprints'][key] = event
                self.dirty = True
        elif kind == 'contract_completed':
            key = event.get('mission_id')
            if not key or set(key.replace('-', '')) == {'0'}:
                key = event['id']
            if key not in current['contracts']:
                current['contracts'][key] = event
                self.dirty = True
        elif kind == 'player_death':
            at = float(event.get('at') or 0)
            deaths = current['deaths']
            # Deduplicate Actor Death + [ActorState] Dead within 12s
            for idx, existing in enumerate(deaths):
                if abs(float(existing.get('at') or 0) - at) <= 12.0:
                    if event.get('killer') and (not existing.get('killer') or existing.get('killer') == 'Destroyed vehicle'):
                        deaths[idx] = dict(existing, killer=event['killer'], zone=event.get('zone') or existing.get('zone', ''), death_kind=event.get('death_kind') or existing.get('death_kind', ''))
                        self.dirty = True
                    return
            deaths.append(dict(
                at=at,
                killer=str(event.get('killer') or '').strip(),
                zone=_clean_ship_label(event.get('zone') or ''),
                weapon=str(event.get('weapon') or '').strip(),
                ship=str(event.get('ship') or '').strip(),
                death_kind=str(event.get('death_kind') or ''),
            ))
            if len(deaths) > 50:
                current['deaths'] = deaths[-50:]
            self.dirty = True

    def wallet(self, snapshot):
        if not isinstance(snapshot, dict):
            return
        balances = snapshot.get('balances')
        read_at = snapshot.get('read_at') or 0
        char = snapshot.get('character_key') or snapshot.get('character') or ''
        auec = _extract_auec(balances)
        if auec is None or not isinstance(read_at, (int, float)) or not math.isfinite(read_at) or read_at <= 0:
            return
        current = _normalize_session(self.data.get('current'))
        if not current:
            return
        self.data['current'] = current
        if read_at < float(current.get('started_at') or 0):
            return
        sample = dict(character=char, read_at=float(read_at), auec=auec)
        start = current.get('wallet_start')
        latest = current.get('wallet_latest')
        if not start or (char and start.get('character') and start['character'] != char):
            current['wallet_start'] = sample
            self.dirty = True
        if not latest or float(sample['read_at']) >= float(latest.get('read_at') or 0):
            if latest != sample:
                current['wallet_latest'] = sample
                self.dirty = True

    def reputation(self, snapshot):
        if not isinstance(snapshot, dict):
            return
        # If snapshot bundles character wallet, capture wallet balance too.
        if isinstance(snapshot.get('wallet'), dict):
            self.wallet(snapshot['wallet'])
        if not snapshot.get('own_character_verified') or not snapshot.get('complete') or snapshot.get('source') != 'authenticated_reputation_service':
            return
        if not snapshot.get('character_key') or not isinstance(snapshot.get('records'), list):
            return
        records = {}
        for record in snapshot['records']:
            if type(record.get('score')) not in (int, float) or not math.isfinite(record['score']):
                return
            key = str(record.get('entity', '')) + '|' + str(record.get('scope', ''))
            records[key] = dict(entity=record.get('entity', ''), scope=record.get('scope', ''),
                                score=record['score'], standing_id=record.get('standing_id', ''),
                                standing=record.get('standing') or {})
        if not records:
            return
        value = dict(character=snapshot['character_key'], read_at=snapshot.get('read_at', 0), records=records)
        if type(value['read_at']) not in (int, float) or not math.isfinite(value['read_at']):
            return
        previous = self.data.get('balances')
        if previous and previous['character'] == value['character'] and previous['read_at'] >= value['read_at']:
            return
        current = _normalize_session(self.data.get('current'))
        if current and value['read_at'] >= current['started_at']:
            self.data['current'] = current
            if not current.get('rep_start') or current['rep_start']['character'] != value['character']:
                # A balance from another play session cannot establish what was
                # earned in this one. Start at the first verified in-session read.
                current['rep_start'] = value
            current['rep_latest'] = value
        self.data['balances'] = value
        self.dirty = True

    def dismiss_refinery(self):
        for event in self.data['refinery'].values():
            event['dismissed'] = True
        self.dirty = True

    def reconcile_refinery(self, now=None):
        """Auto-clear refinery notices from earlier spawns when CIG stops re-sending them on a new PU spawn."""
        pu_spawn_at = self.data.get('pu_spawn_at')
        if not pu_spawn_at:
            return False
        now = time.time() if now is None else now
        if now - float(pu_spawn_at) < 90.0:
            return False
        cleared = False
        for event in self.data['refinery'].values():
            if not event.get('dismissed') and float(event.get('at') or 0) < float(pu_spawn_at) - 10.0:
                event['dismissed'] = True
                event['auto_cleared_at'] = now
                cleared = True
        if cleared:
            self.dirty = True
        return cleared

    def _rep_prefs(self):
        prefs = self.data.get('rep_prefs')
        if not isinstance(prefs, dict):
            prefs = dict(hide_negative=False, muted=[])
            self.data['rep_prefs'] = prefs
        muted = [str(x) for x in (prefs.get('muted') or ()) if str(x)]
        return dict(hide_negative=bool(prefs.get('hide_negative', False)), muted=muted)

    def toggle_hide_negative_rep(self):
        prefs = self._rep_prefs()
        prefs['hide_negative'] = not prefs['hide_negative']
        self.data['rep_prefs'] = prefs
        self.dirty = True
        return prefs['hide_negative']

    def mute_rep_entry(self, rep_key):
        key = str(rep_key or '').strip()
        if not key:
            return
        prefs = self._rep_prefs()
        if key not in prefs['muted']:
            prefs['muted'].append(key)
            self.data['rep_prefs'] = prefs
            self.dirty = True

    def clear_muted_rep(self):
        self.data['rep_prefs'] = dict(hide_negative=False, muted=[])
        self.dirty = True

    def _all_sessions_raw(self):
        out = []
        seen = set()
        for sess in [self.data.get('current'), *(self.data.get('history') or ())]:
            norm = _normalize_session(sess)
            if norm and norm['id'] not in seen:
                out.append(norm)
                seen.add(norm['id'])
        if not out and self.data.get('previous'):
            norm = _normalize_session(self.data['previous'])
            if norm:
                out.append(norm)
        return out

    def view(self, names=None, scopes=None, flight_state=None, mission_sessions=None, now=None):
        now = time.time() if now is None else now
        try:
            from reputation_ranks import humanize_scope_name, load_reputation_catalog
            fallback = load_reputation_catalog()
        except Exception:
            fallback = {'factions_by_geid': {}, 'factions_by_urn': {}, 'scopes': {}}
            def humanize_scope_name(value):
                return str(value or 'Reputation').replace('_', ' ').strip() or 'Reputation'
        merged_names = dict(fallback.get('factions_by_geid') or {})
        merged_urns = dict(fallback.get('factions_by_urn') or {})
        for k, v in (names or {}).items():
            if v and not str(v).startswith('@'):
                if ':' in str(k):
                    merged_urns[str(k)] = v
                else:
                    merged_names[str(k)] = v
        merged_scopes = dict(fallback.get('scopes') or {})
        for k, v in (scopes or {}).items():
            if isinstance(v, dict):
                merged = dict(merged_scopes.get(k) or {}, **v)
                if not (merged.get('display_name') or '').strip():
                    merged['display_name'] = humanize_scope_name(k)
                merged_scopes[k] = merged

        def resolve_faction(entity):
            entity = str(entity or '')
            geid = entity.rsplit(':', 1)[-1]
            name = merged_urns.get(entity) or merged_names.get(geid)
            if name and not str(name).startswith('@'):
                return name
            return f'Organization {geid[-6:]}' if geid else 'Organization'

        prefs = self._rep_prefs()
        muted_set = set(prefs['muted'])
        hide_neg = bool(prefs['hide_negative'])

        # Index external flight sorties + combat losses if provided (or cached on disk).
        sorties = []
        combat_losses = []
        if isinstance(flight_state, dict):
            sorties = list(flight_state.get('sorties') or [])
            combat_losses = list(flight_state.get('combat_events') or [])
            active_s = flight_state.get('active_sortie')
            if isinstance(active_s, dict) and active_s.get('ship_name'):
                sorties.append(active_s)
        if not sorties or not combat_losses:
            fh_path = self.path.parent / 'flight_history.json'
            if fh_path.exists():
                try:
                    fh = json.loads(fh_path.read_text(encoding='utf-8'))
                    if not sorties:
                        sorties = list(fh.get('sorties') or []) + sorties
                    if not combat_losses:
                        combat_losses = list(fh.get('combat_events') or [])
                except (OSError, ValueError, TypeError):
                    pass

        mission_by_id = {str(ms.get('id') or ''): ms for ms in (mission_sessions or []) if isinstance(ms, dict) and ms.get('id')}

        # Determine implied upper bound for ended sessions that lacked ended_at (bounded by next newer session).
        raw_list = self._all_sessions_raw()
        next_starts = {}
        for idx in range(len(raw_list)):
            if idx > 0:
                next_starts[raw_list[idx]['id']] = raw_list[idx - 1].get('started_at')

        def render_session(value, is_live=False):
            if not value:
                return None
            changes = []
            hidden_count = 0
            before = value.get('rep_start')
            after = value.get('rep_latest')
            rep_net = 0
            if before and after and before['character'] == after['character']:
                for key, record in after['records'].items():
                    old = before['records'].get(key)
                    if not old:
                        continue
                    delta = record['score'] - old['score']
                    if delta:
                        rep_net += delta
                        if key in muted_set or (hide_neg and delta < 0):
                            hidden_count += 1
                            continue
                        scope_key = record.get('scope', '')
                        scope_label = (merged_scopes.get(scope_key) or {}).get('display_name') or humanize_scope_name(scope_key)
                        changes.append(dict(rep_key=key, faction=resolve_faction(record.get('entity', '')),
                                            scope=scope_label, delta=delta,
                                            before=old['score'], after=record['score'], standing_changed=old['standing_id'] != record['standing_id'],
                                            standing=record['standing'].get('name', '')))
            changes.sort(key=lambda r: -r['delta'])

            started_at = float(value.get('started_at') or 0)
            ended_at = value.get('ended_at')
            win_end = float(ended_at) if ended_at else (now if is_live else float(next_starts.get(value['id']) or (started_at + 28800.0)))
            if win_end < started_at:
                win_end = started_at
            duration_seconds = max(0.0, (now if (is_live and not ended_at) else win_end) - started_at)

            # Wallet ROI (from session wallet_start/latest, or backfill from mission_sessions if matched)
            w_start = value.get('wallet_start')
            w_latest = value.get('wallet_latest')
            w_before = w_start.get('auec') if isinstance(w_start, dict) else None
            w_after = w_latest.get('auec') if isinstance(w_latest, dict) else None
            ms = mission_by_id.get(value['id'])
            if (w_before is None or w_after is None) and ms:
                for wm in (ms.get('wallet') or []):
                    if str(wm.get('currency', '')).casefold() == 'auec':
                        w_before = wm.get('before')
                        w_after = wm.get('after')
                        break
            net_auec = (float(w_after) - float(w_before)) if (w_before is not None and w_after is not None) else None
            hours = max(duration_seconds / 3600.0, 5.0 / 60.0) if duration_seconds > 0 else None
            auec_per_hour = (net_auec / hours) if (net_auec is not None and hours) else None

            # Ships flown during session
            ships_agg: dict[str, dict] = {}
            for s in sorties:
                if not isinstance(s, dict):
                    continue
                b_at = float(s.get('boarded_at') or 0)
                if not (started_at - 15.0 <= b_at <= win_end + 15.0):
                    continue
                sname = str(s.get('ship_name') or '').strip()
                if not sname or sname.lower() in ('unknown ship', 'unknown'):
                    continue
                dur = float(s.get('helm_seconds') or s.get('boarded_seconds') or 0.0)
                if dur <= 0 and not s.get('ended_at') and is_live:
                    dur = max(0.0, now - b_at)
                entry = ships_agg.setdefault(sname, dict(name=sname, flights=0, duration_s=0.0, kills=0))
                entry['flights'] += 1
                entry['duration_s'] += max(0.0, dur)
                entry['kills'] += int(s.get('kills') or 0)
            ships_used = sorted(ships_agg.values(), key=lambda x: (-x['flights'], -x['duration_s'], x['name']))

            # Deaths during session (logged Actor Deaths + flight combat losses with pilot_kia=True)
            deaths_merged = [dict(d) for d in (value.get('deaths') or []) if isinstance(d, dict)]
            for ce in combat_losses:
                if not isinstance(ce, dict) or ce.get('kind') != 'loss' or not ce.get('pilot_kia'):
                    continue
                cat = float(ce.get('at') or 0)
                if not (started_at - 15.0 <= cat <= win_end + 15.0):
                    continue
                if any(abs(float(ex.get('at') or 0) - cat) <= 12.0 for ex in deaths_merged):
                    continue
                deaths_merged.append(dict(
                    at=cat,
                    killer=str(ce.get('killer') or ce.get('reason') or ''),
                    zone=str(ce.get('player_ship') or ce.get('ship') or ''),
                    weapon=str(ce.get('reason') or ''),
                    ship=str(ce.get('player_ship') or ''),
                ))
            deaths_merged.sort(key=lambda d: -float(d.get('at') or 0))

            return dict(
                id=value['id'],
                label=_format_session_label(started_at, ended_at, is_live and not ended_at, now),
                is_live=bool(is_live and not ended_at),
                started_at=started_at,
                ended_at=ended_at,
                duration_seconds=round(duration_seconds, 1),
                blueprints=sorted(value['blueprints'].values(), key=lambda r: r['at']),
                contracts_completed=len(value['contracts']),
                reputation=changes,
                rep_net_gain=rep_net,
                hidden_rep_count=hidden_count,
                rep_baseline_at=before['read_at'] if before else None,
                rep_checked_at=after['read_at'] if after else None,
                wallet_before=w_before,
                wallet_after=w_after,
                net_auec=net_auec,
                auec_per_hour=round(auec_per_hour, 1) if auec_per_hour is not None else None,
                wallet_baseline_at=w_start['read_at'] if isinstance(w_start, dict) else None,
                wallet_checked_at=w_latest['read_at'] if isinstance(w_latest, dict) else None,
                ships_used=ships_used,
                deaths_count=len(deaths_merged),
                death_events=deaths_merged[:10],
            )

        current_id = (self.data.get('current') or {}).get('id')
        sessions_rendered = []
        for idx, raw_s in enumerate(raw_list[:25]):
            sessions_rendered.append(render_session(raw_s, is_live=(raw_s['id'] == current_id and not raw_s.get('ended_at'))))

        refinery = sorted((e for e in self.data['refinery'].values() if not e.get('dismissed')), key=lambda e: -e['at'])
        notice = ('Refinery finished · ' + refinery[0]['station'] + (' +' + str(len(refinery) - 1) + ' stations' if len(refinery) > 1 else '')) if refinery else ''
        prev_raw = self.data.get('previous') or (self.data.get('history')[0] if self.data.get('history') else None)
        return dict(
            current=render_session(self.data.get('current'), is_live=True),
            previous=render_session(prev_raw, is_live=False),
            sessions=sessions_rendered,
            refinery=refinery,
            refinery_notice=notice,
            rep_prefs=prefs,
            history_warning=self.read_only,
            coverage='Logged blueprint grants, contract completions, pilot deaths, ships flown, and verified balance changes.',
        )

    def save(self):
        if self.dirty and not self.read_only:
            from telemetry_ipc import publish_json
            if publish_json(self.path, self.data):
                self.dirty = False
