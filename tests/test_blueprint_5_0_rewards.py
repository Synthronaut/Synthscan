import json
from pathlib import Path
import unittest

from blueprint_strings import item_key


class RewardCatalogueTests(unittest.TestCase):
    def test_reward_flags_and_unique_keys(self):
        catalog = json.loads((Path(__file__).resolve().parents[1] / 'blueprints_catalog.json').read_bytes())
        self.assertTrue(all(row.get('isReward') is True for row in catalog.values()))
        self.assertEqual(len({item_key(row['name']) for row in catalog.values()}), len(catalog))
        self.assertEqual(catalog['FarSight (8x Telescopic)']['cost'], {'Quartz':0.13, 'Hephaestanite':0.12})

    def test_rust_society_rewards_are_unique_and_have_sourced_recipes(self):
        root = Path(__file__).resolve().parents[1]
        catalog = json.loads((root / 'blueprints_catalog.json').read_text(encoding='utf-8'))
        names = [f'Venture {part} "Rust Society"' for part in ('Core', 'Arms', 'Legs', 'Helmet', 'Undersuit')]
        names.append('FSK-8 "Ghost" Combat Knife')
        all_keys = [item_key(row.get('name', key)) for key, row in catalog.items()]
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(all_keys.count(item_key(name)), 1)
                self.assertIs(catalog[name]['isReward'], True)
                self.assertTrue(catalog[name]['cost'])
                self.assertIn('Multi-Location Demolition Run', catalog[name]['missions'])

    def test_new_utility_rewards_do_not_invent_mixed_unit_costs(self):
        root = Path(__file__).resolve().parents[1]
        catalog = json.loads((root / 'blueprints_catalog.json').read_text(encoding='utf-8'))
        for name in ('ParaMed Refill', 'LifeGuard Refill'):
            self.assertIs(catalog[name]['isReward'], True)
            self.assertEqual(catalog[name]['cost'], {})
        for name in ('Waveshift', 'BoreMax', 'Okunis', 'Stalwart', 'Sabir', 'OptiMax'):
            self.assertIs(catalog[name]['isReward'], True)
            self.assertEqual(catalog[name]['cost']['Copper'], 0.1)


if __name__ == '__main__':
    unittest.main()
