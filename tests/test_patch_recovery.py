import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from game_account import OwnAccount
from knick_knacks import KnickKnacksRunner, KnickKnacksService, cached_entitlements_for_owner, inventory_changes, inventory_snapshot, record_inventory


def item(crc, count, loc='A', name='Shield', quality=None):
    return dict(crc=crc, quantity=count, location_id=loc, location_name=loc,
                name=name, crafted_quality=quality)


def state(version, when, *items, owner='a' * 64):
    return dict(patch=version, updated_at=when, status='ok', items=items,
                queried_locations=['A', 'B'], inventory_owner=owner)


class RecoveryTests(unittest.TestCase):
    def test_cached_entitlements_are_never_reused_for_another_owner(self):
        previous = {'inventory_owner': 'owner-a', 'account_items': [{'name': 'Saved item'}],
                    'account_counts': {'items': 1}, 'ships': [{'name': 'Saved ship'}], 'ship_counts': {'ships': 1}}
        self.assertEqual(cached_entitlements_for_owner(previous, 'owner-a')[0], previous['account_items'])
        self.assertEqual(cached_entitlements_for_owner(previous, 'owner-b'), ([], {}, [], {}))
        self.assertEqual(cached_entitlements_for_owner({}, 'owner-a'), ([], {}, [], {}))

    def test_failed_entitlement_read_is_not_reported_as_empty_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = KnickKnacksService(tmp)
            account = SimpleNamespace(message=unittest.mock.Mock(side_effect=RuntimeError('denied')))
            self.assertEqual(service._query_entitlements(account), (None, None))

    def test_inventory_permission_error_identifies_denied_method(self):
        class Denied(Exception):
            def code(self):
                return SimpleNamespace(name='PERMISSION_DENIED')
        acct = SimpleNamespace(read=unittest.mock.Mock(side_effect=Denied('private details')))
        with self.assertRaisesRegex(PermissionError, 'denied GetInventoriesByHolder') as caught:
            KnickKnacksService._read_inventory(acct, 'GetInventoriesByHolder', object())
        self.assertNotIn('private details', str(caught.exception))

    def test_failed_sync_marks_legacy_snapshot_stale_without_losing_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = KnickKnacksRunner(tmp)
            old = dict(status='ok', updated_at=1, items=[item(1, 8)], ships=[], account_items=[])
            runner.service.state = old
            with patch.object(runner.service, 'refresh_sync', side_effect=RuntimeError('access denied')):
                runner._run_refresh('5.0')
            saved = runner.service.state
            self.assertEqual(saved['status'], 'stale')
            self.assertEqual(saved['sync_status'], 'error')
            self.assertEqual(saved['items'], old['items'])
            self.assertIn('unknown patch', saved['message'])

    def test_failed_first_sync_does_not_claim_a_saved_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = KnickKnacksRunner(tmp)
            with patch.object(runner.service, 'refresh_sync', side_effect=PermissionError('denied')):
                runner._run_refresh('5.0')
            self.assertEqual(runner.service.state['status'], 'error')
            self.assertEqual(runner.service.state['items'], [])

    def test_inventory_read_preserves_unrelated_errors(self):
        error = ValueError('invalid response')
        acct = SimpleNamespace(read=unittest.mock.Mock(side_effect=error))
        with self.assertRaises(ValueError) as caught:
            KnickKnacksService._read_inventory(acct, 'EntityQuery', object())
        self.assertIs(caught.exception, error)

    def test_global_counts_and_review(self):
        old = inventory_snapshot(state('4', 1, item(1, 2), item(1, 1, 'B'), item(2, 4),
                                       item(3, 1), item(4, 1, quality=700)))
        new = inventory_snapshot(state('5', 2, item(1, 3, 'B'), item(2, 2),
                                       item(4, 1, quality=650), item(5, 1, name='Unknown Item (5)')))
        flags = [r['flags'] for r in inventory_changes(old, new, ['A', 'B'])['rows']]
        self.assertEqual(flags, [['Location'], ['Missing'], ['Missing'], ['Quality'], ['Check item', 'Added']])
        partial = inventory_snapshot(state('5', 3, item(1, 1)))
        report = inventory_changes(old, partial, ['A'])
        self.assertEqual(report['unchecked'], ['B'])
        self.assertTrue(all('Unverified' in row['flags'] for row in report['rows']))

    def test_failed_retry_legacy_migration_and_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = state('', 1, item(1, 8), owner='')
            old.update(sync_status='error', syncing=True)
            first = state('5', 2, item(1, 6))
            record_inventory(root, old, first)
            self.assertTrue(first['recovery']['legacy'])
            for bad in [state('5', 3), dict(first, sync_status='error'), dict(first, total_quantity=7)]:
                with self.assertRaises(ValueError):
                    record_inventory(root, first, bad)
            later = state('5', 4, item(1, 7))
            record_inventory(root, first, later)
            self.assertEqual(later['recovery']['rows'][0]['before'], 8)
            self.assertEqual(later['first_recovery']['rows'][0]['after'], 6)
            partial = state('5', 5, item(1, 1, 'B'))
            partial['queried_locations'] = ['B']
            record_inventory(root, later, partial)
            self.assertEqual(partial['recovery']['unchecked'], ['A'])
            next_patch = state('5.1', 5, item(1, 6))
            record_inventory(root, later, next_patch)
            self.assertEqual(next_patch['recovery']['rows'][0]['before'], 7)
            self.assertEqual(len(list(root.rglob('*-first.json'))), 2)
            other = state('5.1', 6, item(1, 1), owner='b' * 64)
            record_inventory(root, next_patch, other)
            self.assertNotIn('recovery', other)

    def test_holder_is_own_character_only(self):
        acct = object.__new__(OwnAccount)
        acct.subject, acct.metadata = 'test:42', ()
        req = SimpleNamespace(body=SimpleNamespace(holder=99))
        with patch('account_permission.require_account_access'), self.assertRaises(ValueError):
            acct.read('entitygraph', 'EntityGraphService', 'GetInventoriesByHolder', req)

