import json
import unittest
from tools.populate_all_wikelo_items import ALL_WIKELO_ROWS, DATA_PATH


class WikeloFinderDataTests(unittest.TestCase):
    def test_snapshot_is_current_5_0_and_has_complete_reward_counts(self):
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(data["meta"]["current_patch"], "5.0.0")
        self.assertEqual(data["meta"]["source_build"], "13468618")
        self.assertEqual(len(data["ships"]), 47)
        self.assertEqual(len(data["items"]), 22)
        self.assertFalse(any("retired" in row.get("status", "") for row in data["items"]))

    def test_current_ship_rewards_and_turnins_are_searchable(self):
        names = " ".join(row["name"] + " " + row["search"] for row in ALL_WIKELO_ROWS)
        for needle in (
            "Drake Pitbull Wikelo Sneak Special",
            "Drake Ironclad Wikelo Work Special",
            "Drake Ironclad Assault Wikelo War Special",
            "MISC Starlite Wikelo Work Special",
            "Aegis Tiburon Wikelo War Special",
            "Metamaterial Test #173",
            "Berry Blend Smoothie",
            "Ermer Family Farms Fat Free Ice Cream",
            "24 SCU Quantainium",
        ):
            self.assertIn(needle.casefold(), names.casefold())

    def test_very_hungry_contract_is_present(self):
        ids = {str(row.get("id", "")) for row in ALL_WIKELO_ROWS}
        self.assertIn("wikelo-very-hungry", ids)


if __name__ == "__main__":
    unittest.main()
