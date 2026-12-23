"""Personal flight and piracy records plus a manual wait timer."""
import json
from pathlib import Path
import time
import uuid

from flight_tracker import atomic_json


class ManualWaitTimer:
    """A player-controlled timer; it does not detect snares or catches."""
    def __init__(self):
        self.token = None
        self.elapsed = 0.0
        self.started = None

    def session(self, token):
        if token != self.token:
            self.token = token
            self.elapsed = 0.0
            self.started = None

    def command(self, action, now):
        if not self.token:
            return
        if action == 'toggle_wait':
            if self.started is None:
                self.started = now
            else:
                self.elapsed += max(0.0, now - self.started)
                self.started = None
        elif action == 'reset_wait':
            self.elapsed = 0.0
            self.started = now if self.started is not None else None

    def view(self, now):
        elapsed = self.elapsed + (max(0.0, now - self.started) if self.started is not None else 0.0)
        return dict(waiting_s=int(elapsed), waiting_active=self.started is not None,
                    timer_note='Manual timer · not snare detection')


class PiracyReader:
    """Game-log flight observations, manual piracy records, and a wait timer."""
    def __init__(self, directory, log_path=None):
        self.directory = Path(directory) if directory is not None else None
        self.log_file = self.directory / 'piracy_log.json' if self.directory is not None else None
        self.watch = ManualWaitTimer()
        from flight_tracker import FlightTracker
        self.flight = FlightTracker(directory, log_path)
        self.pulls = []
        self._load_pulls()

    def _load_pulls(self):
        if self.log_file and self.log_file.exists():
            try:
                data = json.loads(self.log_file.read_text(encoding='utf-8'))
                if data.get('schema') == 1 and isinstance(data.get('pulls'), list):
                    self.pulls = data['pulls'][-200:]
            except (OSError, ValueError, TypeError):
                self.pulls = []

    def _save_pulls(self):
        if self.log_file:
            try:
                atomic_json(self.log_file, {'schema': 1, 'pulls': self.pulls[-200:]})
            except OSError:
                pass

    def command(self, action, payload=None, now=None):
        now = time.time() if now is None else now
        payload = payload or {}
        if action in ('toggle_wait', 'piracy_toggle_wait'):
            self.watch.command('toggle_wait', now)
        elif action in ('reset_wait', 'piracy_reset_wait'):
            self.watch.command('reset_wait', now)
        elif action == 'piracy_log_pull':
            outcome = str(payload.get('outcome') or 'catch').strip().lower()
            if outcome not in ('catch', 'escaped', 'dry', 'combat'):
                outcome = 'catch'
            try:
                value_uec = max(0, int(payload.get('value_uec') or 0))
            except (TypeError, ValueError):
                value_uec = 0
            self.pulls.append({
                'id': uuid.uuid4().hex[:12],
                'at': float(payload.get('observed_at') or now),
                'target': str(payload.get('target') or 'Unknown Vessel')[:80],
                'lane': str(payload.get('lane') or self.flight.active_route or 'Open Lane')[:80],
                'outcome': outcome,
                'value_uec': value_uec,
                'notes': str(payload.get('notes') or '')[:160],
            })
            self.pulls = self.pulls[-200:]
            self._save_pulls()
        elif action == 'piracy_delete_pull':
            pull_id = str(payload.get('pull_id') or '')
            if pull_id:
                self.pulls = [pull for pull in self.pulls if pull.get('id') != pull_id]
                self._save_pulls()

    def _pull_summary(self):
        total = len(self.pulls)
        catches = sum(1 for pull in self.pulls if pull.get('outcome') == 'catch')
        loot = sum(int(pull.get('value_uec') or 0) for pull in self.pulls)
        return {
            'pulls': list(reversed(self.pulls[-40:])),
            'pull_stats': {
                'total': total,
                'catches': catches,
                'hit_rate': int(round(catches / total * 100)) if total else 0,
                'total_loot_uec': loot,
            },
        }

    def tick(self, enabled, token, now=None):
        now = time.time() if now is None else now
        self.watch.session(token)
        if not enabled and self.watch.started is not None:
            self.watch.command('toggle_wait', now)
        view = self.watch.view(now)
        view.update(source='Game logs and manual timer',
                    status='Log reports and manual wait timer' if token else 'Join a shard to use the wait timer')
        view['flight'] = self.flight.tick(now)
        view.update(self._pull_summary())
        return view

    def close(self):
        pass
