"""Export real base stats, attachment modifiers, and crafting breakpoints from Data.p4k.

Outputs `data/crafting_stats.json` used by Blueprint Library and `craft_planner.py`
for whole-weapon stats, completion bars, attachment comparison, Super Heavy armor
effectiveness, and Power Plant discrete Power Pip breakpoints.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from game_records import GameRecords


ARMOR_TIERS = [
    {'id': 'light', 'label': 'Light', 'dr': 0.20, 'mult': 0.80, 'cap': 0.0},
    {'id': 'medium', 'label': 'Medium', 'dr': 0.30, 'mult': 0.70, 'cap': 0.0},
    {'id': 'heavy', 'label': 'Heavy', 'dr': 0.40, 'mult': 0.60, 'cap': 0.0},
    {'id': 'heavy_crafted', 'label': 'Heavy Q1k', 'dr': 0.46, 'mult': 0.54, 'cap': 0.0},
    {'id': 'super_heavy', 'label': 'Super Heavy', 'dr': 0.875, 'mult': 0.125, 'cap': 45.0},
]


def _resolve_ref(records_root: Path, ref: str | dict | None) -> Path | None:
    if isinstance(ref, dict):
        ref = ref.get('_RecordPath_') or ''
    if not isinstance(ref, str) or not ref:
        return None
    clean = ref.replace('file://./', '').lstrip('./').replace('\\', '/')
    while clean.startswith('../'):
        clean = clean[3:]
    cand = records_root / clean
    return cand if cand.is_file() else None


def _extract_fps_weapon(records_root: Path, rec_path: Path) -> dict | None:
    try:
        raw = json.loads(rec_path.read_text(encoding='utf-8'))['_RecordValue_']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    comps = [c for c in (raw.get('Components') or []) if isinstance(c, dict)]
    wcomp = next((c for c in comps if c.get('_Type_') == 'SCItemWeaponComponentParams'), None)
    if not wcomp:
        return None

    mag_path = _resolve_ref(records_root, wcomp.get('ammoContainerRecord'))
    ammo_path = None
    mag_cap = 0
    if mag_path:
        try:
            mag_raw = json.loads(mag_path.read_text(encoding='utf-8'))['_RecordValue_']
            m_comps = [c for c in (mag_raw.get('Components') or []) if isinstance(c, dict)]
            acomp = next((c for c in m_comps if c.get('_Type_') == 'SAmmoContainerComponentParams'), None)
            if acomp:
                mag_cap = int(acomp.get('maxAmmoCount') or acomp.get('initialAmmoCount') or 0)
                ammo_path = _resolve_ref(records_root, acomp.get('ammoParamsRecord'))
        except (OSError, ValueError, KeyError, TypeError):
            pass
    if not ammo_path:
        acomp = next((c for c in comps if c.get('_Type_') == 'SAmmoContainerComponentParams'), None)
        if acomp:
            mag_cap = int(acomp.get('maxAmmoCount') or acomp.get('initialAmmoCount') or 0)
            ammo_path = _resolve_ref(records_root, acomp.get('ammoParamsRecord'))
    if not ammo_path:
        return None

    try:
        ammo = json.loads(ammo_path.read_text(encoding='utf-8'))['_RecordValue_']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    proj = ammo.get('projectileParams') or {}
    dmg = proj.get('damage') or {}
    phys = float(dmg.get('DamagePhysical') or 0.0)
    ener = float(dmg.get('DamageEnergy') or 0.0)
    dist = float(dmg.get('DamageDistortion') or 0.0)
    base_ammo_dmg = phys + ener
    if base_ammo_dmg <= 0:
        return None

    # Primary firing mode stats (alpha, RPM, pellets, spread) & base ADS aimAction
    rpm = 0.0
    pellets = 1
    dmg_mult = 1.0
    spread_min = 0.0
    spread_atk = 0.0
    for fa in (wcomp.get('fireActions') or []):
        act = fa
        if fa.get('_Type_') == 'SWeaponActionSequenceParams':
            seq = fa.get('sequenceEntries') or []
            if seq:
                act = (seq[0].get('weaponAction') or {})
        fr = float(act.get('fireRate') or 0.0)
        lp = act.get('launchParams') or {}
        if fr > 0 or lp.get('pelletCount'):
            rpm = max(rpm, fr)
            pellets = max(1, int(lp.get('pelletCount') or 1))
            dmg_mult = float(lp.get('damageMultiplier') or 1.0)
            sp = lp.get('spreadParams') or {}
            spread_min = float(sp.get('min') or 0.0)
            spread_atk = float(sp.get('attack') or 0.0)
            break

    aim_act = wcomp.get('aimAction') or {}
    ads_sec = float(aim_act.get('zoomTime') or 0.30)
    base_zoom = float(aim_act.get('zoomScale') or 1.2)

    alpha = round(base_ammo_dmg * pellets * dmg_mult, 3)
    speed = float(ammo.get('speed') or 0.0)

    # Check barrel, optic, and underbarrel ports so compatible attachment sizes are exact
    barrel_size = 0
    optic_size = 0
    underbarrel_size = 0
    port_comp = next((c for c in comps if c.get('_Type_') == 'SItemPortContainerComponentParams'), None)
    if port_comp:
        for port in (port_comp.get('Ports') or []):
            pname = str(port.get('Name') or '').lower()
            sz = int(port.get('MaxSize') or port.get('MinSize') or 0)
            if pname == 'barrel_attach':
                barrel_size = sz
            elif pname == 'optics_attach':
                optic_size = sz
            elif pname == 'underbarrel_attach':
                underbarrel_size = sz

    return dict(
        category='fps_weapon',
        alpha=alpha,
        physical=round(phys * pellets * dmg_mult, 3),
        energy=round(ener * pellets * dmg_mult, 3),
        distortion=round(dist * pellets * dmg_mult, 3),
        pellets=pellets,
        rpm=round(rpm, 1),
        speed=round(speed, 1),
        ads_sec=round(ads_sec, 3),
        base_zoom=round(base_zoom, 2),
        spread_min=round(spread_min, 2),
        spread_atk=round(spread_atk, 2),
        mag=mag_cap,
        head_mult=1.5,
        chest_mult=1.0,
        barrel_size=barrel_size,
        optic_size=optic_size,
        underbarrel_size=underbarrel_size,
        underbarrel=underbarrel_size > 0,
    )


_SKIP_ATT_STEMS = (
    'fakeoptic', 'template', 'weaponmount', '_tint', '_lamp', '_store',
    '_acid', '_chromic', '_imp', '_sunset', '_sf01', '_firerats',
    '_collector', '_sniperglint', '_prop',
)


def _fmt_pct_delta(mult: float, label: str) -> str | None:
    pct = round((mult - 1.0) * 100.0, 1)
    if abs(pct) < 0.05:
        return None
    s = f'{pct:+.1f}'.rstrip('0').rstrip('.')
    return f'{s}% {label}'


def _extract_attachments(store: GameRecords) -> list[dict]:
    weapons_dir = store.root / 'libs/foundry/records/entities/scitem/weapons'
    seen = {}
    out = []
    for p in sorted(weapons_dir.rglob('*.json')):
        stem = p.stem.lower()
        if any(k in stem for k in _SKIP_ATT_STEMS):
            continue
        try:
            rec = store.read(p)['_RecordValue_']
        except (OSError, ValueError, KeyError, TypeError):
            continue
        comps = [c for c in (rec.get('Components') or []) if isinstance(c, dict)]
        mod = next((c for c in comps if c.get('_Type_') == 'SWeaponModifierComponentParams'), None)
        att = next((c.get('AttachDef', {}) for c in comps if c.get('_Type_') == 'SAttachableComponentParams'), {})
        if not isinstance(att, dict):
            continue
        sub = str(att.get('SubType') or att.get('Type') or '')
        if sub not in ('Barrel', 'BottomAttachment', 'IronSight'):
            continue
        item = store.item(p.relative_to(store.root).as_posix())
        name = str(item.get('name') or '').strip()
        if not name or name.startswith('@') or '<' in name:
            continue
        size = int(att.get('Size') or item.get('size') or 1)
        ws = (mod or {}).get('modifier', {}).get('weaponStats') or {}
        rc = ws.get('recoilModifier') or {}
        sm = ws.get('spreadModifier') or {}
        am = ws.get('aimModifier') or {}
        curve_rot = (rc.get('curveRecoil') or {}).get('rotationModifiers') or {}
        curve_pos = (rc.get('curveRecoil') or {}).get('positionModifiers') or {}

        dmg_m = round(float(ws.get('damageMultiplier') or 1.0), 4)
        rpm_m = round(float(ws.get('fireRateMultiplier') or 1.0), 4)
        spd_m = round(float(ws.get('projectileSpeedMultiplier') or 1.0), 4)
        snd_m = round(float(ws.get('soundRadiusMultiplier') or 1.0), 4)
        rec_m = round(float(rc.get('fireRecoilStrengthMultiplier') or 1.0), 4)
        vis_vals = [
            float(curve_rot.get('xMaxValueModifier') or 1.0),
            float(curve_pos.get('yMaxValueModifier') or 1.0),
        ]
        vis_rec_m = round(min(vis_vals) if any(v < 1.0 for v in vis_vals) else max(vis_vals), 4)
        spr_m = round(float(sm.get('attackMultiplier') or sm.get('firstAttackMultiplier') or 1.0), 4)
        ads_m = round(float(am.get('zoomTimeScale') or 1.0), 4)
        zoom = round(float(am.get('zoomScale') or 1.0), 2)
        zoom2 = round(float(am.get('secondZoomScale') or 1.0), 2)

        slot_kind = 'barrel' if sub == 'Barrel' else ('underbarrel' if sub == 'BottomAttachment' else 'optic')
        # Deduplicate by (slot_kind, size, name) so every distinct named barrel/laser/optic appears
        key = (slot_kind, size, name)
        if slot_kind == 'barrel' and (dmg_m, rpm_m, spd_m, snd_m, rec_m, vis_rec_m, spr_m, ads_m) == (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0):
            continue
        if key in seen:
            continue
        seen[key] = True

        parts = []
        if slot_kind == 'optic' and (zoom > 1.0 or zoom2 > 1.0):
            z1 = f'{zoom:g}x'
            if zoom2 > 1.01 and abs(zoom2 - zoom) > 0.05:
                lo, hi = min(zoom, zoom2), max(zoom, zoom2)
                parts.append(f'{lo:g}x-{hi:g}x')
            else:
                parts.append(z1)
        for mult, lbl in (
            (dmg_m, 'Dmg'),
            (rpm_m, 'RPM'),
            (spr_m, 'Spread'),
            (rec_m, 'Recoil'),
            (vis_rec_m, 'VisRec'),
            (ads_m, 'ADS'),
            (snd_m, 'Noise'),
            (spd_m, 'Vel'),
        ):
            s = _fmt_pct_delta(mult, lbl)
            if s:
                parts.append(s)
        if not parts:
            parts.append('Light · No stat Δ' if slot_kind == 'underbarrel' else 'Iron/Standard')

        out.append(dict(
            name=name,
            subtype=sub,
            slot_kind=slot_kind,
            size=size,
            damage_mult=dmg_m,
            fire_rate_mult=rpm_m,
            speed_mult=spd_m,
            sound_mult=snd_m,
            recoil_mult=rec_m,
            vis_recoil_mult=vis_rec_m,
            spread_mult=spr_m,
            ads_mult=ads_m,
            zoom=zoom,
            second_zoom=zoom2,
            summary=' · '.join(parts[:3]),
        ))
    kind_ord = {'barrel': 0, 'underbarrel': 1, 'optic': 2}
    out.sort(key=lambda a: (kind_ord.get(a['slot_kind'], 9), a['size'], -a['damage_mult'], -a['fire_rate_mult'], a['spread_mult'], a['zoom'], a['name']))
    return out


def _extract_slot_pip_tables(store: GameRecords, bp_raw: dict) -> list[dict]:
    tables = []
    opts = (((bp_raw.get('blueprint') or {}).get('tiers') or [{}])[0]
            .get('recipe', {}).get('costs', {}).get('mandatoryCost', {}).get('options') or [])
    for idx, opt in enumerate(opts):
        slot_name = store.text((opt.get('nameInfo') or {}).get('displayName'),
                               (opt.get('nameInfo') or {}).get('debugName', '').title())
        ranges = []
        for ctx in (opt.get('context') or []):
            if not isinstance(ctx, dict):
                continue
            gpm = ctx.get('gameplayPropertyModifiers')
            if not isinstance(gpm, dict):
                continue
            for mod in (gpm.get('gameplayPropertyModifiers') or []):
                if not isinstance(mod, dict):
                    continue
                prop = store.value(mod['gameplayPropertyRecord'])
                stat_name = store.text(prop.get('propertyName'), prop.get('propertyName', ''))
                if 'power' not in stat_name.lower() and 'pip' not in stat_name.lower() and 'generation' not in str(mod.get('gameplayPropertyRecord', '')).lower():
                    continue
                for vr in (mod.get('valueRanges') or []):
                    if isinstance(vr, dict) and vr.get('_Type_') == 'CraftingGameplayPropertyModifierValueRange_LinearIntegerAdditive':
                        ranges.append(dict(
                            q_min=int(vr['startQuality']),
                            q_max=int(vr['endQuality']),
                            delta=int(vr['additiveModifierAtStart']),
                        ))
        if ranges:
            ranges.sort(key=lambda r: r['q_min'])
            tables.append(dict(slot_index=idx, slot_name=slot_name, ranges=ranges))
    return tables


def _extract_component(store: GameRecords, bp_raw: dict, entity_path: Path, item_type: str) -> dict | None:
    try:
        raw = store.read(entity_path)['_RecordValue_']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    comps = [c for c in (raw.get('Components') or []) if isinstance(c, dict)]
    health_c = next((c for c in comps if c.get('_Type_') == 'SHealthComponentParams'), None)
    health = float(health_c.get('Health') or 0.0) if health_c else 0.0
    irc = next((c for c in comps if c.get('_Type_') == 'ItemResourceComponentParams'), None)

    base_pips = 0
    if irc:
        for st in (irc.get('states') or []):
            for d in (st.get('deltas') or []):
                if d.get('_Type_') == 'ItemResourceDeltaGeneration':
                    gen = (d.get('generation') or {}).get('resourceAmountPerSecond') or {}
                    if gen.get('_Type_') == 'SPowerSegmentResourceUnit':
                        base_pips = max(base_pips, int(gen.get('units') or 0))
                elif d.get('_Type_') == 'ItemResourceDeltaConversion':
                    gen = (d.get('generation') or {}).get('resourceAmountPerSecond') or {}
                    if gen.get('_Type_') == 'SPowerSegmentResourceUnit':
                        base_pips = max(base_pips, int(gen.get('units') or 0))

    pip_slots = _extract_slot_pip_tables(store, bp_raw)

    if item_type == 'Power Plant':
        return dict(
            category='power_plant',
            base_pips=base_pips,
            health=round(health, 1),
            pip_slots=pip_slots,
        )
    if item_type == 'Shield':
        sc = next((c for c in comps if c.get('_Type_') == 'SCItemShieldGeneratorParams'), None)
        if not sc:
            return None
        return dict(
            category='shield',
            max_hp=round(float(sc.get('MaxShieldHealth') or 0.0), 1),
            regen=round(float(sc.get('MaxShieldRegen') or 0.0), 1),
            downed_delay=round(float(sc.get('DownedRegenDelay') or 0.0), 2),
            damaged_delay=round(float(sc.get('DamagedRegenDelay') or 0.0), 2),
            health=round(health, 1),
        )
    if item_type == 'Quantum Drive':
        qc = next((c for c in comps if c.get('_Type_') == 'SCItemQuantumDriveParams'), None)
        if not qc:
            return None
        params = qc.get('params') or {}
        return dict(
            category='quantum_drive',
            drive_speed_mps=round(float(params.get('driveSpeed') or 0.0), 1),
            cooldown=round(float(params.get('cooldownTime') or 0.0), 2),
            health=round(health, 1),
        )
    if item_type == 'Cooler':
        cool_units = 0.0
        if irc:
            for st in (irc.get('states') or []):
                for d in (st.get('deltas') or []):
                    gen = (d.get('generation') or {})
                    amt = (gen.get('resourceAmountPerSecond') or {})
                    if 'Cooling' in str(gen.get('resource') or '') or 'Coolant' in str(gen.get('resource') or '') or 'Cool' in str(amt.get('_Type_') or ''):
                        cool_units = max(cool_units, float(amt.get('units') or amt.get('amount') or amt.get('value') or 0.0))
        return dict(
            category='cooler',
            cool_rate=round(cool_units, 1),
            health=round(health, 1),
            pip_slots=pip_slots,
        )
    if 'Armor' in item_type or item_type in ('Helmet (Armor)', 'Torso (Armor)', 'Arms (Armor)', 'Legs (Armor)', 'Undersuit (Armor)', 'Backpack (Armor)'):
        ac = next((c for c in comps if c.get('_Type_') == 'SCItemSuitArmorParams'), None)
        if not ac:
            return None
        dr_path = _resolve_ref(store.root, ac.get('damageResistance'))
        mult = 1.0
        cap = 0.0
        if dr_path:
            try:
                dr_raw = store.read(dr_path)['_RecordValue_'].get('damageResistance') or {}
                phys = dr_raw.get('PhysicalResistance') or dr_raw.get('physicalResistance') or {}
                mult = float(phys.get('Multiplier') or phys.get('multiplier') or 1.0)
                cap = float(phys.get('DamageCap') or phys.get('damageCap') or 0.0)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        return dict(
            category='armor',
            base_dr=round(max(0.0, 1.0 - mult), 4),
            damage_cap=round(cap, 1),
            health=round(health, 1),
        )
    return None


def export(store: GameRecords, crafting_catalog: dict, manifest: dict) -> dict:
    bp_by_name = {bp['name']: bp for bp in (crafting_catalog.get('blueprints') or []) if bp.get('name')}
    bp_dir = store.root / 'libs/foundry/records/crafting/blueprints'

    # Map native item paths for every crafting blueprint in Game2.dcb
    stats_by_bp = {}
    for p in sorted(bp_dir.rglob('*.json')):
        try:
            raw = store.read(p)['_RecordValue_']
        except (OSError, ValueError, KeyError, TypeError):
            continue
        creation = (raw.get('blueprint') or {}).get('processSpecificData') or {}
        if creation.get('_Type_') != 'CraftingProcess_Creation':
            continue
        ec = creation.get('entityClass')
        try:
            item = store.item(ec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        name = item.get('name') or ''
        bp_meta = bp_by_name.get(name)
        if not bp_meta:
            continue
        entity_path = _resolve_ref(store.root, ec)
        if not entity_path:
            continue
        btype = bp_meta.get('type') or ''
        if btype == 'FPS Weapon':
            entry = _extract_fps_weapon(store.root, entity_path)
            if entry:
                stats_by_bp[name] = entry
        else:
            entry = _extract_component(store, raw, entity_path, btype)
            if entry:
                stats_by_bp[name] = entry

    attachments = _extract_attachments(store)

    return dict(
        schema=1,
        build=manifest.get('Data', {}),
        armor_tiers=ARMOR_TIERS,
        attachments=attachments,
        blueprints=stats_by_bp,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True, help='Path to extracted records parent (contains records/ and localization/)')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, default=ROOT / 'data/crafting_catalog.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/crafting_stats.json')
    args = parser.parse_args()
    records = args.cache / 'records'
    ini = next((args.cache / 'localization').rglob('global.ini'))
    store = GameRecords(records, ini)
    catalog = json.loads(args.catalog.read_text(encoding='utf-8'))
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    out = export(store, catalog, manifest)
    args.output.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f"Exported {len(out['blueprints'])} crafted item profiles and {len(out['attachments'])} barrel attachments -> {args.output}")


if __name__ == '__main__':
    main()
