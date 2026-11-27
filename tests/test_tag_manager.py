from concurrent.futures import Future
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from companion_features import CompanionService
from player_services import PLAYER_PREFIX


class ImmediatePool:
    def __init__(self):
        self.calls = []

    def submit(self, fn, *args, **kwargs):
        self.calls.append((fn, args, kwargs))
        f = Future()
        return f

    def shutdown(self, wait=False, cancel_futures=True):
        return None


CONTEXT = dict(session_token='join-1', full_shard_id='shard-1', joined_at=100)


class TagManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.pool = ImmediatePool()
        self.service = CompanionService(self.temp.name, 42, social=Mock(), pool=self.pool)

    def tearDown(self):
        self.service.close()
        self.temp.cleanup()

    def _cmd(self, now=1001, **fields):
        payload = dict(owner_pid=42, at=now, confirmed=True)
        payload.update(fields)
        self.service.command(payload, now)

    def _state(self, now=1001):
        self.service.publish(now)
        return json.loads((Path(self.temp.name) / 'companion_state.json').read_text(encoding='utf-8'))

    def test_offline_save_manual_tag_without_session_persists(self):
        self.assertFalse(self.service.session)
        self._cmd(
            1001,
            id='offline-save',
            action='save_manual_tag',
            handle='OfflinePirate',
            tag_label='Aggressive, Avoid',
            alert=True,
        )
        state = self._state(1002)
        tags = state['tags']
        self.assertIn('handle:offlinepirate', tags)
        entry = tags['handle:offlinepirate']
        self.assertEqual(entry['handle'], 'OfflinePirate')
        self.assertEqual(entry['label'], 'Aggressive, Avoid')
        self.assertEqual(entry['labels'], ['Aggressive', 'Avoid'])
        self.assertTrue(entry['alert'])
        self.assertTrue(entry['pending_match'])

        # Restart service offline and confirm tag record persisted cleanly
        self.service.close()
        self.service = CompanionService(self.temp.name, 42, social=Mock(), pool=self.pool)
        restarted = self._state(1003)
        self.assertIn('handle:offlinepirate', restarted['tags'])
        self.assertEqual(restarted['tags']['handle:offlinepirate']['labels'], ['Aggressive', 'Avoid'])

    def test_handle_auto_associates_on_shard_join_and_fires_alert(self):
        # 1. Pre-tag player offline before game launches
        self._cmd(
            1000,
            id='pre-tag',
            action='save_manual_tag',
            handle='ShardJoiner',
            tag_label='Enemy Org, Avoid',
            alert=True,
        )

        # 2. First shard baseline stays quiet
        f1 = Future()
        f1.set_result(dict(rows=[dict(id=PLAYER_PREFIX + '101', handle='AlreadyHere')], observed_at=1005))
        self.service.jobs['roster'] = (f1, CONTEXT)
        self.service.tick(CONTEXT, False, 1005)
        self.assertEqual(self._state(1006)['notifications'], [])

        # 3. Pre-tagged handle joins the shard
        joiner = dict(id=PLAYER_PREFIX + '202', handle='ShardJoiner', org='VAND')
        f2 = Future()
        f2.set_result(
            dict(
                rows=[dict(id=PLAYER_PREFIX + '101', handle='AlreadyHere'), joiner],
                observed_at=1010,
            )
        )
        self.service.jobs['roster'] = (f2, CONTEXT)
        self.service.tick(CONTEXT, False, 1010)

        state = self._state(1011)
        tags = state['tags']
        real_id = PLAYER_PREFIX + '202'
        self.assertNotIn('handle:shardjoiner', tags)
        self.assertIn(real_id, tags)
        self.assertFalse(tags[real_id]['pending_match'])
        self.assertEqual(tags[real_id]['labels'], ['Enemy Org', 'Avoid'])
        self.assertTrue(tags[real_id]['alert'])

        # Decorated player on shard should carry the promoted tags & alert
        shard_player = next(p for p in state['rows'] if p['id'] == real_id)
        self.assertEqual(shard_player['manual_tag'], 'Enemy Org, Avoid')
        self.assertIn('Enemy Org, Avoid', shard_player['tag'])
        self.assertTrue(shard_player['alert'])

        # Join alert notification should have fired upon arrival
        self.assertTrue(
            any(
                'ShardJoiner' in (n.get('title', '') + ' ' + n.get('detail', ''))
                for n in state['notifications']
            )
        )

    def test_remove_single_tag_toggle_alert_and_full_remove(self):
        self._cmd(
            1000,
            id='add-multi',
            action='save_manual_tag',
            handle='TestPilot',
            tag_label='Org, Aggressive, Trader',
            alert=False,
        )
        # Toggle alert on
        self._cmd(
            1001,
            id='alert-on',
            action='toggle_tag_alert',
            player_id='handle:testpilot',
            handle='TestPilot',
            alert=True,
        )
        # Remove single tag
        self._cmd(
            1002,
            id='rm-one',
            action='remove_manual_tag',
            player_id='handle:testpilot',
            handle='TestPilot',
            tag_label='Aggressive',
        )
        entry = self._state(1003)['tags']['handle:testpilot']
        self.assertEqual(entry['labels'], ['Org', 'Trader'])
        self.assertTrue(entry['alert'])

        # Remove whole record
        self._cmd(
            1004,
            id='rm-all',
            action='remove_manual_tag',
            player_id='handle:testpilot',
            handle='TestPilot',
        )
        self.assertNotIn('handle:testpilot', self._state(1005)['tags'])

    def test_bulk_tag_manage_rename_delete_label_alerts_and_clear(self):
        self._cmd(
            1000,
            id='p1',
            action='save_manual_tag',
            handle='PilotOne',
            tag_label='Raider, Avoid',
            alert=False,
        )
        self._cmd(
            1001,
            id='p2',
            action='save_manual_tag',
            handle='PilotTwo',
            tag_label='Raider, Friendly',
            alert=False,
        )

        # Rename Raider -> Pirate globally
        self._cmd(
            1002,
            id='rename',
            action='bulk_tag_manage',
            operation='rename_tag',
            tag_label='Raider',
            new_label='Pirate',
        )
        tags = self._state(1003)['tags']
        self.assertEqual(tags['handle:pilotone']['labels'], ['Pirate', 'Avoid'])
        self.assertEqual(tags['handle:pilottwo']['labels'], ['Pirate', 'Friendly'])

        # Bulk alerts on
        self._cmd(
            1004,
            id='alerts-on',
            action='bulk_tag_manage',
            operation='alerts_on',
            player_ids=['handle:pilotone', 'handle:pilottwo'],
        )
        tags = self._state(1005)['tags']
        self.assertTrue(tags['handle:pilotone']['alert'])
        self.assertTrue(tags['handle:pilottwo']['alert'])

        # Global label delete
        self._cmd(
            1006,
            id='del-label',
            action='bulk_tag_manage',
            operation='delete_label',
            tag_label='Pirate',
        )
        tags = self._state(1007)['tags']
        self.assertEqual(tags['handle:pilotone']['labels'], ['Avoid'])
        self.assertEqual(tags['handle:pilottwo']['labels'], ['Friendly'])

        # Bulk clear for selected citizen
        self._cmd(
            1008,
            id='clear-one',
            action='bulk_tag_manage',
            operation='clear_tags',
            player_ids=['handle:pilotone'],
        )
        tags = self._state(1009)['tags']
        self.assertNotIn('handle:pilotone', tags)
        self.assertIn('handle:pilottwo', tags)

    def test_auto_combat_log_tick_does_not_crash_and_geid_org_remove_persists(self):
        from companion_features import CompanionRunner

        runner = CompanionRunner(self.temp.name, 42)
        try:
            # Must not crash with ImportError on resolve_log_path during tick
            runner.tick()
            geid_key = PLAYER_PREFIX + '204698932673'
            runner.service.store.data['tags'][geid_key] = {
                'handle': 'Kairos-san',
                'label': 'Org, Friendly',
                'labels': ['Org', 'Friendly'],
                'alert': False,
            }
            runner.service.store.data['org_handles']['kairos-san'] = {
                'handle': 'Kairos-san',
                'org': 'TEST',
                'tag': 'Org',
                'alert': False,
            }
            runner.service.store.save()
            runner.service.command(
                dict(
                    id='rm-org-single',
                    owner_pid=42,
                    at=1001,
                    action='remove_manual_tag',
                    player_id=geid_key,
                    handle='Kairos-san',
                    tag_label='Org',
                ),
                1001,
            )
            self.assertEqual(runner.service.store.data['tags'][geid_key]['labels'], ['Friendly'])
            self.assertNotIn('kairos-san', runner.service.store.data['org_handles'])
        finally:
            runner.close()


if __name__ == '__main__':
    unittest.main()
