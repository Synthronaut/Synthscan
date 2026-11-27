"""Authoritative installed Star Citizen patch version & play-gap tracking.

Combines build_manifest.id (RequestedP4ChangeNum / Branch / BuildId) with the RSI
Launcher patch logs so point releases like 4.10.2 and 4.10.3 resolve accurately even
when build_manifest.id leaves Branch at sc-alpha-4.10.0.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import time

from telemetry_ipc import publish_json, read_shared_json

_VERSION_TAG_RE = re.compile(
    r'([0-9]+\.[0-9]+\.[0-9]+[a-z]?)-(?:live|ptu|eptu|hotfix|tech-preview)\.(\d+)',
    re.I,
)
_BRANCH_RE = re.compile(r'sc-(?:alpha|beta)-([0-9]+\.[0-9]+\.[0-9]+[a-z]?)', re.I)
_PATCH_RE = re.compile(r'^\d+\.\d+\.\d+[a-z]?$', re.I)
_LOGBACKUP_RE = re.compile(
    r'^Game Build\((\d+)\)\s+(\d{2}\s+[A-Za-z]{3}\s+\d{2})\s+\((\d{2}\s+\d{2}\s+\d{2})\)\.log$',
    re.I,
)


def default_launcher_log_dir() -> Path | None:
    appdata = os.environ.get('APPDATA', '')
    if not appdata:
        return None
    path = Path(appdata) / 'rsilauncher' / 'logs'
    return path if path.is_dir() else None


def scan_launcher_versions(launcher_dir: Path | str | None = None) -> dict[str, str]:
    """Return {change_num: patch_str} parsed from RSI Launcher log files."""
    folder = Path(launcher_dir) if launcher_dir else default_launcher_log_dir()
    mapping: dict[str, str] = {}
    if not folder or not folder.is_dir():
        return mapping
    files = sorted(folder.glob('*.log'), key=lambda p: p.stat().st_mtime if p.exists() else 0)
    for path in files:
        try:
            text = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for patch_ver, change_num in _VERSION_TAG_RE.findall(text):
            mapping[str(change_num)] = str(patch_ver)
    return mapping


def _read_manifest(game_dir: Path) -> tuple[dict, str]:
    try:
        raw = (game_dir / 'build_manifest.id').read_bytes()
        if len(raw) > 1024 * 1024:
            return {}, ''
        import hashlib
        digest = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw.decode('utf-8-sig')).get('Data')
        return (data if isinstance(data, dict) else {}), digest
    except (OSError, ValueError, TypeError, AttributeError):
        return {}, ''


def _ver_tuple(text: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r'\d+', str(text or ''))[:4]]
    return tuple(nums)


def resolve_game_patch(
    game_dir: Path | str | None,
    *,
    launcher_dir: Path | str | None = None,
    known_builds: dict[str, str] | None = None,
) -> dict[str, str]:
    """Resolve user-facing Star Citizen version (e.g. '4.10.3') cleanly."""
    if not game_dir:
        return {
            'patch': '',
            'channel': '',
            'build_id': '',
            'change_num': '',
            'version': '',
            'branch': '',
            'build_date': '',
            'manifest_sha256': '',
            'source': '',
        }
    gpath = Path(game_dir)
    meta, sha = _read_manifest(gpath)
    branch = str(meta.get('Branch') or '').strip()
    version = str(meta.get('Version') or '').strip()
    change_num = str(meta.get('RequestedP4ChangeNum') or '').strip()
    build_id = str(meta.get('BuildId') or '').strip()
    build_date = str(meta.get('BuildDateStamp') or '').strip()
    channel = gpath.name or ''

    match = _BRANCH_RE.fullmatch(branch)
    branch_patch = match.group(1) if match else (version if _PATCH_RE.fullmatch(version) else '')

    launcher_map = scan_launcher_versions(launcher_dir)
    merged_map = dict(known_builds or {})
    merged_map.update(launcher_map)

    patch = branch_patch
    source = 'manifest_branch' if match else ('manifest_version' if branch_patch else '')
    if branch_patch and change_num and change_num in merged_map:
        cand = merged_map[change_num]
        bt = _ver_tuple(branch_patch)
        ct = _ver_tuple(cand)
        # Upgrade stale point-release Branch tags (e.g. sc-alpha-4.10.0 -> 4.10.3) without
        # overriding an explicit newer Branch or unknown/untagged manifest.
        if bt[:2] == ct[:2] and ct > bt:
            patch = cand
            source = 'launcher_log' if change_num in launcher_map else 'history_cache'

    return {
        'patch': patch,
        'channel': channel,
        'build_id': build_id,
        'change_num': change_num,
        'version': version,
        'branch': branch,
        'build_date': build_date,
        'manifest_sha256': sha,
        'source': source,
    }


def _format_gap(days_away: float) -> str:
    days = int(days_away)
    if days <= 0:
        hours = max(1, int(days_away * 24))
        return f'{hours} hour' if hours == 1 else f'{hours} hours'
    if days == 1:
        return '1 day'
    if days >= 60:
        months = max(2, round(days / 30.0))
        return f'{months} months'
    return f'{days} days'


class PlayHistoryTracker:
    """Track play dates & Star Citizen patches across launches so returning players get a welcome-back note."""

    def __init__(
        self,
        directory: Path | str,
        game_dir: Path | str | None = None,
        *,
        launcher_dir: Path | str | None = None,
    ) -> None:
        self.directory = Path(directory)
        self.path = self.directory / 'patch_history.json'
        self.game_dir = Path(game_dir) if game_dir else None
        self.launcher_dir = Path(launcher_dir) if launcher_dir else None
        self.state = self._load_or_seed()

    def _seed_sessions_from_backups(self, launcher_map: dict[str, str]) -> list[dict]:
        sessions: list[dict] = []
        if not self.game_dir:
            return sessions
        bdir = self.game_dir / 'logbackups'
        if not bdir.is_dir():
            return sessions
        for entry in sorted(bdir.iterdir(), key=lambda p: p.name):
            m = _LOGBACKUP_RE.match(entry.name)
            if not m:
                continue
            cn, d_part, t_part = m.groups()
            try:
                dt = datetime.strptime(f'{d_part} {t_part}', '%d %b %y %H %M %S')
                at = dt.timestamp()
            except ValueError:
                continue
            sessions.append({
                'at': at,
                'change_num': cn,
                'patch': launcher_map.get(cn, ''),
            })
        sessions.sort(key=lambda s: s['at'])
        return sessions

    def _load_or_seed(self) -> dict:
        existing = None
        if self.path.exists():
            try:
                existing = read_shared_json(self.path)
            except (OSError, ValueError):
                existing = None
        if isinstance(existing, dict) and existing.get('schema') == 1:
            existing.setdefault('known_builds', {})
            existing.setdefault('sessions', [])
            return existing
        launcher_map = scan_launcher_versions(self.launcher_dir)
        sessions = self._seed_sessions_from_backups(launcher_map)
        # Compact consecutive entries to at most last 40 sessions
        return {
            'schema': 1,
            'known_builds': launcher_map,
            'sessions': sessions[-40:],
            'welcome': {},
        }

    def update(
        self,
        *,
        game_dir: Path | str | None = None,
        session_started_at: float | None = None,
        game_running: bool = False,
        now: float | None = None,
    ) -> dict:
        now = time.time() if now is None else now
        if game_dir:
            self.game_dir = Path(game_dir)
        scan_key = (str(self.game_dir), str(self.launcher_dir))
        last_scan = getattr(self, '_last_launcher_scan', None)
        if last_scan and last_scan[0] == scan_key and 0 <= now - last_scan[1] < 60.0:
            known = dict(last_scan[2])
            info = dict(last_scan[3])
        else:
            known = dict(self.state.get('known_builds') or {})
            known.update(scan_launcher_versions(self.launcher_dir))
            info = resolve_game_patch(self.game_dir, launcher_dir=self.launcher_dir, known_builds=known)
            if info.get('change_num') and info.get('patch'):
                known[info['change_num']] = info['patch']
            self._last_launcher_scan = (scan_key, now, dict(known), dict(info))

        sessions: list[dict] = list(self.state.get('sessions') or [])
        cur_patch = info.get('patch') or ''
        cur_cn = info.get('change_num') or ''
        active_at = float(session_started_at) if session_started_at else None

        changed = False
        if known != (self.state.get('known_builds') or {}):
            self.state['known_builds'] = known
            changed = True

        # Backfill missing patches on seeded historical sessions once known_builds learns them
        for row in sessions:
            if not row.get('patch') and row.get('change_num') in known:
                row['patch'] = known[row['change_num']]
                changed = True

        if active_at and cur_cn:
            last = sessions[-1] if sessions else None
            if not last or abs(float(last.get('at', 0)) - active_at) > 30:
                sessions.append({'at': active_at, 'change_num': cur_cn, 'patch': cur_patch})
                sessions = sessions[-40:]
                self.state['sessions'] = sessions
                changed = True
            elif cur_patch and last.get('patch') != cur_patch:
                last['patch'] = cur_patch
                changed = True

        # Determine welcome-back context by comparing latest recorded session with the preceding session
        # (or current time when no current session has started yet and days have elapsed).
        welcome: dict = {'active': False, 'message': '', 'current_patch': cur_patch, 'previous_patch': '', 'days_away': 0.0}
        if len(sessions) >= 2:
            latest = sessions[-1]
            # Walk backward to find the most recent session with a meaningful gap (> 12h) or earlier patch
            prev = sessions[-2]
            for cand in reversed(sessions[:-1]):
                prev = cand
                if (latest['at'] - cand['at']) >= 43200 or (
                    cand.get('patch') and (latest.get('patch') or cur_patch) and cand.get('patch') != (latest.get('patch') or cur_patch)
                ):
                    break
            gap_s = max(0.0, latest['at'] - float(prev.get('at') or latest['at']))
            days_away = gap_s / 86400.0
            prev_patch = str(prev.get('patch') or '')
            prev_cn = str(prev.get('change_num') or '')
            latest_patch = str(latest.get('patch') or cur_patch)
            patch_changed = bool(prev_patch and latest_patch and prev_patch != latest_patch)
            build_changed = bool(prev_cn and latest.get('change_num') and prev_cn != latest.get('change_num'))
            # Show while returning in the recent launch (or within 24h of coming back after >= 2 days / patch change)
            recent_return = (now - latest['at']) <= 86400 or game_running
            dismissed_for = self.state.get('dismissed_return_at')
            if recent_return and (patch_changed or days_away >= 2.0 or (build_changed and days_away >= 0.5)) and dismissed_for != latest['at']:
                if patch_changed and days_away >= 1.0:
                    msg = f"Welcome back — you haven't played since {prev_patch} ({_format_gap(days_away)} ago); now on {latest_patch}."
                elif patch_changed:
                    msg = f'Patch updated — last played on {prev_patch}; now on {latest_patch}.'
                elif build_changed and latest_patch:
                    msg = f'Welcome back — last played {_format_gap(days_away)} ago on {latest_patch} (new build active).'
                else:
                    msg = f'Welcome back — last played {_format_gap(days_away)} ago on {latest_patch}.'
                welcome = {
                    'active': True,
                    'message': msg,
                    'previous_patch': prev_patch or latest_patch,
                    'previous_at': prev.get('at'),
                    'returned_at': latest['at'],
                    'current_patch': latest_patch,
                    'days_away': round(days_away, 2),
                }

        if welcome != (self.state.get('welcome') or {}):
            self.state['welcome'] = welcome
            changed = True
        if changed:
            publish_json(self.path, self.state)
        return dict(welcome, resolved_patch=info)

    def dismiss_welcome(self) -> None:
        sessions = self.state.get('sessions') or []
        if sessions:
            self.state['dismissed_return_at'] = sessions[-1].get('at')
        self.state['welcome'] = {'active': False, 'message': ''}
        publish_json(self.path, self.state)
