"""Automatic post-patch SynthStrings healer using local StarBreaker data.

Extracts the current patch's English global.ini and contract/blueprint DCB
records directly from Data.p4k (reusing any already-extracted cache for the
same BuildId), diffs against the previous base text, and builds a complete,
validated global.ini with live blueprint pools, ownership tags, and compact
mining/harvestable labels.
"""
from collections import OrderedDict, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from blueprint_strings import (
    annotate_blueprint_text,
    item_key,
    native_owned_names,
    synced_blueprint_names,
)
from synthstrings_sync import strip_blueprint_pool_from_title
from mining_labels import compact_mining_labels

ROOT = Path(__file__).resolve().parent
MARKER_KEY = 'synthscan_game_texts'
STARBREAKER = ROOT / 'third_party/starbreaker/v0.3.2/starbreaker.exe'
STARBREAKER_PROVENANCE = ROOT / 'third_party/starbreaker/v0.3.2/download_provenance.json'
SYSTEMS = ('Stanton', 'Pyro', 'Nyx')

_DCB_FILTERS = (
    '**/{contracts/contractgenerator,contracts/contracttemplates,crafting/blueprints,crafting/blueprintrewards}/**',
    '**/{factions/factionreputation,reputation/standings,entities/scitem,scitemmanufacturer}/**',
)


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _verified_starbreaker():
    if not STARBREAKER.is_file():
        raise FileNotFoundError('StarBreaker extractor is missing')
    if STARBREAKER_PROVENANCE.is_file():
        prov = json.loads(STARBREAKER_PROVENANCE.read_text(encoding='utf-8'))
        expected = next((p['sha256'] for p in prov.get('files', []) if p.get('name') == 'starbreaker.exe'), None)
        if expected and _sha256(STARBREAKER) != expected:
            raise ValueError('StarBreaker binary does not match its verified digest')
    return STARBREAKER


def _run_starbreaker(args, cancel=None):
    binary = _verified_starbreaker()
    env = os.environ.copy()
    env.pop('SC_DATA_P4K', None)
    env['RAYON_NUM_THREADS'] = '2'
    cmd = [str(binary), *args, '--mem-cap', '2048']
    flags = (0x08000000 | 0x00004000) if os.name == 'nt' else 0
    if cancel is None:
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600, creationflags=flags)
        if res.returncode:
            raise RuntimeError((res.stderr or res.stdout)[-1000:] or f'StarBreaker exited with {res.returncode}')
        return
    if cancel.is_set():
        raise ValueError('SynthStrings preparation was stopped')
    with subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE, text=True, creationflags=flags) as proc:
        deadline = time.monotonic() + 600
        while True:
            try:
                code = proc.wait(timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                if cancel.is_set() or time.monotonic() >= deadline:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=2)
                    raise ValueError('SynthStrings preparation was stopped before activation')
        if code:
            err = proc.stderr.read() if proc.stderr else ''
            raise RuntimeError(err[-1000:] or f'StarBreaker exited with {code}')


def _existing_reference_cache(profile, build_id):
    candidates = [
        Path(profile).parent / 'reference' / build_id,
        ROOT / 'research/game_reference_cache' / build_id,
    ]
    for root in candidates:
        records = root / 'records'
        loc_root = root / 'localization'
        if (records / 'libs/foundry/records/contracts/contractgenerator').is_dir() and loc_root.is_dir():
            ini = next(loc_root.rglob('global.ini'), None)
            if ini and ini.is_file():
                return ini, records
    return None, None


