import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from setup_status import reputation_view,error_message
from reputation_notice import NoticeGate

class GuidedSetupTests(unittest.TestCase):
    def test_permission_repair_refuses_linked_files_before_any_acl_change(self):
        from game_text_access import grant
        with tempfile.TemporaryDirectory() as d:
            game=Path(d)/'game';(game/'Bin64').mkdir(parents=True)
            for name in ['Data.p4k','build_manifest.id','Bin64/StarCitizen.exe']:(game/name).write_bytes(b'fixture')
            original=Path(d)/'unrelated.txt';original.write_text('unrelated private file')
            try:os.link(original,game/'user.cfg')
            except OSError as error:self.skipTest(f'Hard-link creation is unavailable in this Windows environment: {error}')
            with patch('game_text_access.subprocess.run') as command:
                with self.assertRaisesRegex(ValueError,'Linked'):grant(game,'S-1-5-21-123')
                command.assert_not_called()
            self.assertEqual(original.read_text(),'unrelated private file')

    def test_game_watcher_waits_for_first_run_instead_of_reopening_the_wizard(self):
        from native_control import setup_busy,RecoveryPolicy
        with patch('native_control.instance_running',return_value=True),patch('setup_status.ready',return_value=False):
            self.assertTrue(setup_busy())
            policy=RecoveryPolicy();self.assertFalse(policy.update({1},setup_busy(),False,now=100))
        with patch('native_control.instance_running',return_value=True),patch('setup_status.ready',return_value=True):
            self.assertFalse(setup_busy())

    def test_installer_startup_choice_migrates_legacy_shortcut_or_refreshes_trigger(self):
        from community_startup import ensure_watcher
        with patch('community_startup.owns_shortcut',return_value=True),patch('tools.setup_launch_trigger.install_trigger') as install:
            ensure_watcher();install.assert_called_once_with()
        with patch('community_startup.owns_shortcut',return_value=False),patch('tools.setup_launch_trigger.trigger_installed',return_value=True),patch('tools.setup_launch_trigger.trigger_needs_refresh',return_value=True),patch('tools.setup_launch_trigger.install_trigger') as install:
            ensure_watcher();install.assert_called_once_with()
        with patch('community_startup.owns_shortcut',return_value=False),patch('tools.setup_launch_trigger.trigger_installed',return_value=False),patch('tools.setup_launch_trigger.install_trigger') as install:
            ensure_watcher();install.assert_not_called()

    def test_uninstall_restores_journaled_changes_and_keeps_player_records(self):
        import community_uninstall as uninstall
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);profile=root/'profile';profile.mkdir()
            ini=root/'game/Data/Localization/english/global.ini';ini.parent.mkdir(parents=True)
            ini.write_text('Adagio=Adagio (249 / 800)\nMission=Keep my marks\n')
            from game_text_lifecycle import Manager,INI
            ini.write_text('Adagio=Adagio\nMission=Keep my marks\n')
            Manager(root/'game',profile).write(INI,b'Adagio=Adagio (249 / 800)\nMission=Keep my marks\n')
            (profile/'diary.json').write_text('personal record fixture')
            (profile/'reputation_localization_state.json').write_text(json.dumps(dict(entries={'adagio':dict(original='Adagio',written='Adagio (249 / 800)')})))
            with patch.object(uninstall,'PROFILE',profile),patch.object(uninstall,'send_signal'),patch('community_startup.owns_shortcut',return_value=False),patch('update_agent.stop_native'):
                uninstall.cleanup()
            self.assertEqual(ini.read_text(),'Adagio=Adagio\nMission=Keep my marks\n')
            self.assertEqual((profile/'diary.json').read_text(),'personal record fixture')

    def test_new_player_gets_login_guidance_without_a_profile(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(reputation_view(Path(d),100)['state'],'waiting')

    def test_hud_only_setup_does_not_advertise_reputation_restart(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'setup_result.json').write_text(json.dumps(dict(strings_enabled=False)))
            self.assertEqual(reputation_view(root,100)['state'],'disabled')

    def test_restart_prompt_follows_the_actual_game_process(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def session(pids):
                (root/'session_state.json').write_text(json.dumps(dict(game_pids=pids,written_at=100)))
            (root/'reputation_labels_status.json').write_text(json.dumps(dict(ok=True,verified=True,at=100,names=14,written_game_pids=[123],labels_written_at=95)))
            session([123]);self.assertEqual(reputation_view(root,101)['state'],'restart')
            session([124]);self.assertEqual(reputation_view(root,101)['state'],'ready')
            self.assertEqual(reputation_view(root,300)['state'],'waiting')

    def test_zero_unknown_balances_do_not_claim_success(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'session_state.json').write_text(json.dumps(dict(game_pids=[1],written_at=100)))
            (root/'reputation_labels_status.json').write_text(json.dumps(dict(ok=True,verified=True,at=100,names=0)))
            self.assertEqual(reputation_view(root,101)['state'],'unavailable')

    def test_stale_or_historic_labels_never_look_current(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            session=dict(game_pids=[1],written_at=221)
            (root/'reputation_labels_status.json').write_text(json.dumps(dict(ok=True,verified=True,at=100,names=14)))
            self.assertEqual(reputation_view(root,221,session)['state'],'unavailable')
            (root/'reputation_labels_status.json').write_text(json.dumps(dict(ok=True,verified=False,source_status='stale-cleanup',at=221,names=0)))
            result=reputation_view(root,222,session)
            self.assertEqual(result['state'],'unavailable')
            self.assertIn('stale',result['detail'])

    def test_notice_does_not_repeat_for_each_rep_update(self):
        gate=NoticeGate()
        self.assertTrue(gate.consume(dict(state='restart'),[1]))
        self.assertFalse(gate.consume(dict(state='restart',written_at=200),[1]))
        self.assertFalse(gate.consume(dict(state='ready'),[2]))
        self.assertTrue(gate.consume(dict(state='restart'),[2]))

    def test_permission_error_has_an_in_app_recovery_action(self):
        self.assertIn('Allow game-text access',error_message(PermissionError()))

    def test_native_text_rewrite_is_automatically_reannotated_without_another_rpc(self):
        from questing import Questing
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ini=root/'Data/Localization/english/global.ini';ini.parent.mkdir(parents=True);ini.write_text('base')
            (root/'reputation_snapshot.json').write_text('{}')
            q=Questing(root,root/'Game.log')
            def sync(_):
                ini.write_text('annotated')
                return dict(changed=True,names=1,requires_game_text_reload=True)
            try:
                with patch('installation.RELEASE',False),patch('installation.reference_paths',return_value={'game':root}),patch('tools.sync_reputation_names.sync',side_effect=sync) as write,patch('app_lifecycle.game_process_ids',return_value={1}):
                    q.sync_names(100);q.sync_names(104);self.assertEqual(write.call_count,1)
                    ini.write_text('native blueprint update')
                    stamp=ini.stat().st_mtime_ns;os.utime(ini,ns=(stamp+1000000,stamp+1000000))
                    q.sync_names(108);self.assertEqual(write.call_count,2)
                    self.assertEqual(ini.read_text(),'annotated')
                    self.assertFalse(q.future)
            finally:q.close()

    def test_new_balances_rewrite_labels_and_next_game_process_clears_restart(self):
        from questing import Questing
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ini=root/'Data/Localization/english/global.ini';ini.parent.mkdir(parents=True);ini.write_text('old labels')
            snapshot=root/'reputation_snapshot.json';snapshot.write_text('{}')
            q=Questing(root,root/'Game.log')
            def sync(_):
                ini.write_text('new labels')
                return dict(changed=True,names=14,verified=True,source_status='verified',requires_game_text_reload=True)
            try:
                with patch('installation.reference_paths',return_value={'game':root}),patch('tools.sync_reputation_names.sync',side_effect=sync) as write,patch('app_lifecycle.game_process_ids',return_value={1}):
                    q.sync_names(100)
                    snapshot.write_text('{"new_balance":true}')
                    stamp=snapshot.stat().st_mtime_ns;os.utime(snapshot,ns=(stamp+1000000,stamp+1000000))
                    q.sync_names(104)
                    self.assertEqual(write.call_count,2)
                self.assertEqual(reputation_view(root,105,dict(game_pids=[1],written_at=105))['state'],'restart')
                self.assertEqual(reputation_view(root,105,dict(game_pids=[2],written_at=105))['state'],'ready')
            finally:q.close()
