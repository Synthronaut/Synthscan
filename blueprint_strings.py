"""Keep existing SynthStrings blueprint pools in sync with the native library.

Library/log updates work during play. Localization is loaded by the game at
startup. Only supported reward sections and existing title tags are changed.
"""
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from localization_lock import localization_lock

HEADING = re.compile(r'<EM4>(?:Potential Blueprints|Multiple Blueprint Pools)(?:\s*\([^<]*\))?</EM4>', re.I)
ITEM = re.compile(r'^(\s*-\s*)(?:\[(?:OWNED|X|✔|\s*)\]\s*)?(.+?)(\s*)$')
# Remove category annotations, never identity such as (S1) or magazine capacity.
CATEGORY = re.compile(
    r'\s*\((?:Cooler|Shield|Shield Generator|Power\s*Plant|Powerplant|Quantum Drive|Salvage Mod|Salvage Module|Mining Laser|Mining Head|Radar|Fuel\s*Nozzles?|Weapon|Armor|Clothing|Helmet|Torso|Arms|Legs|Undersuit|Attachment|Optic|Barrel|Underbarrel|Magazine|Utility|Medical|Backpack|Ammo)\)\s*$',
    re.I
)
BASE_SUFFIX = re.compile(r'\s+Base$', re.I)


def normalise_name(name):
    name = re.sub(r'<[^>]*>', '', name).replace('[BP]', '')
    name = re.sub(r'[^a-z0-9]+', ' ', name.casefold()).strip()
    return re.sub(r'^[a-z]{3} [0-9] [a-d] ', '', name)


def item_key(name):
    clean = CATEGORY.sub('', name)
    clean = BASE_SUFFIX.sub('', clean)
    return normalise_name(clean)


SPECIAL_TITLE_MAP = {
    'bhg_bounty_desc_rockcracker_power_001': 'bhg_bounty_title_rockcracker_001',
    'bhg_bounty_desc_rockcracker_zone1_001': 'bhg_bounty_title_rockcracker_001',
    'bhg_bounty_desc_rockcracker_zone2_001': 'bhg_bounty_title_rockcracker_001',
    'northrock_bounty_fps_ugf_boss_desc_001': 'northrock_bounty_fps_title_001',
    'northrock_bounty_fps_ugf_boss_nocivs_desc_001': 'northrock_bounty_fps_title_001',
}


def resolve_title_key(dk, all_keys):
    """Find the corresponding mission title key for a blueprint description key."""
    if dk in SPECIAL_TITLE_MAP and SPECIAL_TITLE_MAP[dk] in all_keys:
        return SPECIAL_TITLE_MAP[dk]
    c1 = re.sub(r'_(?:desc|description)(?=_|$)', '_title', dk)
    if c1 in all_keys:
        return c1
    c2 = re.sub(r'_(?:desc|description)(?=_|$)', '_name', dk)
    if c2 in all_keys:
        return c2
    c3 = re.sub(r'_(?:desc|description).*$', '_title', dk)
    if c3 in all_keys:
        return c3
    c4 = re.sub(r'_(?:desc|description).*$', '_name', dk)
    if c4 in all_keys:
        return c4
    num_m = re.search(r'(_\d+)$', dk)
    if num_m:
        c5 = re.sub(r'_(?:desc|description).*$', r'_title' + num_m.group(1), dk)
        if c5 in all_keys:
            return c5
        c5_name = re.sub(r'_(?:desc|description).*$', r'_name' + num_m.group(1), dk)
        if c5_name in all_keys:
            return c5_name
    parts = dk.split('_')
    if 'desc' in parts:
        idx = parts.index('desc')
        if idx > 1:
            alt = '_'.join(parts[:idx - 1] + ['title'] + parts[idx + 1:])
            if alt in all_keys:
                return alt
            alt_name = '_'.join(parts[:idx - 1] + ['name'] + parts[idx + 1:])
            if alt_name in all_keys:
                return alt_name
    return c1


def annotate_blueprint_text(text, owned_names):
    """Pure transform. Exact identities prevent substring-based false unlocks."""
    from synthstrings_sync import update_title_tag
    owned = {item_key(n) for n in owned_names}
    lines = text.splitlines(keepends=True)
    def key(line):
        return line.partition('=')[0].lstrip('\ufeff').split(',')[0].strip().casefold()
    all_keys = {key(line) for line in lines if '=' in line}
    counts_sets = {}
    desc_updates = title_updates = 0
    for i, line in enumerate(lines):
        left, sep, value = line.partition('=')
        heading = HEADING.search(value) if sep else None
        if not heading:
            continue
        ending = '\r\n' if value.endswith('\r\n') else '\n' if value.endswith('\n') else ''
        body = value[:-len(ending)] if ending else value
        parts = body[heading.end():].split(r'\n')
        seen, have = set(), set()
        active = True
        for j, part in enumerate(parts):
            match = ITEM.fullmatch(part) if active else None
            if match:
                name = match[2]
                identity = item_key(name)
                seen.add(identity)
                if identity in owned:
                    have.add(identity)
                parts[j] = match[1] + ('[OWNED] ' if identity in owned else '[  ] ') + name + match[3]
            elif part.strip() and not re.fullmatch(r'\s*<EM4>.*</EM4>\s*', part, re.I):
                # Explanatory prose ends the section; later instructions are
                # not blueprint rewards. Pool/region/level headings stay intact.
                active = False
        if not seen:
            continue
        tk = resolve_title_key(key(line), all_keys)
        if tk not in counts_sets:
            counts_sets[tk] = (set(have), set(seen))
        else:
            counts_sets[tk][0].update(have)
            counts_sets[tk][1].update(seen)
        updated = left + '=' + body[:heading.end()] + r'\n'.join(parts) + ending
        desc_updates += updated != line
        lines[i] = updated
    counts = {k: (len(h), len(s)) for k, (h, s) in counts_sets.items()}
    for i, line in enumerate(lines):
        if key(line) in counts:
            updated = update_title_tag(line, *counts[key(line)])
            title_updates += updated != line
            lines[i] = updated
    from mining_labels import compact_mining_labels
    result,label_updates=compact_mining_labels(''.join(lines))
    return result, dict(mining_label_updates=label_updates,total_missions_with_bp=len(counts),
        complete_missions=sum(h == n for h, n in counts.values()),
        partial_missions=sum(0 < h < n for h, n in counts.values()),
        desc_updates=desc_updates, title_updates=title_updates,
        owned_blueprints_checked=len(owned_names))