def extract_patch_inputs(game, profile, source, cancel=None):
    """Return (base_ini_bytes, records_dir_or_None) for the installed build."""
    game = Path(game).resolve()
    build_id = source.get('build') or ''
    fingerprint = source.get('fingerprint') or ''
    key = hashlib.sha256(os.path.normcase(str(game)).encode()).hexdigest()
    cache_dir = Path(profile) / 'game_text' / key / 'base_cache'
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_ini = cache_dir / f'{build_id}.ini'
    cached_meta = cache_dir / f'{build_id}.json'
    cached_records = cache_dir / f'{build_id}_records'

    ref_ini, ref_records = _existing_reference_cache(profile, build_id)
    base_bytes = None
    if cached_ini.is_file() and cached_meta.is_file():
        try:
            meta = json.loads(cached_meta.read_text(encoding='utf-8'))
            if meta.get('fingerprint') == fingerprint:
                base_bytes = cached_ini.read_bytes()
        except (OSError, ValueError):
            base_bytes = None
    if base_bytes is None and ref_ini is not None:
        base_bytes = ref_ini.read_bytes()
        cached_ini.write_bytes(base_bytes)
        cached_meta.write_text(json.dumps(dict(build=build_id, fingerprint=fingerprint)), encoding='utf-8')

    if base_bytes is None:
        with tempfile.TemporaryDirectory(dir=cache_dir) as tmp:
            tmp_loc = Path(tmp) / 'loc'
            _run_starbreaker(['p4k', 'extract', '--p4k', str(game / 'Data.p4k'),
                              '--filter', '**/english/global.ini', '--max-threads', '1', '-o', str(tmp_loc)], cancel)
            extracted = next(tmp_loc.rglob('global.ini'), None)
            if not extracted:
                raise FileNotFoundError('Could not extract Data/Localization/english/global.ini from Data.p4k')
            base_bytes = extracted.read_bytes()
        cached_ini.write_bytes(base_bytes)
        cached_meta.write_text(json.dumps(dict(build=build_id, fingerprint=fingerprint)), encoding='utf-8')

    records_dir = ref_records
    if records_dir is None:
        rec_ready = cached_records / '.ready'
        if not (rec_ready.is_file() and rec_ready.read_text(encoding='utf-8').strip() == fingerprint):
            if cached_records.exists():
                shutil.rmtree(cached_records, ignore_errors=True)
            cached_records.mkdir(parents=True, exist_ok=True)
            try:
                for pat in _DCB_FILTERS:
                    _run_starbreaker(['dcb', 'extract', '--p4k', str(game / 'Data.p4k'),
                                      '--format', 'json', '--filter', pat, '-o', str(cached_records)], cancel)
                rec_ready.write_text(fingerprint, encoding='utf-8')
            except Exception:
                shutil.rmtree(cached_records, ignore_errors=True)
                return base_bytes, None
        records_dir = cached_records

    for old in cache_dir.iterdir():
        if not old.name.startswith(build_id):
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
            else:
                old.unlink(missing_ok=True)
    return base_bytes, records_dir


def _walk_nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_nodes(child)


def _ref_path(records_root, reference):
    if isinstance(reference, dict):
        reference = reference.get('_RecordPath_')
    if not isinstance(reference, str):
        return None
    m = re.search(r'(?:^|/)libs/foundry/records/(.+)$', reference.replace('\\', '/'), re.I)
    if not m:
        return None
    target = (records_root / 'libs/foundry/records' / m[1]).resolve()
    return target if target.is_relative_to(records_root) and target.is_file() else None


def _parse_ini_lines(text):
    rows = text.splitlines(keepends=True)
    values = {}
    for line in rows:
        key, sep, val = line.rstrip('\r\n').partition('=')
        if sep and key:
            clean = key.lstrip('\ufeff').strip()
            values[clean.split(',')[0].strip().casefold()] = val
    return rows, values


def _loc_text(loc_map, key, fallback=''):
    if not key:
        return fallback
    val = loc_map.get(key.lstrip('@').casefold(), '')
    if not val or val in ('PLACEHOLDER', 'UNINITIALIZED'):
        return fallback
    return re.sub(r'<[^>]+>', '', val).replace('\\n', ' ').strip()


