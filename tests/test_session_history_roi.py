import json
from pathlib import Path
import tempfile
import unittest

from session_overview import SessionOverview
from telemetry_core import IncrementalGameLog


class SessionHistoryRoiTests(unittest.TestCase):
    def test_self_attributed_actor_death_is_labeled_as_likely_regen(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'Game.log'
            log.write_text('<2026-11-27T18:00:00.000Z> Log started\n', encoding='utf-8')
            reader = IncrementalGameLog(log)
            reader.connected = True
            reader._parse_chunk(
                '<2026-11-27T18:00:01.000Z> User Login Success - Handle[TestPilot]\n'
                '<2026-11-27T18:00:02.000Z> <Actor Death> CActor::Kill: \'TestPilot\' [101] in zone \'Station_Hab\' killed by \'TestPilot\' [101]\n'
            )
            deaths = [event for event in reader.drain_events() if event.get('type') == 'player_death']
            self.assertEqual(len(deaths), 1)
            self.assertEqual(deaths[0]['death_kind'], 'self_inflicted')

    def test_multi_session_history_wallet_ships_and_deaths(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            log = d / 'Game.log'
            t1 = '2026-11-27T18:00:00.000Z'
            log.write_text(f'<{t1}> Log started\n', encoding='utf-8')
            ov = SessionOverview(d, log)
            reader = IncrementalGameLog(log)
            reader.connected = True
            reader._parse_chunk(
                f'<{t1}> User Login Success - Handle[TestPilot]\n'
                '<2026-11-27T18:10:00.000Z> <Actor Death> CActor::Kill: \'TestPilot\' [101] in zone \'DRAK_Corsair_999999\' killed by \'PirateNPC\' [0] using \'laser\'\n'
                '<2026-11-27T18:10:02.000Z> <[ActorState] Dead> Actor \'TestPilot\' [101] destroyed vehicle\n'
            )
            for ev in reader.drain_events():
                ov.consume(ev)
            s1_start = ov.data['current']['started_at']
            ov.wallet(dict(character_key='c1', read_at=s1_start + 30, balances=dict(AUEC=1_000_000)))
            ov.wallet(dict(character_key='c1', read_at=s1_start + 3630, balances=dict(AUEC=1_180_000)))
            ov.consume(dict(type='contract_completed', name='Bounty', at=s1_start + 120, id='m1', mission_id='m1'))

            flight_state = dict(
                sorties=[
                    dict(ship_name='Drake Corsair', boarded_at=s1_start + 60, ended_at=s1_start + 1860, helm_seconds=1500, kills=2),
                    dict(ship_name='Anvil F7C', boarded_at=s1_start + 2000, ended_at=s1_start + 2600, helm_seconds=500, kills=1),
                ],
                combat_events=[
                    # Duplicate near-timestamp KIA should dedupe with logged CActor::Kill
                    dict(id='kia1', at=s1_start + 603, kind='loss', pilot_kia=True, killer='PirateNPC', player_ship='Drake Corsair'),
                    # Distinct extra KIA later in session
                    dict(id='kia2', at=s1_start + 2500, kind='loss', pilot_kia=True, killer='Collision', player_ship='Anvil F7C'),
                ],
            )
            ov.save()

            # Rotate to second session cleanly
            t2 = '2026-11-28T01:00:00.000Z'
            log.write_text(f'<{t2}> Log started\n', encoding='utf-8')
            ov.rotate(True, now=s1_start + 7200)
            ov.save()

            v = ov.view(flight_state=flight_state, now=s1_start + 7500)
            self.assertEqual(len(v['sessions']), 2)
            cur, prev = v['sessions'][0], v['sessions'][1]
            self.assertTrue(cur['is_live'])
            self.assertFalse(prev['is_live'])
            self.assertEqual(prev['net_auec'], 180_000.0)
            self.assertGreater(prev['auec_per_hour'], 0)
            self.assertEqual(prev['contracts_completed'], 1)
            self.assertEqual([s['name'] for s in prev['ships_used']], ['Drake Corsair', 'Anvil F7C'])
            # Actor Death deduplicated against combat_event at +600..603 -> total 2 deaths
            self.assertEqual(prev['deaths_count'], 2)
            # Legacy previous key also retained
            self.assertEqual(v['previous']['id'], prev['id'])


if __name__ == '__main__':
    unittest.main()