def sync_blueprint_text(ini, owned_names, profile=None):
    """Backup once, preserve bytes outside edited lines, replace atomically."""
    ini = Path(ini)
    with localization_lock(ini):
        before = ini.read_bytes()
        text, stats = annotate_blueprint_text(before.decode('utf-8'), owned_names)
        after = text.encode('utf-8')
        stats['changed'] = after != before
        if after == before:
            return stats
        from game_text_lifecycle import write_text,INI
        if ini.as_posix().lower().endswith('/data/localization/english/global.ini'):
            game=ini.parents[3]
            if profile is None:
                from installation import PROFILE
                profile=PROFILE
            write_text(game,INI,after,profile)
        else:
            raise ValueError('Expected the game localization path; recovery copies belong in AppData')
        return stats


def synced_blueprint_names(directory):
    """Names from verified BlueprintLibraryService snapshot, if present."""
    path = Path(directory) / 'blueprint_library_snapshot.json'
    if not path.exists():
        return set()
    try:
        from telemetry_ipc import read_shared_json
        data = read_shared_json(path, limit=4 * 1024 * 1024) or {}
        if not data.get('own_character_verified'):
            return set()
        return {str(n).strip() for n in (data.get('names') or []) if str(n).strip()}
    except Exception:
        return set()


def native_owned_names(path, return_denied=False):
    """Native records only; missing/incomplete files must never mean zero owned."""
    raw = Path(path).read_bytes()
    if not raw.endswith(b'\n'):
        raise ValueError('Blueprint library is being written; retrying')
    owned, denied = set(), set()
    for line in raw.decode('utf-8-sig').splitlines():
        if not line or line.startswith('#'):
            continue
        fields = line.split('\t')
        if fields[0] in ('owned', 'not-owned'):
            if len(fields) < 3 or not fields[2].strip():
                raise ValueError('Incomplete blueprint record; retrying')
            (owned if fields[0] == 'owned' else denied).add(fields[2])
    denied_keys = {normalise_name(n) for n in denied}
    filtered = {n for n in owned if normalise_name(n) not in denied_keys}
    return (filtered, denied_keys) if return_denied else filtered


class BlueprintTextSync:
    """Poll in every HUD mode, including while the game is closed."""
    def __init__(self, directory, game_log):
        self.directory = Path(directory)
        self.game_log = Path(game_log)
        self.stamp = None
        self.next_check = 0

    def tick(self, now=None):
        from telemetry_ipc import publish_json
        now = time.time() if now is None else now
        if now < self.next_check:
            return
        self.next_check = now + 3
        channel = self.game_log.parent
        name = channel.name.upper()
        filename = 'owned_blueprints.txt' if name in ('LIVE', 'HOTFIX') else f'owned_blueprints_{name}.txt'
        library = self.directory / filename
        synced = self.directory / 'blueprint_library_snapshot.json'
        from game_text_lifecycle import enabled
        if not enabled(channel,self.directory):
            publish_json(self.directory/'blueprint_strings_status.json',dict(at=now,ok=True,enabled=False,changed=False));return
        ini = channel / 'Data/Localization/english/global.ini'
        if not ini.is_file():
            publish_json(self.directory/'blueprint_strings_status.json',dict(at=now,ok=True,enabled=True,changed=False,waiting_for_heal=True));return
        def stamp():
            syn_st = synced.stat() if (name in ('LIVE', 'HOTFIX') and synced.exists()) else None
            return (library.stat().st_mtime_ns, library.stat().st_size, ini.stat().st_mtime_ns, ini.stat().st_size,
                    syn_st.st_mtime_ns if syn_st else 0)
        try:
            before = stamp()
            if before == self.stamp:
                return
            owned, denied_keys = native_owned_names(library, return_denied=True)
            if name in ('LIVE', 'HOTFIX'):
                for sname in synced_blueprint_names(self.directory):
                    if normalise_name(sname) not in denied_keys:
                        owned.add(sname)
            stats = sync_blueprint_text(ini, owned, self.directory)
            after = stamp()
            if after[:2] != before[:2]:
                raise ValueError('Blueprint library changed during sync; retrying')
            self.stamp = after
            publish_json(self.directory / 'blueprint_strings_status.json', dict(
                at=now, ok=True, channel=name, requires_game_text_reload=True, **stats))
        except (OSError, ValueError, TimeoutError) as exc:
            publish_json(self.directory / 'blueprint_strings_status.json', dict(at=now, ok=False, error=str(exc)))
