"""Unit tests for patch version resolution, play gap welcome, spawn/safety decoding,
cached fleet preservation, refinery auto-clear, and reputation filtering.
"""
import json
from pathlib import Path
import tempfile
import unittest

import knick_knacks
import patch_version
import session_overview
import spawn_status
import synthstrings_guard


class _DummyCatalog:
    def resolve_inventory_location(self, inv_id: str) -> dict:
        lid = inv_id.rsplit(':', 1)[-1]
        known = {
            '848868938': ('Orbituary', 'Pyro'),
            '1547955914': ('Pyro Gateway', 'Pyro'),
            '3170699229': ('New Babbage', 'Stanton'),
        }
        name, sys_name = known.get(lid, (f'Location {lid}', ''))
        return {'location_id': lid, 'location_name': name, 'system': sys_name}


class HomeImprovementsTests(unittest.TestCase):
    def test_resolve_game_patch_prefers_launcher_version_for_change_num(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / 'LIVE'
            game.mkdir()
            (game / 'build_manifest.id').write_text(json.dumps({
                'Data': {
                    'Branch': 'sc-alpha-4.10.0',
                    'RequestedP4ChangeNum': '13220821',
                    'BuildId': '80cee23f-test',
                    'Version': '4.10.201.48085',
                }
            }), encoding='utf-8')
            launcher = root / 'rsilauncher_logs'
            launcher.mkdir()
            (launcher / 'log.log').write_text(
                '[Pipeline] Installing Star Citizen LIVE 4.10.2-live.12913470\n'
                '[PatcherPhase] Delta update completed (SC LIVE 4.10.3-live.13220821)\n',
                encoding='utf-8',
            )
            info = patch_version.resolve_game_patch(game, launcher_dir=launcher)
            self.assertEqual(info['patch'], '4.10.3')
            self.assertEqual(info['source'], 'launcher_log')

            # Fallback still works if no launcher log matches the change number
            pres = synthstrings_guard.patch_presentation({'game': str(game), 'channel': 'LIVE', 'state': 'external'})
            self.assertTrue(pres['patch'].startswith('4.10.'))

    def test_play_history_welcome_back_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / 'LIVE'
            (game / 'logbackups').mkdir(parents=True)
            (game / 'build_manifest.id').write_text(json.dumps({
                'Data': {
                    'Branch': 'sc-alpha-4.10.0',
                    'RequestedP4ChangeNum': '13220821',
                    'BuildId': '80cee23f-test',
                }
            }), encoding='utf-8')
            (game / 'logbackups' / 'Game Build(11592622) 10 May 26 (12 00 00).log').write_text('old\n', encoding='utf-8')
            launcher = root / 'rsilauncher_logs'
            launcher.mkdir()
            (launcher / 'log.log').write_text(
                'Star Citizen LIVE 4.7.1-live.11592622\n'
                'Star Citizen LIVE 4.10.3-live.13220821\n',
                encoding='utf-8',
            )
            data_dir = root / 'data'
            data_dir.mkdir()
            tracker = patch_version.PlayHistoryTracker(data_dir, game_dir=game, launcher_dir=launcher)
            now = 1795700000.0
            res = tracker.update(game_dir=game, session_started_at=now - 60, game_running=True, now=now)
            self.assertTrue(res['active'])
            self.assertIn('4.7.1', res['message'])
            self.assertIn('4.10.3', res['message'])

    def test_spawn_decoder_and_safe_zone_expectations(self):
        cat = _DummyCatalog()
        docs = {
            'player_home_location': {'body': {'player_home_location': {'home_location_id': 848868938}}},
            'player_spawn_location': {'body': {'player_spawn_location': {'spawn_location': {'location_id': 1547955914}}}},
        }
        info = spawn_status.parse_spawn_documents(cat, docs)
        self.assertEqual(info['home_location_name'], 'Orbituary')
        self.assertEqual(info['spawn_location_name'], 'Pyro Gateway')
        safe = spawn_status.evaluate_death_expectation(
            info,
            jurisdiction={'armistice': True, 'monitored': True, 'jurisdiction': 'UEE Jurisdiction', 'label': 'ARMISTICE · UEE'},
            location='Pyro Gateway',
            connected=True,
        )
        self.assertEqual(safe['zone_kind'], 'safe_armistice')
        self.assertIn('SAFE ZONE', safe['zone_badge'])

        ship_docs = {
            'player_home_location': {'body': {'player_home_location': {'home_location_id': 848868938}}},
            'player_spawn_location': {'body': {'player_spawn_location': {'spawn_in_ship': {'ship_id': '999', 'location_id': 3170699229, 'fallback_location': {'location_id': 848868938}}}}},
        }
        ship_info = spawn_status.parse_spawn_documents(cat, ship_docs)
        self.assertEqual(ship_info['spawn_kind'], 'ship')
        self.assertIn('Orbituary', ship_info['spawn_label'])

    def test_refinery_autoclear_and_reputation_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / 'Game.log'
            t0 = 1795000000.0
            log.write_text('<2026-11-27T07:00:00.000Z> [Notice] start\n', encoding='utf-8')
            ov = session_overview.SessionOverview(root, log)
            # Two older refinery orders from an earlier session
            ov.consume({'type': 'refinery_completed', 'station': 'Pyro Gateway', 'count': 1, 'at': t0 - 5000})
            ov.consume({'type': 'refinery_completed', 'station': 'Orbituary', 'count': 1, 'at': t0 - 4000})
            # Player spawns in PU at t0, and SC re-sends ONLY Orbituary (Pyro Gateway was collected!)
            ov.consume({'type': 'pu_spawned', 'at': t0})
            ov.consume({'type': 'refinery_completed', 'station': 'Orbituary', 'count': 1, 'at': t0 + 14.0})
            self.assertFalse(ov.reconcile_refinery(now=t0 + 30.0))
            self.assertTrue(ov.reconcile_refinery(now=t0 + 120.0))
            stations = [r['station'] for r in ov.view()['refinery']]
            self.assertEqual(stations, ['Orbituary'])

            # Also verify bracketed [CSessionManager::OnClientSpawned] emits multiple pu_spawned events
            from telemetry_core import IncrementalGameLog
            log.write_text(
                '<2026-11-27T21:30:00.000Z> [Notice] <Join PU> address[192.0.2.1] port[64000] shard[pub_use1b_100_020]\n'
                '<2026-11-27T21:30:31.486Z> [CSessionManager::OnClientSpawned] Spawned!\n'
                '<2026-11-27T21:31:52.225Z> [CSessionManager::OnClientSpawned] Spawned!\n'
                '<2026-11-27T21:31:55.228Z> [Notice] <SHUDEvent_OnNotification> Added notification "A Refinery Work Order has been Completed at Orbituary: " [2] to queue. New queue size: 3\n'
                '<2026-11-27T21:50:17.143Z> [CSessionManager::OnClientSpawned] Spawned!\n',
                encoding='utf-8',
            )
            reader = IncrementalGameLog(log)
            ov2 = session_overview.SessionOverview(root / 'sub', log)
            for ev in reader.drain_events():
                ov2.consume(ev)
            self.assertEqual([r['station'] for r in ov2.view()['refinery']], ['Orbituary'])
            later = ov2.data['pu_spawn_at'] + 120.0
            self.assertTrue(ov2.reconcile_refinery(now=later))
            self.assertEqual(ov2.view()['refinery'], [])

            # Reputation negative hide & single-entry mute
            snap0 = {
                'own_character_verified': True, 'complete': True, 'source': 'authenticated_reputation_service',
                'character_key': 'char1', 'read_at': ov.data['current']['started_at'] + 5,
                'records': [
                    {'entity': 'urn:cdf', 'scope': 'Emergency', 'score': 7560, 'standing_id': '1', 'standing': {'name': 'Junior'}},
                    {'entity': 'urn:covalex', 'scope': 'Hauling', 'score': 1000, 'standing_id': '1', 'standing': {'name': 'Rank1'}},
                ],
            }
            snap1 = {
                'own_character_verified': True, 'complete': True, 'source': 'authenticated_reputation_service',
                'character_key': 'char1', 'read_at': ov.data['current']['started_at'] + 35,
                'records': [
                    {'entity': 'urn:cdf', 'scope': 'Emergency', 'score': 7549, 'standing_id': '1', 'standing': {'name': 'Junior'}},
                    {'entity': 'urn:covalex', 'scope': 'Hauling', 'score': 1200, 'standing_id': '1', 'standing': {'name': 'Rank1'}},
                ],
            }
            ov.reputation(snap0)
            ov.reputation(snap1)
            self.assertEqual(len(ov.view()['current']['reputation']), 2)
            ov.toggle_hide_negative_rep()
            v_hidden = ov.view()
            self.assertEqual([r['delta'] for r in v_hidden['current']['reputation']], [200])
            self.assertEqual(v_hidden['current']['hidden_rep_count'], 1)
            ov.toggle_hide_negative_rep()
            ov.mute_rep_entry('urn:cdf|Emergency')
            self.assertEqual([r['delta'] for r in ov.view()['current']['reputation']], [200])

    def test_knick_knacks_preserves_cached_ships_on_offline_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_path = root / 'knick_knacks_state.json'
            state_path.write_text(json.dumps({
                'status': 'ok',
                'ships': [{'crc': 123, 'name': 'Gladius', 'owned': True, 'ownership': 'ingame_earned'}],
                'ship_counts': {'all': 1, 'ingame_earned': 1},
                'items': [],
            }), encoding='utf-8')
            runner = knick_knacks.KnickKnacksRunner(root, 999999)
            runner.service.refresh_sync = lambda: (_ for _ in ()).throw(ValueError('Sign-in credential expired'))
            runner._run_refresh()
            saved = json.loads(state_path.read_text(encoding='utf-8'))
            self.assertEqual(saved['status'], 'ok')
            self.assertEqual(saved['sync_status'], 'offline')
            self.assertEqual(len(saved['ships']), 1)


if __name__ == '__main__':
    unittest.main()
