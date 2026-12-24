"""Local patch protection. No account access, network requests or game control.

An old full localization override must be removed before waiting for a patch to
settle. Recovery never installs an old full pack over a newer game build.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import uuid

from installation import PROFILE, game_directory, valid_game
from game_text_lifecycle import Manager, INI, MARKER_KEY, digest, load, save
from localization_lock import localization_lock

SETTLE_SECONDS = 120
MAX_TEXT = 64 * 1024 * 1024


def snapshot(game):
    """Cheap channel-specific identity, including manifest and archive edges.

    Size/mtime alone miss same-size builds and replaced installations. Extraction
    additionally bypasses the native text cache and checks this identity again.
    This is change detection, not a cryptographic hash of the entire archive.
    """
    game = Path(game).resolve()
    manifest = (game / 'build_manifest.id').read_bytes()
    if len(manifest) > 1024 * 1024:
        raise ValueError('Game build manifest exceeds the supported size')
    data = json.loads(manifest.decode('utf-8-sig'))['Data']
    build = str(data.get('BuildId') or data.get('RequestedP4ChangeNum') or '')
    if not build:
        raise ValueError('Game build identity is unavailable')
    archive = game / 'Data.p4k'
    with archive.open('rb') as stream:
        stat = os.fstat(stream.fileno())
        head = stream.read(65536)
        stream.seek(max(0, stat.st_size - 65536))
        tail = stream.read(65536)
        end = os.fstat(stream.fileno())
    identity = lambda s: (s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino)
    if identity(stat) != identity(end) or (game / 'build_manifest.id').read_bytes() != manifest:
        raise ValueError('Game files are changing during the patch check')
    facts = dict(game=os.path.normcase(str(game)), build=build,
                 manifest=digest(manifest), archive=list(identity(stat)),
                 edges=digest(head + tail))
    return dict(fingerprint=digest(json.dumps(facts, sort_keys=True).encode()),
                build=build, version=str(data.get('Version', '')),
                archive_mtime=stat.st_mtime, facts=facts)


def validate_render(base, rendered, min_keys=1000):
    """Verify complete key coverage, valid UTF-8, title safety, and ownership marker."""
    def rows(raw):
        if not raw or len(raw) > MAX_TEXT or b'\0' in raw:
            raise ValueError('Localization is empty, oversized or contains NUL bytes')
        result = raw.decode('utf-8-sig').replace('\r\n', '\n').split('\n')
        if result and result[-1] == '':
            result.pop()
        return result

    original, candidate = rows(base), rows(rendered)
    if base.startswith(b'\xef\xbb\xbf') != rendered.startswith(b'\xef\xbb\xbf'):
        raise ValueError('Generated localization changed UTF-8 BOM')
    if not candidate or not candidate.pop().startswith('synthscan_game_texts='):
        raise ValueError('Generated localization is missing its SynthScan marker')

    orig_keys = {}
    for line in original:
        key, sep, value = line.partition('=')
        if not sep or not key or key != key.strip() or line.lstrip().startswith((';', '#')):
            continue
        norm = key.casefold().removesuffix(',p')
        if norm in orig_keys or norm == 'synthscan_game_texts':
            raise ValueError('Duplicate localization key in base text')
        orig_keys[norm] = value

    if len(orig_keys) < min_keys:
        raise ValueError('Current game text is unexpectedly small or incomplete')

    cand_keys = {}
    changed = 0
    for line in candidate:
        key, sep, value = line.partition('=')
        if not sep or not key or key != key.strip() or line.lstrip().startswith((';', '#')):
            continue
        norm = key.casefold().removesuffix(',p')
        if norm in cand_keys or norm == 'synthscan_game_texts':
            raise ValueError('Duplicate localization key or alias')
        if 'desc' not in norm and re.search(r'(?:title|_name(?:_|$)|_label(?:_|$))', norm):
            low_val = value.casefold()
            if 'potential blueprints' in low_val or 'multiple blueprint pools' in low_val:
                raise ValueError('Blueprint pool lists are forbidden in title/name keys')
        cand_keys[norm] = value
        if norm in orig_keys and orig_keys[norm] != value:
            changed += 1

    missing = set(orig_keys) - set(cand_keys)
    if missing:
        raise ValueError(f'Generated localization is missing {len(missing)} game keys')

    return dict(keys=len(orig_keys), annotated=changed, source_sha256=digest(base),
                output_sha256=digest(rendered))


def current_pids():
    from app_lifecycle import game_process_ids
    return sorted(game_process_ids())


def record(manager, state, title, detail, source=None, affected=(), now=None, reason=''):
    """Persist transitions, including successes, without clearing restart debt."""
    now = time.time() if now is None else now
    path = manager.folder / 'guard_status.json'
    old = load(path)
    fingerprint = (source or {}).get('fingerprint', '')
    same = (old.get('state'), old.get('fingerprint'), old.get('detail')) == (state, fingerprint, detail)
    event = old.get('event_id') if same else hashlib.sha256(
        f'{manager.game}:{state}:{fingerprint}:{now}'.encode()).hexdigest()[:20]
    history = old.get('history', [])[-19:]
    if not same:
        history.append(dict(at=now, state=state, build=(source or {}).get('build', ''), title=title,detail=detail,reason=reason))
    try:
        suspended_pids = manager.read().get('files', {}).get(INI, {}).get('suspended_game_pids', [])
    except (OSError, ValueError, TypeError):
        suspended_pids = []
    value = dict(schema=1, game=str(manager.game), channel=manager.game.name,
                 state=state, title=title, detail=detail, fingerprint=fingerprint,reason=reason,
                 build=(source or {}).get('build', ''), version=(source or {}).get('version', ''),
                 manifest_sha256=(source or {}).get('facts', {}).get('manifest', ''),
                 event_id=event, at=old.get('at', now) if same else now,
                 affected_game_pids=sorted(set(old.get('affected_game_pids', [])) | set(affected) | set(suspended_pids)),
                 history=history)
    save(path, value)
    return value


def _is_temp_path(path):
    try:
        temp_root = Path(tempfile.gettempdir()).resolve()
        return Path(path).resolve().is_relative_to(temp_root)
    except (OSError, ValueError):
        return False


def channels(profile=PROFILE):
    """Only existing, valid installations and active ownership journals."""
    found = set()
    is_live_profile = Path(profile).resolve() == PROFILE.resolve()
    try:
        configured = load(Path(profile) / 'installation.json').get('game_dir')
        if configured and valid_game(configured):
            game = Path(configured).resolve()
        elif is_live_profile:
            game = game_directory(True)
        else:
            raise FileNotFoundError('No game configured in this profile')
        found.add(game.resolve())
        for sibling in game.parent.iterdir():
            if sibling.is_dir() and valid_game(sibling):
                found.add(sibling.resolve())
    except (OSError, ValueError, KeyError):
        pass
    for journal in (Path(profile) / 'game_text').glob('*/journal.json'):
        try:
            game = Path(load(journal)['game']).resolve()
            if is_live_profile and _is_temp_path(game):
                continue
            if not valid_game(game):
                continue
            manager = Manager(game, profile)
            if manager.journal == journal.resolve():
                manager.read()
                found.add(game)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(found, key=str)


def inspect_channel(game, profile=PROFILE, now=None, pids=None, settled=False):
    """Verify current SynthStrings status and schedule automatic healing on patches."""
    now = time.time() if now is None else now
    pids = current_pids() if pids is None else pids
    if not valid_game(game):
        return None
    manager = Manager(game, profile)
    with localization_lock(manager.game / INI, timeout_ms=100):
        state = manager.read()
        ini = manager.target(INI)
        if state and not state.get('enabled', True):
            record(manager, 'disabled', 'SynthStrings is off', 'Turn SynthStrings on in Text settings whenever you want blueprint and mining labels.', now=now)
            return None
        if state.get('phase') == 'conflict':
            record(manager, 'attention', 'SynthStrings needs refresh',
                   'Click Refresh SynthStrings in Text settings to rebuild cleanly for this patch.', now=now, reason='cleanup_conflict')
            return None
        entry = state.get('files', {}).get(INI, {})
        try:
            source = snapshot(game)
        except (OSError, ValueError, KeyError, TypeError) as error:
            record(manager, 'updating',
                   'Waiting for Star Citizen files',
                   'Game files are currently changing (' + str(error) + '). SynthStrings will update once the patch finishes.',
                   now=now)
            return None

        has_marker = False
        sha_matches = False
        if ini.exists():
            raw = ini.read_bytes()
            has_marker = bool(re.search(rb'(?m)^synthscan_game_texts=', raw.lstrip(b'\xef\xbb\xbf')))
            sha_matches = digest(raw) == entry.get('last_sha256')

        if entry.get('source', {}).get('fingerprint') == source['fingerprint'] and ini.exists() and has_marker and sha_matches:
            if load(manager.folder / 'guard_status.json').get('state') not in ('ready', 'adapted'):
                record(manager, 'ready', 'SynthStrings is ready', 'In-game blueprint tags and mining labels are up to date for this patch.', source, now=now)
            return None

        observation_path = manager.folder / 'guard_observation.json'
        observation = load(observation_path)
        if observation.get('fingerprint') != source['fingerprint'] or observation.get('since', now) > now:
            observation = dict(fingerprint=source['fingerprint'], since=now)
            save(observation_path, observation)
        stable = settled or (now - max(observation['since'], source['archive_mtime']) >= SETTLE_SECONDS)
        record(manager, 'updating',
               'Updating SynthStrings for this patch' if stable else 'Waiting for patch to finish',
               'Extracting fresh game text and syncing blueprints and mining labels.' if stable else 'Waiting for launcher file writes to settle before updating SynthStrings.',
               source, now=now)
        return source if stable else None


def preflight(profile=PROFILE, games=None, pids=None, now=None, settled=False):
    """All channels are protected before any channel starts a slow rebuild."""
    jobs = []
    for game in channels(profile) if games is None else games:
        try:
            source = inspect_channel(game, profile, now, pids,settled)
            if source:
                jobs.append((Path(game), source))
        except TimeoutError:
            continue  # A guarded writer owns this channel and rechecks at commit.
        except (OSError, ValueError, KeyError, TypeError) as error:
            manager = Manager(game, profile)
            record(manager, 'attention', 'SynthStrings could not check the game files',
                   'The check stopped without replacing your text file. Open Text settings to retry. '+str(error), now=now,reason='check_failed')
    return jobs


def rebuild(game, profile=PROFILE, native=None, cancel=None):
    from game_text_lifecycle import apply_native
    # The renderer requires the exact compiled blueprint-row count. Its new
    # --render-texts protocol accepts '-' and loads the native ownership ledger.
    return apply_native(game, '-', profile, native, cancel)


def poll(profile=PROFILE, native=None):
    return process_jobs(preflight(profile), profile, native)


def process_jobs(jobs, profile=PROFILE, native=None, cancel=None):
    for game, source in jobs:
        if cancel is not None and cancel.is_set():
            break
        try:
            result = rebuild(game, profile, native, cancel=cancel)
        except TimeoutError:
            continue  # Another renderer owns the channel; quick checks continue.
        except (OSError, ValueError, RuntimeError) as error:
            manager = Manager(game, profile)
            with localization_lock(manager.game / INI):
                defaults = not manager.target(INI).exists()
                record(manager, 'fallback' if defaults else 'attention',
                       'SynthStrings is temporarily using game defaults' if defaults else 'SynthStrings could not rebuild the text pack',
                       ('The text update did not pass verification. You can play with game defaults; Text settings has a Check now button to retry. ' if defaults else
                        'The text update could not complete. The existing file was preserved; open Text settings for recovery options. ') + str(error), source,reason='rebuild_failed')


def patch_presentation(value):
    """Describe the installed patch and text status without claiming app-wide testing.

    Branch is the public patch number; Version can be an internal four-part
    version. Read only the small local manifest, never the game archive here.
    Historical checks cannot give a new installation a green ready indicator.
    """
    from patch_version import resolve_game_patch
    metadata = {}; manifest_sha256 = ''
    game_val = value.get('game', '')
    resolved = resolve_game_patch(game_val) if game_val and Path(game_val).is_absolute() else {}
    try:
        game = Path(game_val)
        if game.is_absolute():
            raw = (game / 'build_manifest.id').read_bytes()
            if len(raw) <= 1024 * 1024:
                metadata = json.loads(raw.decode('utf-8-sig'))['Data']
                if not isinstance(metadata, dict):
                    metadata = {}
                manifest_sha256 = digest(raw)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    branch = str(metadata.get('Branch', ''))
    match = re.fullmatch(r'sc-(?:alpha|beta)-([0-9]+\.[0-9]+\.[0-9]+[a-z]?)', branch, re.I)
    version = str(metadata.get('Version', ''))
    patch = str(resolved.get('patch') or '') or (match.group(1) if match else version if re.fullmatch(r'\d+\.\d+\.\d+[a-z]?', version, re.I) else '')
    channel = value.get('channel') or (Path(value['game']).name if value.get('game') else '')
    label = 'Star Citizen ' + patch if patch else 'Star Citizen · patch number unavailable'
    if channel:
        label += ' · ' + channel
    state, reason = value.get('state'), value.get('reason')
    current_build = str(metadata.get('BuildId') or metadata.get('RequestedP4ChangeNum') or '')
    changed = bool(current_build and value.get('build') and current_build != value['build']) or bool(
        manifest_sha256 and value.get('manifest_sha256') and manifest_sha256 != value['manifest_sha256'])
    choices = {
        'ready': ('ready', 'SynthStrings ready', 'In-game blueprint tags and mining labels are up to date for this patch.'),
        'adapted': ('ready', 'SynthStrings ready', 'SynthStrings updated automatically for this Star Citizen patch.'),
        'external': ('info', 'SynthStrings active', 'Game text is present. Open Text settings to refresh if needed.'),
        'disabled': ('off', 'SynthStrings off', 'Optional game-text enhancements are turned off.'),
        'updating': ('updating', 'Updating SynthStrings', 'Adapting SynthStrings to this Star Citizen patch in the background.'),
        'fallback': ('attention', 'SynthStrings needs refresh', 'Open Text settings and click Refresh SynthStrings to rebuild for this patch.'),
        'attention': ('attention', 'SynthStrings needs refresh', 'Open Text settings and click Refresh SynthStrings to rebuild for this patch.'),
    }
    kind, status, summary = choices.get(state, ('unknown', 'Text status unavailable', 'Open Text settings to refresh SynthStrings.'))
    if changed and state not in ('disabled', 'updating'):
        kind, status, summary = 'updating', 'Patch detected · updating SynthStrings', 'Star Citizen updated. SynthScan will automatically refresh SynthStrings once the game is closed (or click Refresh SynthStrings in Text settings).'
    elif state in ('ready', 'adapted') and not (current_build and value.get('build')):
        kind, status, summary = 'unknown', 'Installed patch not checked', 'Open Text settings to refresh SynthStrings.'
    if value.get('restart_required') and kind == 'ready':
        from datetime import datetime
        changed_at = datetime.fromtimestamp(float(value.get('at') or 0)).strftime('%H:%M')
        kind, status, summary = ('attention', 'Text updated during this session',
            f'SynthScan refreshed game text at {changed_at}, while this Star Citizen session was running. Star Citizen loads it on launch.')
    return dict(patch=patch, patch_label=label, status_kind=kind, status_label=status, summary=summary,
                installed_build=str(metadata.get('RequestedP4ChangeNum', '')),
                installed_build_date=str(metadata.get('BuildDateStamp', '')))


def view(profile=PROFILE, pids=()):
    """Persistent home-screen result; a new game process clears restart advice."""
    configured = load(Path(profile) / 'installation.json').get('game_dir', '')
    values = []
    for path in (Path(profile) / 'game_text').glob('*/guard_status.json'):
        try:
            value = load(path)
            if value.get('schema') != 1:
                continue
            game_path = value.get('game', '')
            if not game_path or not valid_game(game_path):
                continue
            if Path(profile).resolve() == PROFILE.resolve() and _is_temp_path(game_path):
                continue
            from app_lifecycle import process_start_times
            starts = process_start_times(pids)
            status_at = float(value.get('at') or 0)
            value['restart_required'] = any(
                int(pid) in set(value.get('affected_game_pids', [])) and starts.get(int(pid), status_at + 1) <= status_at
                for pid in pids
            )
            value['history'] = [event for event in value.get('history', []) if event.get('detail')]
            value.update(patch_presentation(value))
            values.append(value)
        except (OSError, ValueError, TypeError):
            continue
    if not values:
        if not configured:
            return {}
        value = dict(game=configured,channel=Path(configured).name,state='disabled',title='SynthStrings off',
                     detail='Optional game-text enhancements are off.',restart_required=False,warning=False,at=0,channels=[])
        value.update(patch_presentation(value))
        return value
    priority = dict(attention=5, fallback=4, updating=3, adapted=2, ready=1, disabled=0)
    values.sort(key=lambda v: (bool(configured) and os.path.normcase(v.get('game', '')) == os.path.normcase(configured),
                              v['restart_required'], priority.get(v.get('state'), 0), v.get('at', 0)), reverse=True)
    result = dict(values[0], channels=values)
    if result['restart_required']:
        if result['state'] == 'attention':
            result['detail'] += ' Resolve the recovery issue in Setup before restarting Star Citizen.'
        else:
            result['title'] = 'Restart Star Citizen to refresh SynthStrings'
            result['detail'] += ' Restart Star Citizen once to load the prepared text. Text already loaded by the running game cannot be replaced.'
    result['warning'] = result.get('status_kind') == 'attention' or result.get('restart_required', False)
    if len(values) > 1:
        result['title'] = result['channel'] + ': ' + result['title']
    return result


def request_check(profile=PROFILE, trigger='manual', session=None):
    """Queue one explicit event; reopening a bridge does not create an event."""
    token=session or uuid.uuid4().hex
    identity=digest((trigger+':'+token).encode())
    path=Path(profile)/'game_text/requests'/(identity+'.json')
    if not path.exists():save(path,dict(id=identity,trigger=trigger,at=time.time()))
    return identity


def check_once(profile=PROFILE,native=None,cancel=None):
    return process_jobs(preflight(profile,settled=True),profile,native,cancel)


def check_event(profile, native, cancel, manual):
    if not manual and current_pids():
        return 'deferred'
    return check_once(profile, native, cancel)


class GuardService:
    """Consume patch/startup/manual events and heal SynthStrings when game is closed."""
    def __init__(self, profile=PROFILE, native=None):
        from app_lifecycle import SingleInstance
        self.lock = SingleInstance('strings-guard')
        self.profile, self.native = Path(profile), native
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='synthstrings-guard') if self.lock.acquired else None
        self.futures = {}
        self.stop = threading.Event()
        self.completed_path = self.profile / 'game_text/check_events.json'
        self.completed = load(self.completed_path).get('completed', [])
        if self.lock.acquired:
            request_check(self.profile, 'startup', str(int(time.time() // 300)))

    def tick(self):
        if not self.pool:
            from app_lifecycle import SingleInstance
            self.lock.close()
            self.lock = SingleInstance('strings-guard')
            if not self.lock.acquired:
                return
            self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='synthstrings-guard')
        for identity, future in list(self.futures.items()):
            if not future.done():
                continue
            try:
                if future.result() == 'deferred':
                    del self.futures[identity]
                    continue
            except Exception:
                logging.exception('SynthStrings event check failed')
            self.completed = (self.completed + [identity])[-64:]
            save(self.completed_path, dict(completed=self.completed))
            (self.profile / 'game_text/requests' / (identity + '.json')).unlink(missing_ok=True)
            del self.futures[identity]
        for path in sorted((self.profile / 'game_text/requests').glob('*.json')):
            identity = path.stem
            if identity in self.completed:
                path.unlink(missing_ok=True)
                continue
            if identity in self.futures:
                continue
            if len(self.futures) >= 2:
                break
            request = load(path)
            if request.get('trigger') != 'manual' and current_pids():
                continue
            self.futures[identity] = self.pool.submit(
                check_event, self.profile, self.native, self.stop, request.get('trigger') == 'manual')

    def close(self):
        self.stop.set()
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)
        self.lock.close()
