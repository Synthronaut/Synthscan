import json
from pathlib import Path
import tempfile
import unittest

from craft_planner import analyze_crafting, solve_lowest_waste_blend, solve_slot_blend, write_availability


class CraftPlannerTests(unittest.TestCase):
    def test_lowest_waste_blend_hits_target_and_saves_high_q_ore(self):
        lots = [
            dict(quality=950, amount=100_000, station='Orbituary'),
            dict(quality=850, amount=100_000, station='Orbituary'),
            dict(quality=750, amount=100_000, station='Orbituary'),
        ]
        # Target Q850: prefers single qualifying lowest lot Q850, preserving Q950 completely
        res_single = solve_lowest_waste_blend(lots, needed=80_000, target_quality=850)
        self.assertTrue(res_single['satisfied'])
        self.assertEqual(res_single['quality'], 850)
        self.assertFalse(res_single['blended'])

        # If we have only Q950 and Q750 and target Q850: exact 50/50 split preserves 50k of Q950!
        lots2 = [
            dict(quality=950, amount=100_000, station='Orbituary'),
            dict(quality=750, amount=100_000, station='Orbituary'),
        ]
        res_split = solve_lowest_waste_blend(lots2, needed=100_000, target_quality=850)
        self.assertTrue(res_split['satisfied'])
        self.assertEqual(res_split['quality'], 850)
        used_950 = sum(c['amount'] for c in res_split['components'] if c['quality'] == 950)
        self.assertEqual(used_950, 50_000)

    def test_crafting_stats_catalog_has_fps_p6_superheavy_and_power_pips(self):
        stats_path = Path(__file__).resolve().parents[1] / 'data' / 'crafting_stats.json'
        self.assertTrue(stats_path.is_file())
        stats = json.loads(stats_path.read_text(encoding='utf-8'))
        bps = stats.get('blueprints') or {}
        self.assertIn('P6-LR Sniper Rifle', bps)
        self.assertEqual(bps['P6-LR Sniper Rifle']['alpha'], 100.0)
        self.assertIn('LumaCore', bps)
        self.assertEqual(bps['LumaCore']['base_pips'], 16)
        self.assertTrue(len(bps['LumaCore']['pip_slots']) >= 2)
        self.assertIn('BUL-H4 Helmet', bps)
        self.assertAlmostEqual(bps['BUL-H4 Helmet']['base_dr'], 0.875)
        self.assertTrue(len(stats.get('attachments') or []) >= 10)

    def test_material_blending_weighted_average_and_blended_flag(self):
        lots = [
            dict(quality=900, amount=50_000, station='Orbituary'),
            dict(quality=800, amount=50_000, station='Orbituary'),
        ]
        # Need 0.10 SCU = 100,000 uSCU: neither single lot suffices -> must blend to Q850!
        res = solve_slot_blend(lots, needed=100_000, min_quality=1)
        self.assertTrue(res['satisfied'])
        self.assertEqual(res['quality'], 850)
        self.assertTrue(res['blended'])
        self.assertTrue(res['must_blend'])

    def test_blending_respects_min_quality_shortfall(self):
        lots = [dict(quality=600, amount=100_000, station='Levski')]
        res = solve_slot_blend(lots, needed=60_000, min_quality=750)
        self.assertFalse(res['satisfied'])
        self.assertTrue(res.get('below_min_quality'))

    def test_analyze_crafting_single_station_blend_haul_and_pool_sharing(self):
        catalog = dict(blueprints=[
            dict(
                id='bp1', name='Blended Vest', known_from_start=False,
                slots=[dict(name='Carapace', material='Titanium', amount=0.06, unit='SCU', min_quality=1)],
            ),
            dict(
                id='bp2', name='Haul Gun', known_from_start=False,
                slots=[
                    dict(name='Barrel', material='Titanium', amount=0.04, unit='SCU', min_quality=1),
                    dict(name='Grip', material='Ouratite', amount=0.02, unit='SCU', min_quality=1),
                ],
            ),
            dict(
                id='bp3', name='Double Dip Rifle', known_from_start=True,
                slots=[
                    dict(name='Barrel', material='Titanium', amount=0.05, unit='SCU', min_quality=1),
                    dict(name='Stock', material='Titanium', amount=0.05, unit='SCU', min_quality=1),
                ],
            ),
        ])
        kk_state = dict(
            status='ok',
            updated_at=1000.0,
            items=[
                dict(
                    name='Titanium', location_name='Orbituary', system='Pyro', storage_kind='location',
                    quality_tiers=[
                        dict(quality=900, units=30, uscu=30_000, scu=0.03),
                        dict(quality=800, units=30, uscu=30_000, scu=0.03),
                    ],
                ),
                dict(
                    name='Ouratite', location_name='Levski', system='Pyro', storage_kind='location',
                    quality_tiers=[dict(quality=750, units=20, uscu=20_000, scu=0.02)],
                ),
            ],
        )
        out = analyze_crafting(catalog, kk_state, owned_names={'Blended Vest'})
        # Blended Vest: needs 0.06 SCU -> blends 0.03 Q900 + 0.03 Q800 -> Q850 at Orbituary!
        v = out['blueprints']['Blended Vest']
        self.assertEqual(v['status'], 'craft_now')
        self.assertTrue(v['blended'])
        self.assertTrue(v['owned'])
        self.assertEqual(v['quality'], 850)
        self.assertEqual(v['station'], 'Orbituary')
        # Haul Gun: needs Titanium @ Orbituary + Ouratite @ Levski
        h = out['blueprints']['Haul Gun']
        self.assertEqual(h['status'], 'haul_to_craft')
        self.assertEqual(h['stations_needed'], ['Levski', 'Orbituary'])
        # Double Dip Rifle: needs 0.05 + 0.05 = 0.10 SCU Titanium, user only has 0.06 -> NOT craftable!
        d = out['blueprints']['Double Dip Rifle']
        self.assertEqual(d['status'], 'partial')
        self.assertEqual(d['slots'][1]['shortfall'], 40_000)
        # Full material inventory lots exported sorted descending by quality
        t_lots = out['material_lots']['titanium']
        self.assertEqual([row['quality'] for row in t_lots], [900, 800])
        self.assertEqual(t_lots[0]['uscu'], 30_000)

    def test_write_availability_picks_up_blueprint_library_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            cat_path = d / 'cat.json'
            cat_path.write_text(json.dumps(dict(blueprints=[dict(
                id='bp1', name='Citadel Helmet', known_from_start=False,
                slots=[dict(name='Shell', material='Titanium', amount=0.01, unit='SCU', min_quality=1)],
            )])), encoding='utf-8')
            (d / 'knick_knacks_state.json').write_text(json.dumps(dict(
                status='ok',
                items=[dict(name='Titanium', location_name='Area18', storage_kind='location',
                            quality_tiers=[dict(quality=720, units=20, uscu=20_000, scu=0.02)])],
            )), encoding='utf-8')
            (d / 'blueprint_library_snapshot.json').write_text(json.dumps(dict(names=['Citadel Helmet'])), encoding='utf-8')
            res = write_availability(d, catalog_path=cat_path)
            self.assertEqual(res['summary']['owned_craft_now_count'], 1)
            self.assertTrue((d / 'crafting_availability.json').is_file())


if __name__ == '__main__':
    unittest.main()