def _load_item_names(records_root, loc_map, bp_catalog_by_tag):
    bp_by_id = {}
    bp_root = records_root / 'libs/foundry/records/crafting/blueprints'
    if not bp_root.is_dir():
        return bp_by_id
    cache = {}
    def read_json(p):
        if p not in cache:
            cache[p] = json.loads(p.read_text(encoding='utf-8'))
        return cache[p]

    for path in bp_root.rglob('*.json'):
        try:
            raw = read_json(path)
        except (OSError, ValueError):
            continue
        rec_id = raw.get('_RecordId_')
        rec_name = raw.get('_RecordName_', '')
        tag = rec_name.split('.', 1)[-1] if '.' in rec_name else rec_name
        bp = (raw.get('_RecordValue_') or {}).get('blueprint') or {}
        proc = bp.get('processSpecificData') or {}
        if proc.get('_Type_') != 'CraftingProcess_Creation':
            continue
        name = ''
        item_type = ''
        size = None
        entity_path = _ref_path(records_root, proc.get('entityClass'))
        if entity_path:
            try:
                eraw = read_json(entity_path)['_RecordValue_']
                comps = [c for c in eraw.get('Components', []) if isinstance(c, dict)]
                attach = next((c.get('AttachDef') for c in comps if c.get('_Type_') == 'SAttachableComponentParams'), {}) or {}
                loc = attach.get('Localization') or next((n for n in _walk_nodes(comps) if n.get('_Type_') == 'SCItemLocalization'), {}) or {}
                name = _loc_text(loc_map, loc.get('Name'))
                name = re.sub(r'^[A-Za-z]{2,5}/[\dSs]+/[A-Da-d]\s+', '', name)
                item_type = attach.get('Type') or ''
                size = attach.get('Size')
            except (OSError, ValueError, KeyError):
                pass
        if not name:
            name = _loc_text(loc_map, bp.get('blueprintName'))
        if not name and tag in bp_catalog_by_tag:
            name = bp_catalog_by_tag[tag].get('name', '')
        if not name:
            slug = tag.replace('BP_CRAFT_', '').strip().casefold()
            name = _loc_text(loc_map, f'item_Name{slug}') or _loc_text(loc_map, f'item_Name_{slug}')
        if not name:
            name = tag.replace('BP_CRAFT_', '').replace('_', ' ').strip()
        if item_type == 'WeaponGun' and size not in (None, ''):
            base = re.sub(r'\s*\(S\d+\)', '', name).strip()
            name = f'{base} S{int(size)}'
        elif item_type in ('PowerPlant', 'Cooler', 'Shield', 'QuantumDrive', 'Radar') and size not in (None, ''):
            kind_label = {'PowerPlant': 'Power Plant', 'QuantumDrive': 'Quantum Drive'}.get(item_type, item_type)
            if kind_label.lower() not in name.lower():
                name = f'{name} {kind_label}'
            name = f'{name} S{int(size)}'
        bp_by_id[rec_id] = dict(id=rec_id, tag=tag, name=name, type=item_type)
    return bp_by_id


