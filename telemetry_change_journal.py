"""Local game-setting change journal with performance and crash windows."""
from __future__ import annotations

import json
from pathlib import Path
import time
import uuid

from telemetry_ipc import publish_json


class TelemetryChangeJournal:
    def __init__(self, directory: Path):
        self.path = Path(directory) / 'telemetry_change_journal.json'
        self.data = {'schema': 1, 'changes': [], 'periods': [], 'active_period_id': '', 'crash_periods': {}}
        self.dirty = False
        try:
            loaded = json.loads(self.path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict) and loaded.get('schema') == 1:
                for key, kind in (('changes', list), ('periods', list), ('crash_periods', dict)):
                    if isinstance(loaded.get(key), kind):
                        self.data[key] = loaded[key]
                self.data['changes'] = self.data['changes'][-100:]
                self.data['periods'] = self.data['periods'][-40:]
                self.data['active_period_id'] = str(loaded.get('active_period_id') or '')
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # Keep a damaged journal in place; this local journal is not a reason
            # to discard the independent crash or telemetry histories.
            self.data['read_only'] = True

    @staticmethod
    def _new_period(label: str, at: float, patch: str) -> dict:
        return {'id': uuid.uuid4().hex[:12], 'label': label, 'started_at': at,
                'ended_at': None, 'patch': patch, 'samples': 0, 'fps_sum': 0.0,
                'fps_count': 0, 'low_sum': 0.0, 'low_count': 0,
                'frametime_sum': 0.0, 'frametime_count': 0,
                'rtt_sum': 0.0, 'rtt_count': 0}

    def _save(self):
        if self.data.get('read_only'):
            return
        self.dirty = not publish_json(self.path, self.data)

    def record_sample(self, sample: dict, game_running: bool, patch: str = ''):
        if not game_running:
            return
        at = float(sample.get('t') or time.time())
        period = next((p for p in self.data['periods'] if p['id'] == self.data['active_period_id']), None)
        if period is None:
            period = self._new_period('Before first logged change', at, patch)
            self.data['periods'].append(period)
            self.data['periods'] = self.data['periods'][-40:]
            self.data['active_period_id'] = period['id']
        period['samples'] += 1
        period['last_seen'] = at
        for key, total, count in (('fps', 'fps_sum', 'fps_count'), ('fps_1pct', 'low_sum', 'low_count'),
                                  ('ft_ms', 'frametime_sum', 'frametime_count'), ('rtt', 'rtt_sum', 'rtt_count')):
            value = sample.get(key)
            if isinstance(value, (int, float)) and value > 0:
                period[total] += float(value)
                period[count] += 1
        if patch:
            period['patch'] = patch
        self.dirty = True
        # The bridge samples once a second; checkpoint every twelve samples.
        if period['samples'] % 12 == 0:
            self._save()

    def add_change(self, setting: str, before: str, after: str, note: str = '', at: float | None = None, patch: str = '') -> dict:
        if self.data.get('read_only'):
            raise ValueError('The change journal could not be read and has been left untouched.')
        setting, before, after, note = ((' '.join(str(x or '').split())[:cap]) for x, cap in
                                        ((setting, 48), (before, 80), (after, 80), (note, 240)))
        if not setting or not after:
            raise ValueError('Enter the setting and its new value.')
        at = time.time() if at is None else float(at)
        old_id = str(self.data.get('active_period_id') or '')
        old = next((p for p in self.data['periods'] if p['id'] == old_id), None)
        if old:
            old['ended_at'] = at
            if old.get('label') == 'Before first logged change' and before:
                old['label'] = f'{setting}: {before}'
        change = {'id': uuid.uuid4().hex[:12], 'at': at, 'setting': setting,
                  'before': before, 'after': after, 'note': note, 'patch': patch,
                  'from_period_id': old_id}
        period = self._new_period(f'{setting}: {after}', at, patch)
        change['period_id'] = period['id']
        self.data['changes'] = (self.data['changes'] + [change])[-100:]
        self.data['periods'] = (self.data['periods'] + [period])[-40:]
        self.data['active_period_id'] = period['id']
        self.dirty = True
        self._save()
        return change

    def observe_crashes(self, crashes: list[dict]):
        periods = self.data['periods']
        known = self.data['crash_periods']
        for crash in crashes:
            cid = str(crash.get('id') or '')
            if not cid or cid in known:
                continue
            at = float(crash.get('at') or 0)
            period = next((p for p in reversed(periods)
                           if float(p.get('started_at') or 0) <= at
                           and (p.get('ended_at') is None or at <= float(p['ended_at']))), None)
            if period:
                known[cid] = period['id']
                self.dirty = True
        if self.dirty:
            self._save()

    def summary(self) -> dict:
        counts: dict[str, int] = {}
        for period_id in self.data['crash_periods'].values():
            counts[period_id] = counts.get(period_id, 0) + 1
        rows = []
        for p in reversed(self.data['periods']):
            hours = float(p.get('samples') or 0) / 3600.0
            rows.append({
                'id': p['id'], 'label': p['label'], 'started_at': p['started_at'],
                'ended_at': p.get('ended_at'), 'patch': p.get('patch', ''),
                'samples': p.get('samples', 0), 'duration_s': p.get('samples', 0),
                'active': p['id'] == self.data.get('active_period_id'),
                'avg_fps': round(p['fps_sum'] / p['fps_count'], 1) if p.get('fps_count') else None,
                'avg_1pct_fps': round(p['low_sum'] / p['low_count'], 1) if p.get('low_count') else None,
                'avg_frametime_ms': round(p['frametime_sum'] / p['frametime_count'], 2) if p.get('frametime_count') else None,
                'avg_rtt_ms': round(p['rtt_sum'] / p['rtt_count'], 1) if p.get('rtt_count') else None,
                'crashes': counts.get(p['id'], 0), 'exposure_hours': round(hours, 2),
                'crashes_per_hour': round(counts.get(p['id'], 0) / hours, 2) if hours >= 1 else None,
            })
        return {'changes': list(reversed(self.data['changes'])), 'configurations': rows}
