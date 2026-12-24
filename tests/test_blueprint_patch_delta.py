import json
import ast
from pathlib import Path
import re
import unittest

from blueprint_strings import item_key
from companion_toasts import NoticeGate


ROOT = Path(__file__).resolve().parents[1]


class BlueprintPatchDeltaTests(unittest.TestCase):
    def test_current_delta_is_only_new_obtainable_reward_blueprints(self):
        catalog = json.loads((ROOT/'blueprints_catalog.json').read_text(encoding='utf-8'))
        baseline = json.loads((ROOT/'data/blueprint_patch_baseline_4.10.3.json').read_text(encoding='utf-8'))
        generated = json.loads((ROOT/'data/blueprints_new_this_patch.json').read_text(encoding='utf-8'))
        self.assertEqual(generated['count'], len(generated['blueprints']))
        self.assertEqual(generated['count'], 298)
        old = {item_key(name) for name in baseline['names']}
        keys = [item_key(row['name']) for row in generated['blueprints']]
        self.assertEqual(len(keys), len(set(keys)))
        native = (ROOT/'native/synthscan/include/CraftingData.h').read_text(encoding='utf-8')
        body = native.split('inline const CraftBlueprint CRAFT_BLUEPRINTS[] = {', 1)[1].split('\n};', 1)[0]
        native_names = {item_key(ast.literal_eval(literal)) for literal in
                        re.findall(r'^\s*\{\s*("(?:\\.|[^"\\])*")\s*,\s*\d+,', body, re.M)}
        self.assertTrue(set(keys).issubset(native_names))
        self.assertIn('inline constexpr int PATCH_BLUEPRINT_COUNT = 298;', (ROOT/'native/synthscan/include/PatchBlueprints.h').read_text(encoding='utf-8'))
        for row in generated['blueprints']:
            self.assertIs(catalog[row['name']].get('isReward'), True)
            self.assertNotIn(item_key(row['name']), old)

    def test_missing_recipe_is_explicit(self):
        generated = json.loads((ROOT/'data/blueprints_new_this_patch.json').read_text(encoding='utf-8'))
        row = next(item for item in generated['blueprints'] if item['name'] == 'Cargo ShipMining Pod Golem BTGL')
        self.assertFalse(row['recipe_verified'])
        self.assertEqual(row['recipe_materials'], '')

    def test_rank_and_blueprint_alerts_are_one_shot_events(self):
        gate = NoticeGate(100)
        events = [dict(id='rank-a', kind='rank_up', category='career', at=101),
                  dict(id='bp-a', kind='blueprint_acquired', category='blueprint', at=101)]
        snapshot = dict(owner_pid=42, written_at=101, events=events)
        self.assertEqual(gate.consume(snapshot, 42, None, True, 102), events)
        self.assertEqual(gate.consume(snapshot, 42, None, True, 102), [])


if __name__ == '__main__':
    unittest.main()
