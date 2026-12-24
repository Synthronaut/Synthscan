"""Patch healing and guard tests using disposable game folders, never an installed game."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import synthstrings_guard as guard
import synthstrings_healer as healer
import game_text_lifecycle as lifecycle
from game_text_lifecycle import Manager, INI, CFG, save, load


BASE = ('\ufeff' + ''.join(f'key_{i}=CIG text {i} ~mission(Value)\\nNext\n' for i in range(1001))).encode('utf-8')
PACK = BASE + b'synthscan_game_texts=Written by SynthScan\n'


class PatchFixture:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.game = self.root / 'LIVE'
        (self.game / 'Bin64').mkdir(parents=True)
        (self.game / 'Bin64/StarCitizen.exe').write_bytes(b'not executable')
        self.manifest = self.game / 'build_manifest.id'
        self.manifest.write_text(json.dumps({'Data': {'BuildId': 'build-a', 'Version': '4.test'}}))
        self.archive = self.game / 'Data.p4k'
        self.archive.write_bytes(b'fake archive-a')
        self.now = time.time()
        os.utime(self.archive, (self.now - 500, self.now - 500))
        self.profile = self.root / 'profile'
        self.manager = Manager(self.game, self.profile)
        self.ini = self.game / INI

    def install(self, raw=PACK):
        self.manager.write(INI, raw, source=guard.snapshot(self.game))

    def patch_game(self):
        self.manifest.write_text(json.dumps({'Data': {'BuildId': 'build-b', 'Version': '4.test.1'}}))

    def fake_heal(self, game, profile, source, cancel=None):
        report = dict(keys=1001, title_marked=12, mining_labels_applied=8, diff=dict(added_count=2, changed_keys=1))
        out = PACK if source.get('build') == 'build-a' else PACK.replace(b'CIG text 0 ', b'CIG text 0 patched ')
        return BASE, out, report

    def apply(self, heal_fn=None, pids=()):
        with patch('synthstrings_guard.current_pids', return_value=list(pids)), \
             patch('synthstrings_healer.heal_channel', side_effect=heal_fn or self.fake_heal):
            return lifecycle.apply_native(self.game, '-', self.profile)


class PatchGuardTests(PatchFixture, unittest.TestCase):

    def test_fingerprint_detects_manifest_only_patch_with_identical_archive_size_and_time(self):
        first = guard.snapshot(self.game)
        self.patch_game()
        self.assertNotEqual(first['fingerprint'], guard.snapshot(self.game)['fingerprint'])

    def test_fingerprint_isolated_between_same_named_channels(self):
        other = self.root / 'other/LIVE'
        other.mkdir(parents=True)
        (other / 'build_manifest.id').write_bytes(self.manifest.read_bytes())
        (other / 'Data.p4k').write_bytes(self.archive.read_bytes())
        self.assertNotEqual(guard.snapshot(self.game)['fingerprint'], guard.snapshot(other)['fingerprint'])

    def test_patch_keeps_existing_pack_until_settled_then_triggers_rebuild(self):
        self.install()
        self.patch_game()
        self.assertIsNone(guard.inspect_channel(self.game, self.profile, self.now, []))
        self.assertTrue(self.ini.exists())
        self.assertTrue(self.manager.read()['enabled'])
        self.assertEqual(guard.view(self.profile)['state'], 'updating')
        self.assertIsNotNone(guard.inspect_channel(self.game, self.profile, self.now + 121, []))

    def test_unmarked_or_older_pack_auto_heals_instead_of_looping(self):
        self.ini.parent.mkdir(parents=True)
        self.ini.write_bytes(BASE)
        source = guard.inspect_channel(self.game, self.profile, self.now, [], settled=True)
        self.assertIsNotNone(source)
        result = self.apply()
        self.assertTrue(result['written'])
        self.assertEqual(guard.view(self.profile)['state'], 'adapted')
        self.assertTrue(list(self.manager.folder.glob('*-original.bin')) or list(self.manager.folder.glob('*pre-heal-backup.bin')))

    def test_disabled_preference_prevents_rebuild(self):
        self.install()
        self.manager.set_enabled(False)
        self.patch_game()
        self.assertIsNone(guard.inspect_channel(self.game, self.profile, self.now, [], settled=True))
        self.assertEqual(guard.view(self.profile)['state'], 'disabled')

    def test_incomplete_manifest_enters_updating_without_deleting_file(self):
        self.install()
        self.manifest.write_text('{')
        guard.inspect_channel(self.game, self.profile, self.now, [12])
        self.assertTrue(self.ini.exists())
        self.assertEqual(guard.view(self.profile, [12])['state'], 'updating')

    def test_build_change_blocks_stale_annotation_writer(self):
        self.install()
        self.patch_game()
        with self.assertRaisesRegex(ValueError, 'build changed'):
            self.manager.write(INI, PACK)

    def test_successful_adaptation_records_restart_only_for_affected_game_process(self):
        self.install()
        self.patch_game()
        result = self.apply(pids=[21])
        self.assertTrue(result['written'])
        self.assertTrue(self.ini.exists())
        self.assertEqual(guard.view(self.profile, [21])['state'], 'adapted')
        with patch('app_lifecycle.process_start_times', return_value={21: time.time() - 10, 22: time.time() - 10}):
            self.assertTrue(guard.view(self.profile, [21])['restart_required'])
            self.assertFalse(guard.view(self.profile, [22])['restart_required'])
        self.assertFalse(guard.view(self.profile, [])['restart_required'])
        self.assertEqual(self.manager.read()['files'][INI]['source']['build'], 'build-b')

    def test_reused_game_pid_does_not_request_restart(self):
        self.install()
        self.patch_game()
        self.apply(pids=[21])
        with patch('app_lifecycle.process_start_times', return_value={21: time.time() + 10}):
            self.assertFalse(guard.view(self.profile, [21])['restart_required'])

    def test_success_before_game_start_does_not_request_restart(self):
        self.install()
        self.patch_game()
        self.apply()
        self.assertFalse(guard.view(self.profile, [24])['restart_required'])

    def test_failed_heal_preserves_existing_file_and_records_attention(self):
        self.install()
        self.patch_game()
        result = self.apply(lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('extractor failed')))
        self.assertTrue(result['error'])
        self.assertTrue(self.ini.exists())
        self.assertEqual(guard.view(self.profile)['state'], 'attention')

    def test_patch_during_heal_cannot_commit_output(self):
        self.install()
        def changing_heal(*args, **kwargs):
            self.patch_game()
            return self.fake_heal(*args, **kwargs)
        result = self.apply(changing_heal, [31])
        self.assertTrue(result['error'])
        self.assertEqual(guard.view(self.profile)['state'], 'attention')

    def test_channels_skips_deleted_and_missing_game_directories(self):
        dead = self.root / 'MISSING_GAME'
        dead.mkdir()
        (dead / 'Bin64').mkdir()
        (dead / 'Bin64/StarCitizen.exe').write_bytes(b'x')
        (dead / 'build_manifest.id').write_text('{}')
        (dead / 'Data.p4k').write_bytes(b'x')
        Manager(dead, self.profile).write(INI, PACK)
        for p in sorted(dead.rglob('*'), reverse=True):
            if p.is_file(): p.unlink()
            else: p.rmdir()
        dead.rmdir()
        self.install()
        found = guard.channels(self.profile)
        self.assertEqual(found, [self.game])

    def test_guard_service_heals_even_when_launcher_is_closed_and_deduplicates(self):
        with patch('app_lifecycle.SingleInstance') as singleton, \
             patch('synthstrings_guard.check_once') as check, \
             patch('synthstrings_guard.current_pids', return_value=[]):
            singleton.return_value.acquired = True
            service = guard.GuardService(self.profile)
            try:
                for f in list(service.futures.values()):
                    f.result(timeout=2)
                service.tick()
                for f in list(service.futures.values()):
                    f.result(timeout=2)
                service.tick()
                first_calls = check.call_count
                self.assertGreaterEqual(first_calls, 1)
                guard.request_check(self.profile, 'launcher_open', 'session-a')
                service.tick()
                for f in list(service.futures.values()):
                    f.result(timeout=2)
                service.tick()
                self.assertEqual(check.call_count, first_calls + 1)
            finally:
                service.close()
            again = guard.GuardService(self.profile)
            try:
                guard.request_check(self.profile, 'launcher_open', 'session-a')
                again.tick()
                for f in list(again.futures.values()):
                    f.result(timeout=2)
                again.tick()
                self.assertEqual(check.call_count, first_calls + 1)
            finally:
                again.close()

    def test_automatic_requests_wait_for_game_exit_but_manual_request_is_allowed(self):
        with patch('app_lifecycle.SingleInstance') as singleton, \
             patch('synthstrings_guard.check_once') as check, \
             patch('synthstrings_guard.current_pids', return_value=[50]) as pids:
            singleton.return_value.acquired = True
            service = guard.GuardService(self.profile)
            try:
                guard.request_check(self.profile, 'launcher_open', 'session-game')
                service.tick()
                check.assert_not_called()
                guard.request_check(self.profile, 'manual')
                service.tick()
                for future in list(service.futures.values()):
                    future.result(timeout=2)
                service.tick()
                self.assertEqual(check.call_count, 1)
                pids.return_value = []
                service.tick()
                for future in list(service.futures.values()):
                    future.result(timeout=2)
                service.tick()
                self.assertGreaterEqual(check.call_count, 2)
            finally:
                service.close()

    def test_refresh_synthstrings_enables_and_rebuilds(self):
        from strings_settings import refresh_synthstrings
        self.ini.parent.mkdir(parents=True)
        self.ini.write_bytes(BASE)
        self.manager.set_enabled(False)
        with patch('synthstrings_guard.current_pids', return_value=[]), \
             patch('synthstrings_healer.heal_channel', side_effect=self.fake_heal):
            res = refresh_synthstrings(self.game, self.profile)
        self.assertTrue(res['written'])
        self.assertTrue(lifecycle.enabled(self.game, self.profile))


class HealerAndValidationTests(unittest.TestCase):
    def test_healer_applies_mining_labels_and_prevents_title_bloat(self):
        base = (
            '\ufeff'
            + ''.join(f'key_{i}=CIG text {i}\n' for i in range(1000))
            + 'hud_mining_rock_name_1=Shale Deposit\n'
            + 'hud_scanning_cat_harvestables=Harvestable\n'
        ).encode('utf-8')
        custom = {'highpoint_title': 'Mission Title\\n\\n<EM4>Potential Blueprints</EM4>\\n- Bad'}
        rendered, report = healer.render_healed_global_ini(
            base, owned_names=set(), records_dir=None, custom_overrides=custom, previous_base_bytes=base
        )
        text = rendered.decode('utf-8-sig')
        self.assertIn('hud_mining_rock_name_1=SHAL', text)
        self.assertIn('hud_scanning_cat_harvestables=Harv', text)
        self.assertIn('synthscan_game_texts=', text)
        self.assertNotIn('Potential Blueprints', text)
        self.assertEqual(guard.validate_render(base, rendered)['keys'], 1002)
        self.assertGreaterEqual(report['mining_labels_applied'], 2)

    def test_bad_candidates_are_rejected(self):
        bad = [
            PACK.replace(b'key_9=', b'key_gone='),
            PACK + b'key_9=duplicate\n',
            PACK + b'key_9,P=duplicate alias\n',
            PACK[:100],
            PACK.replace(b'CIG text 1', b'\xff', 1),
            PACK + b'bad=\0\n',
            BASE,
            PACK.replace(b'key_9=CIG text 9 ~mission(Value)\\nNext', b'mission_title_001=Title\\n\\n<EM4>Potential Blueprints</EM4>'),
        ]
        for candidate in bad:
            with self.subTest(candidate=candidate[:50]), self.assertRaises(ValueError):
                guard.validate_render(BASE, candidate)


class PatchPresentationTests(PatchFixture, unittest.TestCase):
    def manifest_data(self, **extra):
        data = dict(BuildId='build-a', Branch='sc-alpha-4.10.2', Version='4.10.197.2878', RequestedP4ChangeNum='12913470')
        data.update(extra)
        self.manifest.write_text(json.dumps(dict(Data=data)))

    def ready(self):
        self.manifest_data()
        self.install()
        guard.inspect_channel(self.game, self.profile, self.now, [])
        return guard.view(self.profile)

    def test_public_patch_comes_from_branch_instead_of_internal_version(self):
        result = self.ready()
        self.assertEqual(result['patch_label'], 'Star Citizen 4.10.2 · LIVE')
        self.assertEqual(result['status_kind'], 'ready')
        self.assertNotIn('4.10.197.2878', result['patch_label'])

    def test_new_manifest_shows_updating_before_next_guard_check(self):
        self.ready()
        self.manifest_data(Branch='sc-alpha-4.10.3')
        result = guard.view(self.profile)
        self.assertEqual(result['patch_label'], 'Star Citizen 4.10.3 · LIVE')
        self.assertEqual(result['status_kind'], 'updating')
        self.assertIn('Refresh SynthStrings', result['summary'])

    def test_ready_but_loaded_old_text_requires_restart_indicator(self):
        self.ready()
        value = load(self.manager.folder / 'guard_status.json')
        value['affected_game_pids'] = [7]
        save(self.manager.folder / 'guard_status.json', value)
        with patch('app_lifecycle.process_start_times', return_value={7: time.time() - 10}):
            result = guard.view(self.profile, [7])
            self.assertEqual(result['status_label'], 'Text updated during this session')
            self.assertEqual(result['status_kind'], 'attention')


if __name__ == '__main__':
    unittest.main()
