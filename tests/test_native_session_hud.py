import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from native_session_hud import hud_state,RibbonSessionState,server_hud_enabled
from native_bridge import ribbon_snapshot

class NativeSessionHUDTests(unittest.TestCase):
    def test_server_hud_has_no_screen_reader(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        for name in ('native_bridge.py', 'native_session_hud.py', 'tools/package_modules.py'):
            text = (root/name).read_text(encoding='utf8')
            for forbidden in ('RibbonPopulation', 'displayinfo_glyphs.npz', 'WindowTelemetryCapture'):
                self.assertNotIn(forbidden, text, name)

    def test_popout_visibility_does_not_toggle_server_ribbon(self):
        for popout in (True,False,True,False):
            self.assertTrue(server_hud_enabled(dict(show_hud=popout,session_strip=True)))
            self.assertFalse(server_hud_enabled(dict(show_hud=popout,session_strip=False)))
        self.assertTrue(server_hud_enabled(dict(show_hud=False)))

    def snapshot(self):
        return dict(owner_pid=42,written_at=100,session_token='join',full_shard_id='pub_use1b_12881860_200',
                    shard_name='TEST NAME',region='US-EAST',hop='RETURN #2',location='',game_pids=[9])
    def test_native_identity_uses_existing_name_and_full_shard(self):
        state=hud_state(self.snapshot(),42,101)
        self.assertEqual(state['callsign'],'TEST NAME');self.assertEqual(state['shard_id'],'200')
        self.assertEqual(state['region_display'],'US-EAST');self.assertEqual(state['hop_status'],'RETURN #2')
    def test_wrong_owner_or_stale_bridge_hides_session(self):
        for owner,now in [(99,101),(42,105),(42,99)]:
            self.assertIsNone(hud_state(self.snapshot(),owner,now)['session_token'])
    def test_source_timestamps_are_not_freshened_by_bridge_publication(self):
        snapshot=self.snapshot();snapshot['hud_state']=dict(client_fps=60,ping_ms=45,
            metric_meta=dict(client_fps=dict(observed_at=98),ping_ms=dict(observed_at=100,source='game_udp_ping_pong')))
        state=hud_state(snapshot,42,101)
        self.assertNotIn('client_fps',state);self.assertEqual(state['ping_ms'],45)
        self.assertEqual(state['metric_meta']['ping_ms']['source'],'game_udp_ping_pong')
    def test_main_menu_does_not_reuse_previous_shard(self):
        snapshot=self.snapshot();snapshot.update(session_token=None,full_shard_id='',shard_name='Main menu')
        state=hud_state(snapshot,42,101)
        self.assertEqual(state['connection_status'],'main_menu');self.assertEqual(state['shard_id'],'--')

    def test_5_0_telemetry_keeps_ribbon_in_verse_without_log_token(self):
        snapshot = dict(owner_pid=42, written_at=100, session_token=None, full_shard_id='',
                        shard_name='Main menu', region='', game_pids=[9],
                        sc_telemetry={'connected': True, 'game_state': 3,
                                      'shard_id': 'pub_use1b_12881860_200',
                                      'server_fps': 21.3, 'client_fps': 67.7,
                                      'ping_ms': 189.8},
                        sessions=[{'full_shard_id': 'pub_use1b_12881860_200',
                                   'telemetry': {'avg_sfps': 21.6, 'sfps_samples': 366}}])
        state = hud_state(snapshot, 42, 101)
        self.assertEqual(state['connection_status'], 'connected')
        self.assertEqual(state['full_shard_id'], 'pub_use1b_12881860_200')
        self.assertEqual(state['server_fps'], 21.3)
        self.assertEqual(state['server_fps_avg'], 21.6)

    def test_brief_delay_retains_only_labelled_identity_for_same_game(self):
        view=RibbonSessionState();snapshot=self.snapshot()
        snapshot['hud_state']=dict(client_fps=60,ping_ms=45,server_fps=30,shard_pop=80,location_display='Old location',metric_meta={})
        view.update(snapshot,42,101)
        state=view.update(snapshot,42,105,{9})
        self.assertEqual(state['callsign'],'TEST NAME');self.assertEqual(state['shard_id'],'200')
        self.assertTrue(state['last_known_identity']);self.assertEqual(state['connection_status'],'refreshing')
        self.assertIsNone(state['session_token']);self.assertIn('LAST KNOWN',state['feed_status'])
        for field in ('client_fps','ping_ms','server_fps','shard_pop','location_display','metric_meta'):
            self.assertNotIn(field,state)

    def test_missing_or_unreadable_snapshot_has_bounded_grace(self):
        view=RibbonSessionState();view.update(self.snapshot(),42,101)
        self.assertEqual(view.update({},42,105,{9})['connection_status'],'refreshing')
        self.assertEqual(view.update({},42,129,{9})['connection_status'],'refreshing')
        self.assertEqual(view.update({},42,130,{9})['connection_status'],'unavailable')

    def test_exit_or_new_game_process_prevents_identity_retention(self):
        for games in (set(),{10},None):
            view=RibbonSessionState();view.update(self.snapshot(),42,101)
            state=view.update({},42,105,games)
            self.assertNotIn('last_known_identity',state)
            self.assertIsNone(view.last)

    def test_confirmed_menu_clears_retained_identity_immediately(self):
        view=RibbonSessionState();view.update(self.snapshot(),42,101)
        snapshot=self.snapshot();snapshot.update(written_at=105,session_token=None,full_shard_id='',shard_name='Main menu')
        self.assertEqual(view.update(snapshot,42,106)['connection_status'],'main_menu')
        self.assertNotIn('last_known_identity',view.update({},42,110,{9}))

    def test_newer_but_delayed_hop_never_reuses_old_shard(self):
        view=RibbonSessionState();view.update(self.snapshot(),42,101)
        snapshot=self.snapshot();snapshot.update(written_at=102,session_token='join-two',full_shard_id='pub_use1b_12881860_201')
        self.assertEqual(view.update(snapshot,42,107,{9})['connection_status'],'unavailable')

    def test_fresh_hop_replaces_retained_identity_and_removes_updating(self):
        view=RibbonSessionState();view.update(self.snapshot(),42,101);view.update({},42,105,{9})
        snapshot=self.snapshot();snapshot.update(written_at=106,session_token='new',full_shard_id='pub_use1b_12881860_201',shard_name='Second shard')
        state=view.update(snapshot,42,107)
        self.assertEqual(state['shard_id'],'201');self.assertEqual(state['session_token'],'new')
        self.assertNotIn('last_known_identity',state);self.assertNotIn('feed_status',state)

    def test_wrong_owner_or_clock_reversal_clears_retained_identity(self):
        for other,now in [(dict(self.snapshot(),owner_pid=99),105),({},99)]:
            view=RibbonSessionState();view.update(self.snapshot(),42,101)
            self.assertNotIn('last_known_identity',view.update(other,42,now,{9}))

    def test_small_ribbon_snapshot_excludes_optional_heavy_data_without_freshening_metrics(self):
        snapshot=self.snapshot();snapshot.update(diary={'large':'payload'},questing={'slow':'collector'},hud_state={'metric_meta':{'ping_ms':{'observed_at':98}}},interdictions={'alerts':[{'id':'live-alert'}]})
        result=ribbon_snapshot(snapshot)
        self.assertNotIn('diary',result);self.assertNotIn('questing',result)
        self.assertEqual(result['written_at'],100)
        self.assertEqual(result['hud_state']['metric_meta']['ping_ms']['observed_at'],98)
        self.assertEqual(result['interdictions']['alerts'][0]['id'],'live-alert')

    def test_generic_name_is_not_painted_as_a_second_shard_label(self):
        from hud_appearance import render_original_bar
        for name in ('Shard 200', 'SHARD 200', ' shard 00200 '):
            snapshot = self.snapshot();snapshot['shard_name'] = name
            view = RibbonSessionState();state = view.update(snapshot,42,101)
            canvas = Mock();canvas.bbox.return_value = (0,0,100,16)
            hud = SimpleNamespace(state=state,bar_canvas=canvas,bar_width=1600,BAR_HEIGHT=24,compact=True)
            render_original_bar(hud)
            labels = [str(call.kwargs.get('text','')) for call in canvas.create_text.call_args_list]
            self.assertEqual(sum('SHARD' in label.upper() for label in labels), 1, labels)
            self.assertFalse(any('NAME NOT CAPTURED' in label for label in labels),labels)

    def test_actual_ribbon_painter_keeps_identity_and_shows_updating_without_stale_stats(self):
        from hud_appearance import render_original_bar
        view=RibbonSessionState();view.update(self.snapshot(),42,101)
        state=view.update({},42,105,{9})
        canvas=Mock();canvas.bbox.return_value=(0,0,100,16)
        hud=SimpleNamespace(state=state,bar_canvas=canvas,bar_width=1600,BAR_HEIGHT=24,compact=True)
        render_original_bar(hud)
        text=' | '.join(str(call.kwargs.get('text','')) for call in canvas.create_text.call_args_list)
        self.assertNotIn('TEST NAME',text);self.assertIn('SHARD 200',text)
        # The compact ribbon now keeps a fixed server slot and deliberately
        # omits the old transient "UPDATING" badge; that badge was a source of
        # horizontal reflow whenever telemetry resumed.
        self.assertNotIn('UPDATING · LAST KNOWN SHARD',text)
        for label in ('PLAYER FPS:','SRV FPS:','PING:','MAIN MENU'):
            self.assertNotIn(label,text)

    def test_ribbon_banner_animator_10s_scroll_in_hold_and_scroll_out(self):
        from companion_toasts import RibbonBannerAnimator
        from hud_appearance import render_original_bar
        anim=RibbonBannerAnimator(scroll_in=0.28,hold=10.0,scroll_out=0.26)
        ev=dict(id='ev-1',kind='uex_message',category='uex',title='UEX Message · Ouratite (Q960)',detail='From TraderJoe · 25M aUEC',at=100.0)
        anim.enqueue([ev],now=100.0)
        self.assertTrue(anim.active())
        st_in=anim.step(now=100.14,session_token='join',enabled=True)
        self.assertEqual(st_in['phase'],'scrolling_in')
        self.assertGreater(st_in['stats_dy_frac'],0.0)
        self.assertLess(st_in['notif_dy_frac'],0.0)
        # Enters 10s holding phase at 100.28
        st_hold=anim.step(now=100.30,session_token='join',enabled=True)
        self.assertEqual(st_hold['phase'],'holding')
        self.assertEqual(st_hold['notif_dy_frac'],0.0)
        # Still holding 9 seconds later
        st_hold_late=anim.step(now=109.50,session_token='join',enabled=True)
        self.assertEqual(st_hold_late['phase'],'holding')
        self.assertGreater(st_hold_late['hold_rem_frac'],0.0)
        # Render bar while holding notification
        view=RibbonSessionState();state=view.update(self.snapshot(),42,101)
        canvas=Mock();canvas.bbox.return_value=(0,0,100,16);canvas.find_all.return_value=(1,2,3)
        hud=SimpleNamespace(state=state,bar_canvas=canvas,bar_width=1600,BAR_HEIGHT=24,compact=True,
                            notification_history=object(),notifications_history=[ev],banner_state=st_hold_late)
        render_original_bar(hud)
        text=' | '.join(str(call.kwargs.get('text','')) for call in canvas.create_text.call_args_list)
        self.assertIn('UEX MSG',text)
        self.assertIn('UEX Message · Ouratite (Q960)',text)
        self.assertIn('ALERTS:',text)
        self.assertEqual(hud.notices_hit['count'],1)
        # Scrolls out after 10s hold and returns to idle
        st_out=anim.step(now=110.35,session_token='join',enabled=True)
        self.assertEqual(st_out['phase'],'scrolling_out')
        st_idle=anim.step(now=110.70,session_token='join',enabled=True)
        self.assertEqual(st_idle['phase'],'idle')
        self.assertFalse(anim.active())

    def test_combat_and_bomb_kill_styles_render_in_top_server_hud(self):
        from companion_toasts import NoticeGate, RibbonBannerAnimator, event_style
        from hud_appearance import render_original_bar
        gate=NoticeGate(started_at=90.0)
        events=[
            dict(id='c1',kind='combat_death',category='killed_by',title='KILLED BY: Selsi01',detail='Destroyed your Anvil Arrow · Combat [flag 4066]',at=100.0),
            dict(id='c2',kind='combat_kill',category='you_killed',title='YOU KILLED: Twinkiefingers (Aegis Gladius)',detail='Destroyed Twinkiefingers · Combat [flag 4066]',at=101.0),
            dict(id='c3',kind='bomb_kill',category='bomb_kill',title='BOMBED / BLASTED BY: FuntimeAuditorium',detail='Destroyed your Drake Golem OX · Explosive / Ordnance flag [2022]',at=102.0),
        ]
        consumed=gate.consume(dict(owner_pid=42,written_at=102.0,events=events),42,'join',True,102.5)
        self.assertEqual(len(consumed),3)
        self.assertEqual(event_style(events[0])['label'],'KILLED BY')
        self.assertEqual(event_style(events[1])['label'],'KILL')
        self.assertEqual(event_style(events[2])['label'],'BOMB / BLAST')

        anim=RibbonBannerAnimator()
        anim.enqueue([events[2]],now=102.0)
        st_hold=anim.step(now=103.0,session_token='join',enabled=True)
        view=RibbonSessionState();state=view.update(self.snapshot(),42,103)
        canvas=Mock();canvas.bbox.return_value=(0,0,100,16);canvas.find_all.return_value=(1,2,3)
        hud=SimpleNamespace(state=state,bar_canvas=canvas,bar_width=1600,BAR_HEIGHT=24,compact=True,
                            notification_history=object(),notifications_history=events,banner_state=st_hold)
        render_original_bar(hud)
        text=' | '.join(str(call.kwargs.get('text','')) for call in canvas.create_text.call_args_list)
        self.assertIn('BOMB / BLAST',text)
        self.assertIn('BOMBED / BLASTED BY: FuntimeAuditorium',text)

    def test_calm_ribbon_telemetry_rate_limits_and_smooths_jitter(self):
        from native_session_hud import CalmRibbonTelemetry, stabilize_ribbon_width
        calm = CalmRibbonTelemetry(refresh_seconds=5.0, hold_seconds=9.0)
        base = {'connection_status': 'connected', 'session_token': 'tok-1', 'full_shard_id': 'pub_use1b_1_200',
                'client_fps': 61.4, 'ping_ms': 14.3, 'server_fps': 29.8}
        first = calm.apply(base, 100.0)
        self.assertEqual(first['client_fps'], 61.0)
        self.assertEqual(first['ping_ms'], 14.0)
        self.assertEqual(first['server_fps'], 29.8)

        # Within 5s window, rapid 1s jitter does not change displayed values.
        jitter = dict(base, client_fps=72.0, ping_ms=28.0, server_fps=20.0)
        second = calm.apply(jitter, 102.0)
        self.assertEqual(second['client_fps'], 61.0)
        self.assertEqual(second['ping_ms'], 14.0)

        # After 5s, sub-deadband noise (+/-1 FPS / +/-1ms) still stays still.
        small = dict(base, client_fps=62.4, ping_ms=15.4, server_fps=29.5)
        third = calm.apply(small, 105.5)
        self.assertEqual(third['client_fps'], 61.0)
        self.assertEqual(third['ping_ms'], 14.0)

        # Large real shift after 5s updates cleanly.
        shifted = dict(base, client_fps=45.0, ping_ms=32.0, server_fps=14.0)
        fourth = calm.apply(shifted, 111.0)
        self.assertEqual(fourth['client_fps'], 45.0)
        self.assertEqual(fourth['ping_ms'], 32.0)

        # Brief metric absence within hold_seconds does not pop segment out/in.
        dropped = {'connection_status': 'connected', 'session_token': 'tok-1', 'full_shard_id': 'pub_use1b_1_200'}
        held = calm.apply(dropped, 115.0)
        self.assertEqual(held['client_fps'], 45.0)

        # Monotonic ribbon width stabilization grows in coarse steps and never shrinks mid-session.
        w1 = stabilize_ribbon_width(720, None, mode_changed=True, connected=True)
        w2 = stabilize_ribbon_width(930, w1, mode_changed=False, connected=True)
        w3 = stabilize_ribbon_width(700, w2, mode_changed=False, connected=True)
        self.assertEqual(w1, 1280)
        self.assertEqual(w2, 1280)
        self.assertEqual(w3, w2)

if __name__=='__main__':unittest.main()
