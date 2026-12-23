import unittest
from reputation_ranks import (
    load_scopes,
    standing_progression,
    detect_promotion,
    primary_record_for_faction,
)


class ReputationRanksTests(unittest.TestCase):
    def test_load_scopes_succeeds(self):
        scopes = load_scopes()
        self.assertIn('FactionReputation', scopes)
        self.assertIn('Hauling', scopes)
        self.assertIn('BountyHunter', scopes)
        self.assertGreaterEqual(len(scopes['FactionReputation']['standings']), 6)

    def test_standing_progression_faction_reputation(self):
        # Star Citizen 5.0: Applicant 0, Jr. 350, Contractor 750, Sr. 1650,
        # Veteran 4800, Head 10250, Elite 21150.
        prog = standing_progression('FactionReputation', 16543)
        self.assertIsNotNone(prog)
        self.assertEqual(prog['current_rank'], 'Head Contractor')
        self.assertEqual(prog['next_rank'], 'Elite Contractor')
        self.assertEqual(prog['points_needed'], 21150 - 16543)
        self.assertEqual(prog['is_max'], False)
        self.assertAlmostEqual(prog['progress_pct'], (16543 - 10250) / (21150 - 10250) * 100, places=1)

    def test_standing_progression_max_tier(self):
        prog = standing_progression('FactionReputation', 100000)
        self.assertIsNotNone(prog)
        self.assertEqual(prog['current_rank'], 'Elite Contractor')
        self.assertIsNone(prog['next_rank'])
        self.assertEqual(prog['points_needed'], 0)
        self.assertEqual(prog['progress_pct'], 100.0)
        self.assertTrue(prog['is_max'])

    def test_standing_progression_hauling_low(self):
        prog = standing_progression('Hauling', 100)
        self.assertIsNotNone(prog)
        self.assertEqual(prog['current_rank'], 'Trainee')
        self.assertEqual(prog['next_rank'], 'Rookie')
        self.assertEqual(prog['points_needed'], 100)
        self.assertEqual(prog['progress_pct'], 50.0)

    def test_detect_promotion_single_tier(self):
        promo = detect_promotion('FactionReputation', 10000, 11000)
        self.assertIsNotNone(promo)
        self.assertEqual(promo['rank'], 'Head Contractor')
        self.assertEqual(promo['threshold'], 10250)
        self.assertEqual(promo['previous_rank'], 'Veteran Contractor')

    def test_detect_promotion_exact_threshold(self):
        promo = detect_promotion('FactionReputation', 749, 750)
        self.assertIsNotNone(promo)
        self.assertEqual(promo['rank'], 'Contractor')
        self.assertEqual(promo['threshold'], 750)

    def test_detect_promotion_none_when_no_threshold_crossed(self):
        promo = detect_promotion('FactionReputation', 15200, 16000)
        self.assertIsNone(promo)

    def test_detect_promotion_none_when_decrease(self):
        promo = detect_promotion('FactionReputation', 15200, 14000)
        self.assertIsNone(promo)

    def test_primary_record_for_faction(self):
        recs = [
            {'entity': 'org1', 'scope': 'Affinity', 'score': 50},
            {'entity': 'org1', 'scope': 'FactionReputation', 'score': 1500},
            {'entity': 'org1', 'scope': 'NPC_Reliability', 'score': 10},
        ]
        chosen = primary_record_for_faction(recs)
        self.assertEqual(chosen['scope'], 'FactionReputation')

    def test_primary_record_prefers_hauling_over_internal(self):
        recs = [
            {'entity': 'org2', 'scope': 'Affinity', 'score': 50},
            {'entity': 'org2', 'scope': 'Hauling', 'score': 100},
        ]
        chosen = primary_record_for_faction(recs)
        self.assertEqual(chosen['scope'], 'Hauling')


if __name__ == '__main__':
    unittest.main()