def derive_contract_marks(records_dir, loc_map):
    """Derive live title and description blueprint annotations from DCB JSONs."""
    records_root = Path(records_dir).resolve()
    bp_catalog_by_tag = {}
    catalog_path = ROOT / 'blueprints_catalog.json'
    if catalog_path.is_file():
        try:
            cat = json.loads(catalog_path.read_text(encoding='utf-8'))
            items = cat.get('items', cat) if isinstance(cat, dict) else cat
            if isinstance(items, dict):
                items = items.values()
            for entry in items:
                if isinstance(entry, dict) and entry.get('tag'):
                    bp_catalog_by_tag[entry['tag']] = entry
        except (OSError, ValueError):
            pass

    bp_by_id = _load_item_names(records_root, loc_map, bp_catalog_by_tag)

    pools = {}
    pool_root = records_root / 'libs/foundry/records/crafting/blueprintrewards'
    if pool_root.is_dir():
        for path in pool_root.rglob('*.json'):
            try:
                raw = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            pool_id = raw.get('_RecordId_')
            pool_name = (raw.get('_RecordName_') or '').split('.', 1)[-1]
            rewards = (raw.get('_RecordValue_') or {}).get('blueprintRewards') or []
            items = []
            for rew in rewards:
                rp = _ref_path(records_root, rew.get('blueprintRecord'))
                if rp:
                    try:
                        bid = json.loads(rp.read_text(encoding='utf-8')).get('_RecordId_')
                        if bid in bp_by_id:
                            items.append(bp_by_id[bid])
                    except (OSError, ValueError):
                        continue
            if pool_id and items:
                pools[pool_id] = dict(name=pool_name, items=items)

    template_titles = {}
    tpl_root = records_root / 'libs/foundry/records/contracts/contracttemplates'
    if tpl_root.is_dir():
        for path in tpl_root.rglob('*.json'):
            try:
                raw = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            tid = raw.get('_RecordId_')
            val = raw.get('_RecordValue_') or {}
            disp = ((val.get('contractClass') or {}).get('contractDisplayInfo')
                    or val.get('contractDisplayInfo') or {}).get('displayString') or []
            for s in disp:
                if isinstance(s, str) and s.lstrip('@') and not s.lstrip('@').startswith('LOC_'):
                    template_titles[tid] = s.lstrip('@').casefold()
                    break

    standings = {}
    std_root = records_root / 'libs/foundry/records/reputation/standings'
    if std_root.is_dir():
        for path in std_root.rglob('*.json'):
            try:
                raw = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            sid = raw.get('_RecordId_')
            disp = (raw.get('_RecordValue_') or {}).get('displayName')
            if sid:
                standings[sid] = _loc_text(loc_map, disp)

    usage = defaultdict(lambda: {'bp': 0, 'none': 0})
    by_title = defaultdict(list)
    by_desc = defaultdict(list)

    gen_root = records_root / 'libs/foundry/records/contracts/contractgenerator'
    if gen_root.is_dir():
        for path in gen_root.rglob('*.json'):
            try:
                raw = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            for node in _walk_nodes(raw.get('_RecordValue_')):
                if node.get('_Type_') not in ('Contract', 'CareerContract'):
                    continue
                if node.get('notForRelease'):
                    continue
                params = (node.get('paramOverrides') or {}).get('stringParamOverrides') or []
                tk = ''
                dk = ''
                for p in params:
                    if p.get('param') == 'Title' and p.get('value'):
                        tk = str(p['value']).lstrip('@').casefold()
                    elif p.get('param') == 'Description' and p.get('value'):
                        dk = str(p['value']).lstrip('@').casefold()
                if not tk:
                    tp = _ref_path(records_root, node.get('template'))
                    if tp:
                        try:
                            tid = json.loads(tp.read_text(encoding='utf-8')).get('_RecordId_')
                            tk = template_titles.get(tid, '')
                        except (OSError, ValueError):
                            pass
                results = ((node.get('contractResults') or {}).get('contractResults')) or []
                bp_pools = []
                for res in results:
                    if isinstance(res, dict) and res.get('_Type_') == 'BlueprintRewards':
                        pp = _ref_path(records_root, res.get('blueprintPool'))
                        if pp:
                            try:
                                pid = json.loads(pp.read_text(encoding='utf-8')).get('_RecordId_')
                                if pid in pools:
                                    bp_pools.append((float(res.get('chance') or 1.0), pools[pid]))
                            except (OSError, ValueError):
                                continue
                has_bp = bool(bp_pools)
                for key in (tk, dk):
                    if key:
                        usage[key]['bp' if has_bp else 'none'] += 1
                if has_bp:
                    rec = dict(title_key=tk, desc_key=dk, debug=node.get('debugName') or '', pools=bp_pools)
                    if tk:
                        by_title[tk].append(rec)
                    if dk:
                        by_desc[dk].append(rec)

    return dict(usage=usage, by_title=by_title, by_desc=by_desc, blueprint_count=len(bp_by_id))


def _load_owned_names(game, profile):
    owned = set()
    try:
        from blueprint_db import BlueprintManager
        bpm = BlueprintManager()
        owned.update(bp.get('name', k) for k, bp in bpm.blueprints.items() if isinstance(bp, dict))
    except Exception:
        pass
    channel_name = Path(game).name.upper()
    filename = 'owned_blueprints.txt' if channel_name in ('LIVE', 'HOTFIX') else f'owned_blueprints_{channel_name}.txt'
    owned_txt = Path(profile) / filename
    if owned_txt.is_file():
        try:
            owned.update(native_owned_names(owned_txt))
        except Exception:
            pass
    if channel_name in ('LIVE', 'HOTFIX'):
        try:
            owned.update(synced_blueprint_names(profile))
        except Exception:
            pass
    return owned


def _format_desc_block(records, only_some, owned_keys):
    seen_pools = OrderedDict()
    for rec in records:
        for chance, pool in rec['pools']:
            seen_pools.setdefault(pool['name'], (chance, pool['items']))
    all_items = OrderedDict()
    for _chance, items in seen_pools.values():
        for item in items:
            all_items.setdefault(item_key(item['name']), item['name'])
    if not all_items:
        return ''
    lines = ['<EM4>Potential Blueprints</EM4>']
    if only_some:
        lines.append('Only some variants pay out')
    for identity, name in sorted(all_items.items(), key=lambda pair: pair[1].casefold()):
        tag = '[OWNED]' if identity in owned_keys else '[  ]'
        lines.append(f'- {tag} {name}')
    return r'\n\n' + r'\n'.join(lines)


