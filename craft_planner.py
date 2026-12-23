"""Crafting availability & Fabricator material-blending planner.

Connects synced station inventories (`knick_knacks_state.json`) to blueprints in
`data/crafting_catalog.json` (or custom fixture catalogs), calculating:
- What blueprints can be crafted right now at a single station
- Where Fabricator material quality blending (weighted average across lots)
  is required or raises achievable output quality
- What can be crafted by hauling materials between stations
- Exact shortfalls and recommendations for what to make vs wait on
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import time


CATALOG_PATH = Path(__file__).resolve().parent / 'data' / 'crafting_catalog.json'


def material_key(name: str) -> str:
    """Normalize a crafting material name across catalog and Knick-Knacks labels."""
    text = str(name or '').strip()
    text = re.sub(r'\s*\((?:Ore|Raw|Refined)\)\s*$', '', text, flags=re.I)
    text = re.sub(r'[^a-z0-9]+', '', text.casefold())
    return text


def format_amount(needed: int, unit_kind: str) -> str:
    """Format an integer slot requirement (`uSCU` or `units`) concisely."""
    if unit_kind == 'units':
        return f'{needed} u'
    scu = needed / 1_000_000.0
    if scu >= 1.0:
        return f'{scu:.2f} SCU'.rstrip('0').rstrip('.') + (' SCU' if '.' not in f'{scu:.2f}' else '')
    if scu >= 0.01:
        return f'{scu:.2f} SCU'
    return f'{scu:.3f} SCU'


def _fmt_scu_short(amount: int, unit_kind: str) -> str:
    if unit_kind == 'units':
        return f'{int(amount)}'
    scu = amount / 1_000_000.0
    if scu >= 0.1:
        return f'{scu:.2f}'.rstrip('0').rstrip('.')
    if scu >= 0.01:
        return f'{scu:.2f}'
    return f'{scu:.3f}'.rstrip('0').rstrip('.')


def solve_slot_blend(lots: list[dict], needed: int, min_quality: int = 1) -> dict:
    """Compute highest-quality Fabricator blend for `needed` amount from `lots`.

    Each lot in `lots` contains:
      - `quality` (int, 0..1000)
      - `amount` (int, uSCU when unit_kind=='SCU' else integer units)
      - `station` (str)
      - `system` (str, optional)
    """
    needed = max(0, int(needed))
    min_quality = max(1, int(min_quality or 1))
    valid_lots = [
        dict(lot)
        for lot in lots
        if int(lot.get('amount') or 0) > 0 and int(lot.get('quality') or 0) >= 1
    ]
    total_available = sum(int(l['amount']) for l in valid_lots)
    if needed <= 0:
        return dict(
            satisfied=True,
            needed=0,
            available=total_available,
            shortfall=0,
            quality=1000,
            blended=False,
            single_lot=True,
            components=[],
            stations=[],
            note='No material required',
        )

    # Sort descending by quality so greedy selection maximizes achievable blended quality.
    ordered = sorted(valid_lots, key=lambda l: (-int(l['quality']), -int(l['amount']), str(l.get('station', ''))))
    if total_available < needed:
        best_q = int(round(sum(int(l['amount']) * int(l['quality']) for l in ordered) / total_available)) if total_available else 0
        return dict(
            satisfied=False,
            needed=needed,
            available=total_available,
            shortfall=needed - total_available,
            quality=best_q,
            blended=len({int(l['quality']) for l in ordered}) > 1,
            single_lot=False,
            components=[],
            stations=sorted({str(l.get('station') or '') for l in ordered if l.get('station')}),
            note='',
        )

    # Check if any single quality lot covers `needed` without mixing.
    single_candidates = [l for l in ordered if int(l['amount']) >= needed and int(l['quality']) >= min_quality]
    taken = []
    remaining = needed
    for lot in ordered:
        avail = int(lot['amount'])
        use = min(avail, remaining)
        if use > 0:
            taken.append(dict(quality=int(lot['quality']), amount=use, station=str(lot.get('station') or ''), system=str(lot.get('system') or '')))
            remaining -= use
        if remaining <= 0:
            break

    weighted_sum = sum(part['quality'] * part['amount'] for part in taken)
    blended_q = int(round(weighted_sum / needed))

    if blended_q < min_quality:
        return dict(
            satisfied=False,
            needed=needed,
            available=total_available,
            shortfall=0,
            quality=blended_q,
            blended=len(taken) > 1,
            single_lot=False,
            below_min_quality=True,
            components=taken,
            stations=sorted({p['station'] for p in taken if p['station']}),
            note=f'Max blend Q{blended_q} < min Q{min_quality}',
        )

    # Check if multiple distinct quality lots or stations were used.
    distinct_qualities = len({p['quality'] for p in taken})
    distinct_stations = sorted({p['station'] for p in taken if p['station']})
    blended = len(taken) > 1 and distinct_qualities > 1
    single_lot = (len(taken) == 1) and bool(single_candidates)
    # Note: even when single lot exists (e.g., Q500), blending Q900+Q800 -> Q850 might yield higher Q;
    # flag `must_blend` when NO single lot >= min_quality covers `needed` on its own.
    must_blend = not bool(single_candidates)

    return dict(
        satisfied=True,
        needed=needed,
        available=total_available,
        shortfall=0,
        quality=blended_q,
        blended=blended,
        must_blend=must_blend,
        single_lot=single_lot,
        components=taken,
        stations=distinct_stations,
        note='',
    )


def solve_lowest_waste_blend(lots: list[dict], needed: int, target_quality: int, min_quality: int = 1) -> dict:
    """Compute a valid Fabricator blend that meets `target_quality` while saving high-quality ore.

    Prefers the lowest qualifying single lot (`quality >= target_quality`), or blends lowest
    usable lots with just enough high-quality ore so the weighted average reaches `target_quality`.
    """
    needed = max(0, int(needed))
    min_req = max(1, int(min_quality or 1), int(target_quality or 1))
    valid = [dict(l) for l in lots if int(l.get('amount') or 0) > 0 and int(l.get('quality') or 0) >= 1]
    if needed <= 0:
        return dict(satisfied=True, needed=0, quality=1000, blended=False, components=[], saved_high_q=0)

    asc = sorted(valid, key=lambda l: (int(l['quality']), int(l['amount'])))
    total_avail = sum(int(l['amount']) for l in asc)
    if total_avail < needed:
        return dict(satisfied=False, needed=needed, quality=0, blended=False, components=[], shortfall=needed - total_avail)

    # 1. Exact qualifying match == min_req avoids blending AND wastes zero quality
    for lot in asc:
        if int(lot['quality']) == min_req and int(lot['amount']) >= needed:
            q = int(lot['quality'])
            return dict(
                satisfied=True,
                needed=needed,
                quality=q,
                blended=False,
                components=[dict(quality=q, amount=needed, station=str(lot.get('station') or ''), system=str(lot.get('system') or ''))],
            )

    # 2. Construct exact minimal blend achieving `>= min_req` by taking lowest lots so long as
    # topping the remainder with highest lots still reaches `min_req * needed`.
    desc = list(reversed(asc))
    max_possible = 0
    rem_check = needed
    for l in desc:
        u = min(int(l['amount']), rem_check)
        max_possible += u * int(l['quality'])
        rem_check -= u
        if rem_check <= 0:
            break
    if max_possible < min_req * needed:
        return dict(satisfied=False, needed=needed, quality=int(round(max_possible / needed)), blended=True, components=[], shortfall=0, below_target=True)

    # Maintain mutable pool sorted ascending by quality
    pool = [dict(quality=int(l['quality']), avail=int(l['amount']), station=str(l.get('station') or ''), system=str(l.get('system') or '')) for l in asc]
    taken = []
    acc_q_sum = 0
    remaining = needed

    def _max_achievable_from_pool(need_count: int) -> int:
        s = 0
        r = need_count
        for p in reversed(pool):
            if p['avail'] <= 0:
                continue
            u = min(p['avail'], r)
            s += u * p['quality']
            r -= u
            if r <= 0:
                break
        return s if r == 0 else -1

    while remaining > 0:
        # Lowest active lot
        low_lot = next((p for p in pool if p['avail'] > 0), None)
        high_lot = next((p for p in reversed(pool) if p['avail'] > 0), None)
        if low_lot is None or high_lot is None:
            break
        if low_lot is high_lot:
            use = min(low_lot['avail'], remaining)
            low_lot['avail'] -= use
            remaining -= use
            acc_q_sum += use * low_lot['quality']
            taken.append(dict(quality=low_lot['quality'], amount=use, station=low_lot['station'], system=low_lot['system']))
            continue

        # Binary search how many units of `low_lot` we can take while keeping target achievable!
        hi = min(low_lot['avail'], remaining)
        lo = 0
        orig_low = low_lot['avail']
        while lo < hi:
            mid = (lo + hi + 1) // 2
            low_lot['avail'] = orig_low - mid
            rem_after = remaining - mid
            top_sum = _max_achievable_from_pool(rem_after)
            if top_sum >= 0 and (acc_q_sum + mid * low_lot['quality'] + top_sum) >= min_req * needed:
                lo = mid
            else:
                hi = mid - 1
        low_lot['avail'] = orig_low

        if lo > 0:
            low_lot['avail'] -= lo
            remaining -= lo
            acc_q_sum += lo * low_lot['quality']
            taken.append(dict(quality=low_lot['quality'], amount=lo, station=low_lot['station'], system=low_lot['system']))
        else:
            # Must consume high-quality ore until taking low becomes feasible (take minimal chunk of high)
            hi_h = min(high_lot['avail'], remaining)
            lo_h = 1
            orig_high = high_lot['avail']
            while lo_h < hi_h:
                mid = (lo_h + hi_h) // 2
                high_lot['avail'] = orig_high - mid
                rem_after = remaining - mid
                # Check if at least 1 unit of low_lot becomes feasible (or remaining==0)
                if rem_after == 0 or (acc_q_sum + mid * high_lot['quality'] + low_lot['quality'] + _max_achievable_from_pool(rem_after - 1)) >= min_req * needed:
                    hi_h = mid
                else:
                    lo_h = mid + 1
            high_lot['avail'] = orig_high
            use_h = max(1, lo_h)
            high_lot['avail'] -= use_h
            remaining -= use_h
            acc_q_sum += use_h * high_lot['quality']
            taken.append(dict(quality=high_lot['quality'], amount=use_h, station=high_lot['station'], system=high_lot['system']))

    blended_q = int(round(acc_q_sum / needed))
    return dict(
        satisfied=True,
        needed=needed,
        quality=blended_q,
        blended=len({c['quality'] for c in taken}) > 1,
        components=taken,
    )


def build_inventory_index(knick_knacks_state: dict) -> dict:
    """Index synced inventory items into per-station and global quality lots.

    Returns dict with:
      - `by_station`: {station_name: {mat_key: [lots...]}}
      - `global`: {mat_key: [lots...]}
      - `station_systems`: {station_name: system_name}
      - `synced`: bool
    """
    by_station: dict[str, dict[str, list[dict]]] = {}
    global_lots: dict[str, list[dict]] = {}
    station_systems: dict[str, str] = {}

    if not isinstance(knick_knacks_state, dict):
        return dict(by_station=by_station, global_lots=global_lots, station_systems=station_systems, synced=False)

    items = knick_knacks_state.get('items') or []
    # Cached rows are useful for review, but they cannot support a current
    # "can craft now" answer after an account read failed.
    synced = bool(
        knick_knacks_state.get('status') == 'ok'
        and knick_knacks_state.get('sync_status') not in ('error', 'offline')
        and not knick_knacks_state.get('stale')
    )
    if not synced:
        return dict(by_station=by_station, global_lots=global_lots, station_systems=station_systems, synced=False)

    for row in items:
        if not isinstance(row, dict):
            continue
        if row.get('storage_kind') == 'ship':
            # Ship cargo / lockers may not be connected directly to station fabricators;
            # keep station & local storage primary, though fallback station label exists.
            continue
        mat = material_key(row.get('name', ''))
        if not mat:
            continue
        station = str(row.get('location_name') or 'Unknown Storage').strip()
        system = str(row.get('system') or '').strip()
        if station and system:
            station_systems.setdefault(station, system)
        tiers = row.get('quality_tiers') or []
        if tiers:
            for tier in tiers:
                q = int(tier.get('quality') or 0)
                uscu = int(tier.get('uscu') or 0)
                units = int(tier.get('units') or 0)
                if q <= 0 or (uscu <= 0 and units <= 0):
                    continue
                lot = dict(quality=q, uscu=uscu, units=units, station=station, system=system)
                by_station.setdefault(station, {}).setdefault(mat, []).append(lot)
                global_lots.setdefault(mat, []).append(lot)
        else:
            qty = int(row.get('quantity') or 0)
            uscu = int(row.get('total_uscu') or (qty * 1000))
            if qty > 0 or uscu > 0:
                lot = dict(quality=500, uscu=uscu, units=qty, station=station, system=system)
                by_station.setdefault(station, {}).setdefault(mat, []).append(lot)
                global_lots.setdefault(mat, []).append(lot)

    return dict(by_station=by_station, global_lots=global_lots, station_systems=station_systems, synced=synced)


def _lots_for_slot(raw_lots: list[dict], unit_kind: str) -> list[dict]:
    field = 'units' if unit_kind == 'units' else 'uscu'
    return [dict(quality=l['quality'], amount=int(l.get(field) or 0), station=l['station'], system=l.get('system', '')) for l in raw_lots]


def _slot_mix_label(solve: dict, unit_kind: str) -> str:
    parts = []
    # Merge identical (quality, station) buckets for compact display
    merged: dict[tuple[int, str], int] = {}
    for c in solve.get('components') or []:
        key = (int(c['quality']), str(c.get('station') or ''))
        merged[key] = merged.get(key, 0) + int(c['amount'])
    for (q, st), amt in sorted(merged.items(), key=lambda item: (-item[0][0], -item[1]))[:3]:
        parts.append(f'{_fmt_scu_short(amt, unit_kind)} Q{q}')
    suffix = ' + ...' if len(merged) > 3 else ''
    unit_suffix = 'u' if unit_kind == 'units' else ' SCU'
    if solve.get('blended'):
        return f"Blend {' + '.join(parts)}{suffix} ({unit_suffix.strip()}) -> Q{solve['quality']}"
    if parts:
        return f"Stock {parts[0]}{unit_suffix}"
    return ''


def evaluate_blueprint(bp: dict, index: dict, owned: bool = False) -> dict | None:
    """Evaluate craftability, best station, blending details, and shortfalls for a blueprint."""
    slots = bp.get('slots') or []
    if not slots:
        return None

    # Gather aggregate requirement per (material_key, unit_kind) so multi-slot consumption of same ore is checked truthfully.
    slot_reqs = []
    grouped_need: dict[tuple[str, str], int] = {}
    grouped_minq: dict[tuple[str, str], int] = {}
    for slot in slots:
        mname = str(slot.get('material') or '')
        mk = material_key(mname)
        unit_kind = 'units' if str(slot.get('unit') or 'SCU').lower() == 'units' else 'SCU'
        needed = int(round(float(slot.get('amount') or 0))) if unit_kind == 'units' else int(round(float(slot.get('amount') or 0) * 1_000_000))
        min_q = max(1, int(slot.get('min_quality') or 1))
        slot_reqs.append(dict(slot_name=str(slot.get('name') or ''), material=mname, key=mk, unit_kind=unit_kind, needed=needed, min_quality=min_q))
        grouped_need[(mk, unit_kind)] = grouped_need.get((mk, unit_kind), 0) + needed
        grouped_minq[(mk, unit_kind)] = max(grouped_minq.get((mk, unit_kind), 1), min_q)

    global_lots = index['global_lots']
    by_station = index['by_station']

    # Quick check whether user owns any stock at all for any slot in this recipe.
    if not any(global_lots.get(req['key']) for req in slot_reqs):
        return None

    # 1. Check every candidate station that has ALL required materials in sufficient combined quantity & quality.
    best_station_plan = None
    for station, mat_map in by_station.items():
        if not all(sum(int(l['units' if uk == 'units' else 'uscu']) for l in mat_map.get(mk, [])) >= need for (mk, uk), need in grouped_need.items()):
            continue
        slot_results = []
        ok = True
        remaining_by_key: dict[tuple[str, str], list[dict]] = {}
        for req in slot_reqs:
            gk = (req['key'], req['unit_kind'])
            if gk not in remaining_by_key:
                remaining_by_key[gk] = _lots_for_slot(mat_map.get(req['key'], []), req['unit_kind'])
            res = solve_slot_blend(remaining_by_key[gk], req['needed'], req['min_quality'])
            if not res['satisfied']:
                ok = False
                break
            # Consume used amounts from pool so a second slot using the same ore doesn't double-count!
            used_map = {}
            for c in res['components']:
                used_map[(c['quality'], c['station'])] = used_map.get((c['quality'], c['station']), 0) + c['amount']
            updated_pool = []
            for lot in sorted(remaining_by_key[gk], key=lambda l: (-l['quality'], -l['amount'])):
                key_u = (lot['quality'], lot['station'])
                take = min(lot['amount'], used_map.get(key_u, 0))
                if take:
                    used_map[key_u] -= take
                left = lot['amount'] - take
                if left > 0:
                    updated_pool.append(dict(lot, amount=left))
            remaining_by_key[gk] = updated_pool
            slot_results.append(dict(req=req, res=res))
        if not ok:
            continue
        min_q_achieved = min(r['res']['quality'] for r in slot_results)
        avg_q_achieved = int(round(sum(r['res']['quality'] for r in slot_results) / len(slot_results)))
        any_blended = any(r['res']['blended'] for r in slot_results)
        any_must_blend = any(r['res']['must_blend'] for r in slot_results)
        score = (avg_q_achieved, min_q_achieved, not any_must_blend)
        if best_station_plan is None or score > best_station_plan['score']:
            best_station_plan = dict(
                station=station,
                system=index['station_systems'].get(station, ''),
                score=score,
                min_quality=min_q_achieved,
                avg_quality=avg_q_achieved,
                blended=any_blended,
                must_blend=any_must_blend,
                slots=slot_results,
            )

    if best_station_plan is not None:
        return dict(
            id=str(bp.get('id') or ''),
            name=str(bp.get('name') or ''),
            status='craft_now',
            owned=owned,
            station=best_station_plan['station'],
            system=best_station_plan['system'],
            quality=best_station_plan['avg_quality'],
            min_quality_achieved=best_station_plan['min_quality'],
            blended=best_station_plan['blended'],
            must_blend=best_station_plan['must_blend'],
            stations_needed=[best_station_plan['station']],
            recommendation='Ready to craft now' if not best_station_plan['must_blend'] else 'Ready now · blend lots in Fabricator',
            slots=[
                dict(
                    material=sr['req']['material'],
                    quality=sr['res']['quality'],
                    blended=sr['res']['blended'],
                    must_blend=sr['res']['must_blend'],
                    note=_slot_mix_label(sr['res'], sr['req']['unit_kind']),
                    have=sr['res']['available'],
                    need=sr['req']['needed'],
                    shortfall=0,
                    unit=sr['req']['unit_kind'],
                )
                for sr in best_station_plan['slots']
            ],
        )

    # 2. Check pooled across all stations (haul / combine across locations, or track partial progress).
    global_slots = []
    remaining_global: dict[tuple[str, str], list[dict]] = {}
    all_satisfied = True
    stations_used = set()
    missing_parts = []
    for req in slot_reqs:
        gk = (req['key'], req['unit_kind'])
        if gk not in remaining_global:
            remaining_global[gk] = _lots_for_slot(global_lots.get(req['key'], []), req['unit_kind'])
        res = solve_slot_blend(remaining_global[gk], req['needed'], req['min_quality'])
        if res['satisfied']:
            used_map = {}
            for c in res['components']:
                if c.get('station'):
                    stations_used.add(c['station'])
                used_map[(c['quality'], c['station'])] = used_map.get((c['quality'], c['station']), 0) + c['amount']
            updated_pool = []
            for lot in sorted(remaining_global[gk], key=lambda l: (-l['quality'], -l['amount'])):
                key_u = (lot['quality'], lot['station'])
                take = min(lot['amount'], used_map.get(key_u, 0))
                if take:
                    used_map[key_u] -= take
                left = lot['amount'] - take
                if left > 0:
                    updated_pool.append(dict(lot, amount=left))
            remaining_global[gk] = updated_pool
            note = _slot_mix_label(res, req['unit_kind'])
        else:
            all_satisfied = False
            short = res['shortfall']
            if res.get('below_min_quality'):
                note = res['note']
                missing_parts.append(f"{req['material']} ({note})")
            else:
                note = f"Need +{_fmt_scu_short(short, req['unit_kind'])} {'u' if req['unit_kind'] == 'units' else 'SCU'}"
                missing_parts.append(f"+{_fmt_scu_short(short, req['unit_kind'])} {'u' if req['unit_kind'] == 'units' else 'SCU'} {req['material']}")
        global_slots.append(dict(
            material=req['material'],
            quality=res['quality'],
            blended=res['blended'],
            must_blend=res.get('must_blend', False),
            note=note,
            have=res['available'],
            need=req['needed'],
            shortfall=res['shortfall'],
            unit=req['unit_kind'],
        ))

    if all_satisfied:
        avg_q = int(round(sum(s['quality'] for s in global_slots) / len(global_slots)))
        min_q = min(s['quality'] for s in global_slots)
        stations_sorted = sorted(stations_used)
        return dict(
            id=str(bp.get('id') or ''),
            name=str(bp.get('name') or ''),
            status='haul_to_craft',
            owned=owned,
            station=stations_sorted[0] if stations_sorted else '',
            system='',
            quality=avg_q,
            min_quality_achieved=min_q,
            blended=any(s['blended'] for s in global_slots) or len(stations_sorted) > 1,
            must_blend=any(s['must_blend'] for s in global_slots) or len(stations_sorted) > 1,
            stations_needed=stations_sorted,
            recommendation=f"Haul from {len(stations_sorted)} stations to craft",
            slots=global_slots,
        )

    # Partial progress: worth reporting when at least one slot is already met cleanly or high ratio met.
    met_slots = sum(1 for s in global_slots if s['shortfall'] == 0)
    if met_slots == 0 and not any(s['have'] > 0 for s in global_slots):
        return None
    return dict(
        id=str(bp.get('id') or ''),
        name=str(bp.get('name') or ''),
        status='partial',
        owned=owned,
        station='',
        system='',
        quality=0,
        min_quality_achieved=0,
        blended=False,
        must_blend=False,
        stations_needed=sorted(stations_used),
        recommendation='Wait / mine: ' + ', '.join(missing_parts[:2]),
        slots=global_slots,
    )


def analyze_crafting(catalog: dict, knick_knacks_state: dict, owned_names: set[str] | None = None) -> dict:
    """Evaluate all blueprints in `catalog` against synced `knick_knacks_state`."""
    index = build_inventory_index(knick_knacks_state)
    owned_folded = {re.sub(r'\W+', '', str(n)).casefold() for n in (owned_names or ()) if str(n).strip()}
    blueprints = catalog.get('blueprints') or []

    results_by_name = {}
    craft_now_count = 0
    blend_craft_count = 0
    haul_craft_count = 0
    owned_craft_now_count = 0
    partial_count = 0

    # Attach material-saver hints for blueprints with Power Pip steps or Damage breakpoints
    stats_path = CATALOG_PATH.parent / 'crafting_stats.json'
    stats_bps = {}
    if stats_path.is_file():
        try:
            stats_bps = (json.loads(stats_path.read_text(encoding='utf-8')).get('blueprints') or {})
        except (OSError, ValueError, TypeError):
            stats_bps = {}

    for bp in blueprints:
        name = str(bp.get('name') or '').strip()
        if not name:
            continue
        is_owned = bool(bp.get('known_from_start')) or (re.sub(r'\W+', '', name).casefold() in owned_folded)
        ev = evaluate_blueprint(bp, index, owned=is_owned)
        if ev is None:
            continue
        st_info = stats_bps.get(name) or {}
        if st_info.get('category') == 'power_plant' and st_info.get('pip_slots') and ev.get('station'):
            # Recommend the exact minimum step threshold for each Power Pip slot
            st_pool = index['by_station'].get(ev['station'], {})
            max_bonus = 0
            saver_targets = {}
            for ps in st_info['pip_slots']:
                si = int(ps.get('slot_index', -1))
                ranges = sorted(ps.get('ranges') or [], key=lambda r: int(r.get('delta', 0)))
                if not ranges or si < 0 or si >= len(bp.get('slots') or []):
                    continue
                best_delta = max(int(r['delta']) for r in ranges)
                max_bonus += best_delta
                # Find lowest q_min among positive/max ranges that station inventory can satisfy
                slot_def = bp['slots'][si]
                uk = 'units' if str(slot_def.get('unit') or 'SCU').lower() == 'units' else 'SCU'
                need_amt = int(round(float(slot_def.get('amount') or 0))) if uk == 'units' else int(round(float(slot_def.get('amount') or 0) * 1_000_000))
                lots = _lots_for_slot(st_pool.get(material_key(slot_def.get('material', '')), []), uk)
                chosen_step = ranges[0]
                for cand in sorted(ranges, key=lambda r: (-int(r['delta']), int(r['q_min']))):
                    if solve_lowest_waste_blend(lots, need_amt, int(cand['q_min']), int(slot_def.get('min_quality') or 1)).get('satisfied'):
                        chosen_step = cand
                        break
                saver_targets[si] = (int(chosen_step['q_min']), int(chosen_step['delta']))
                if si < len(ev['slots']):
                    ev['slots'][si]['saver_quality'] = int(chosen_step['q_min'])
                    ev['slots'][si]['saver_note'] = f"Min Q{chosen_step['q_min']} -> {chosen_step['delta']:+d} pip (saves higher ore)"
            if saver_targets:
                got_pips = int(st_info.get('base_pips') or 0) + sum(v[1] for v in saver_targets.values())
                ev['breakpoint_note'] = f"Best stock build: {got_pips} Pips ({sum(v[1] for v in saver_targets.values()):+d})"
        elif st_info.get('category') == 'fps_weapon' and float(st_info.get('alpha') or 0) > 0:
            # Check Heavy Helmet (40% DR, 1.5x head) 1-tap damage threshold
            base_head_heavy = float(st_info['alpha']) * 1.5 * 0.60
            if 0 < base_head_heavy < 100.0:
                req_mult = 100.0 / base_head_heavy
                dmg_slots = [s for s in (bp.get('slots') or []) if any(e.get('stat') == 'Impact Force' and float(e.get('at_max', 1)) > 1.0 for e in (s.get('effects') or []))]
                if dmg_slots:
                    # Max possible crafted damage multiplier
                    max_m = 1.0
                    for ds in dmg_slots:
                        eff = next(e for e in ds['effects'] if e.get('stat') == 'Impact Force')
                        max_m *= float(eff.get('at_max', 1.0))
                    if max_m >= req_mult:
                        per_slot_m = req_mult ** (1.0 / len(dmg_slots))
                        eff0 = next(e for e in dmg_slots[0]['effects'] if e.get('stat') == 'Impact Force')
                        at_min, at_max = float(eff0.get('at_min', 1.0)), float(eff0.get('at_max', 1.0))
                        frac = max(0.0, min(1.0, (per_slot_m - at_min) / max(1e-6, at_max - at_min)))
                        q_needed = int(round(frac * 1000.0))
                        ev['breakpoint_note'] = f"1-Tap Heavy Head: +{(req_mult - 1.0) * 100:.1f}% dmg (Q{q_needed} avg dmg slots)"
        st = ev['status']
        if st == 'craft_now':
            craft_now_count += 1
            if ev['blended']:
                blend_craft_count += 1
            if is_owned:
                owned_craft_now_count += 1
        elif st == 'haul_to_craft':
            haul_craft_count += 1
        else:
            partial_count += 1
        results_by_name[name] = ev

    material_lots = {}
    for mk, raw_lots in index['global_lots'].items():
        # Merge identical (station, quality) rows cleanly and sort descending by quality
        merged_lots: dict[tuple[str, int], dict] = {}
        for lot in raw_lots:
            st_name = str(lot.get('station') or '').strip()
            q = int(lot.get('quality') or 0)
            uscu = int(lot.get('uscu') or 0)
            units = int(lot.get('units') or 0)
            if q <= 0 or (uscu <= 0 and units <= 0):
                continue
            k_lot = (st_name, q)
            cur = merged_lots.get(k_lot)
            if cur is None:
                merged_lots[k_lot] = dict(
                    station=st_name,
                    system=str(lot.get('system') or ''),
                    quality=q,
                    uscu=uscu,
                    units=units,
                )
            else:
                cur['uscu'] += uscu
                cur['units'] += units
        if merged_lots:
            material_lots[mk] = sorted(
                merged_lots.values(),
                key=lambda row: (-row['quality'], -row['uscu'], -row['units'], row['station']),
            )

    return dict(
        schema=1,
        updated_at=time.time(),
        inventory_synced=index['synced'],
        inventory_updated_at=(knick_knacks_state or {}).get('updated_at'),
        summary=dict(
            total_blueprints=len(blueprints),
            craft_now_count=craft_now_count,
            blend_craft_count=blend_craft_count,
            haul_craft_count=haul_craft_count,
            owned_craft_now_count=owned_craft_now_count,
            partial_count=partial_count,
        ),
        material_lots=material_lots,
        blueprints=results_by_name,
    )


def _read_owned_names(directory: Path) -> set[str]:
    names = set()
    for fname in ('owned_blueprints.txt',):
        p = directory / fname
        if not p.exists():
            continue
        try:
            for line in p.read_text(encoding='utf-8', errors='replace').splitlines():
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                part = line.split('\t')[-1].strip()
                if part:
                    names.add(part)
        except OSError:
            pass
    # CIG authenticated blueprint snapshot synced by questing.py
    bp_snap = directory / 'blueprint_library_snapshot.json'
    if bp_snap.exists():
        try:
            snap = json.loads(bp_snap.read_text(encoding='utf-8'))
            for row in snap.get('names') or ():
                if str(row).strip():
                    names.add(str(row).strip())
        except (OSError, ValueError, TypeError):
            pass
    # Also include blueprints recorded in session_overview.json
    ov_path = directory / 'session_overview.json'
    if ov_path.exists():
        try:
            ov = json.loads(ov_path.read_text(encoding='utf-8'))
            for sess in [ov.get('current'), ov.get('previous'), *(ov.get('history') or ())]:
                if not isinstance(sess, dict):
                    continue
                for row in (sess.get('blueprints') or {}).values():
                    if isinstance(row, dict) and row.get('name'):
                        names.add(str(row['name']))
        except (OSError, ValueError, TypeError):
            pass
    return names


def write_availability(directory: Path, catalog_path: Path | None = None) -> dict | None:
    """Compute `crafting_availability.json` from profile's `knick_knacks_state.json`."""
    from telemetry_ipc import publish_json, read_shared_json
    directory = Path(directory)
    cat_path = catalog_path or CATALOG_PATH
    if not cat_path.is_file():
        return None
    kk_path = directory / 'knick_knacks_state.json'
    kk_state = read_shared_json(kk_path, limit=16 * 1024 * 1024) if kk_path.exists() else {}
    catalog = json.loads(cat_path.read_text(encoding='utf-8'))
    owned = _read_owned_names(directory)
    result = analyze_crafting(catalog, kk_state or {}, owned_names=owned)
    publish_json(directory / 'crafting_availability.json', result)
    return result