def _format_title_tag(records, only_some, owned_keys):
    identities = {item_key(item['name']) for rec in records for _c, pool in rec['pools'] for item in pool['items']}
    if not identities:
        return ''
    have = sum(1 for ident in identities if ident in owned_keys)
    total = len(identities)
    star = '*' if only_some else ''
    if have == total:
        return f' [ALL BP OWNED]{star}'
    if have > 0:
        return f' <EM4>[BP: {total - have} LEFT]{star}</EM4>'
    return f' <EM4>[BP{star}]</EM4>'


def render_healed_global_ini(base_bytes, owned_names, records_dir=None, custom_overrides=None,
                             previous_base_bytes=None, version_label='SynthScan'):
    """Build a complete, healed global.ini and diff report from fresh base bytes."""
    has_bom = base_bytes.startswith(b'\xef\xbb\xbf')
    text = base_bytes.decode('utf-8-sig')
    crlf = '\r\n' in text
    nl = '\r\n' if crlf else '\n'
    rows, loc_map = _parse_ini_lines(text)
    owned_keys = {item_key(n) for n in owned_names}

    if custom_overrides is None:
        custom_path = ROOT / 'data/custom_synthstrings.json'
        if custom_path.is_file():
            try:
                custom_overrides = json.loads(custom_path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                custom_overrides = {}
        else:
            custom_overrides = {}

    marks = derive_contract_marks(records_dir, loc_map) if records_dir else None
    seen_custom = set()
    custom_applied = 0
    mining_applied = 0
    title_marked = 0
    desc_marked = 0

    out_lines = []
    for line in rows:
        raw_line = line.rstrip('\r\n')
        ending = line[len(raw_line):]
        key_part, sep, val_part = raw_line.partition('=')
        if not sep or not key_part:
            out_lines.append(line)
            continue
        bom = '\ufeff' if key_part.startswith('\ufeff') else ''
        k_clean = key_part.lstrip('\ufeff').strip()
        k_base = k_clean.split(',')[0].strip().casefold()

        # Skip any previous SynthScan ownership marker in base
        if k_base == MARKER_KEY:
            continue

        # 1. Explicit custom overrides (checked against title-bloat guard)
        if k_clean in custom_overrides:
            val_override = str(custom_overrides[k_clean])
            if not (('desc' not in k_base and re.search(r'(?:title|_name(?:_|$)|_label(?:_|$))', k_base))
                    and ('potential blueprints' in val_override.casefold() or 'multiple blueprint pools' in val_override.casefold())):
                seen_custom.add(k_clean)
                val_part = val_override
                custom_applied += 1

        rebuilt = f'{bom}{k_clean}={val_part}{ending}'

        # 2. Compact mining / harvestable labels
        compacted, changed_mining = compact_mining_labels(rebuilt)
        if changed_mining:
            mining_applied += 1
            rebuilt = compacted
        if rebuilt.startswith('hud_scanning_cat_harvestables='):
            rebuilt = f'hud_scanning_cat_harvestables=Harv{ending}'
            mining_applied += 1
        if 'Potential Harvestables:' in rebuilt:
            rebuilt = rebuilt.replace('Potential Harvestables:', 'Potential Harv:')
        if 'Potential Harv:' in rebuilt:
            rebuilt = rebuilt.replace('Flareweed Stalk', 'Stock').replace('Amiant Pod', 'Pod')

        # 3. Strip any accidental blueprint pools from title/name/label keys
        rebuilt, _ = strip_blueprint_pool_from_title(rebuilt)

        # 4. Dynamic contract blueprint annotations from live DCB records
        if marks is not None:
            r_no_end = rebuilt.rstrip('\r\n')
            r_end = rebuilt[len(r_no_end):]
            if k_base in marks['by_desc'] and 'potential blueprints' not in r_no_end.casefold() and 'blueprints' not in r_no_end.casefold():
                only_some = marks['usage'][k_base]['none'] > 0
                block = _format_desc_block(marks['by_desc'][k_base], only_some, owned_keys)
                if block:
                    rebuilt = r_no_end + block + r_end
                    desc_marked += 1
            elif k_base in marks['by_title'] and '[BP' not in r_no_end and '[ALL BP OWNED]' not in r_no_end:
                only_some = marks['usage'][k_base]['none'] > 0
                tag = _format_title_tag(marks['by_title'][k_base], only_some, owned_keys)
                if tag:
                    rebuilt = r_no_end + tag + r_end
                    title_marked += 1

        out_lines.append(rebuilt)

    # Append custom keys not present in base global.ini
    for k_custom, v_custom in custom_overrides.items():
        if k_custom not in seen_custom:
            k_low = k_custom.split(',')[0].strip().casefold()
            if k_low not in loc_map and k_low != MARKER_KEY:
                v_str = str(v_custom)
                if (('desc' not in k_low and re.search(r'(?:title|_name(?:_|$)|_label(?:_|$))', k_low))
                        and ('potential blueprints' in v_str.casefold() or 'multiple blueprint pools' in v_str.casefold())):
                    continue
                out_lines.append(f'{k_custom}={v_str}{nl}')
                custom_applied += 1

    joined = ''.join(out_lines)
    # Run annotate_blueprint_text so any existing Potential Blueprints sections stay synced
    joined, _ = annotate_blueprint_text(joined, owned_names)
    if not joined.endswith(('\n', '\r\n')):
        joined += nl
    joined += f'{MARKER_KEY}=Written by SynthScan ({version_label}). Manage in SynthScan Text settings.{nl}'

    rendered_bytes = ('\ufeff' if has_bom else '').encode('utf-8') + joined.lstrip('\ufeff').encode('utf-8')

    diff_summary = dict(total_keys=len(loc_map), added_keys=[], removed_keys=[], changed_keys=0)
    if previous_base_bytes:
        try:
            _, prev_map = _parse_ini_lines(previous_base_bytes.decode('utf-8-sig', errors='replace'))
            diff_summary['added_keys'] = sorted(set(loc_map) - set(prev_map))[:100]
            diff_summary['removed_keys'] = sorted(set(prev_map) - set(loc_map))[:100]
            diff_summary['added_count'] = len(set(loc_map) - set(prev_map))
            diff_summary['removed_count'] = len(set(prev_map) - set(loc_map))
            diff_summary['changed_keys'] = sum(1 for k in set(loc_map) & set(prev_map) if loc_map[k] != prev_map[k])
        except Exception:
            pass

    report = dict(
        keys=len(loc_map),
        custom_overrides_applied=custom_applied,
        mining_labels_applied=mining_applied,
        title_marked=title_marked,
        desc_marked=desc_marked,
        dcb_derived=marks is not None,
        blueprint_records=marks['blueprint_count'] if marks else 0,
        diff=diff_summary,
        healed_at=time.time(),
    )
    return rendered_bytes, report


def heal_channel(game, profile, source, cancel=None):
    """Extract, heal, and return (base_bytes, rendered_bytes, report) for a channel."""
    game = Path(game).resolve()
    key = hashlib.sha256(os.path.normcase(str(game)).encode()).hexdigest()
    channel_dir = Path(profile) / 'game_text' / key
    channel_dir.mkdir(parents=True, exist_ok=True)
    prev_base_path = channel_dir / 'last_base.ini'
    previous_base = prev_base_path.read_bytes() if prev_base_path.is_file() else None

    base_bytes, records_dir = extract_patch_inputs(game, profile, source, cancel=cancel)
    owned_names = _load_owned_names(game, profile)
    from custom_menu_texts import resolve_menu_overrides
    menu_overrides = resolve_menu_overrides(profile, game_dir=game)
    combined_custom = None
    if menu_overrides:
        custom_path = ROOT / 'data/custom_synthstrings.json'
        try:
            combined_custom = json.loads(custom_path.read_text(encoding='utf-8')) if custom_path.is_file() else {}
        except (OSError, ValueError):
            combined_custom = {}
        combined_custom.update(menu_overrides)
    rendered_bytes, report = render_healed_global_ini(
        base_bytes,
        owned_names,
        records_dir=records_dir,
        custom_overrides=combined_custom,
        previous_base_bytes=previous_base,
        version_label=source.get('version') or 'SynthScan',
    )
    report['allowed_override_keys'] = sorted(menu_overrides.keys())
    prev_base_path.write_bytes(base_bytes)
    (channel_dir / 'heal_report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return base_bytes, rendered_bytes, report
