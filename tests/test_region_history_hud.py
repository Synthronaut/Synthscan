import unittest
from region_history_hud import recent_visits


class RecentVisitsTests(unittest.TestCase):
    def test_names_keep_numeric_identity_without_repeating_generic_labels(self):
        sessions = [dict(joined_at=f'2026-10-22T07:0{i}:00Z', server_name=name,
                         shard_id='00100', full_shard_id=f'pub_region_{i}_100')
                    for i, name in enumerate(('Timothy', 'Shard 100', 'SHARD 00100', ''))]
        rows = recent_visits(dict(sessions=sessions))
        self.assertEqual([r['server'] for r in rows],
                         ['Shard 100', 'Shard 100', 'Shard 100', 'Timothy · Shard 100'])
        self.assertEqual(len({r['full'] for r in rows}), 4)

    def test_sorted_visits_current_session_and_taipei_times(self):
        old=dict(joined_at='2026-10-21T07:00:00Z',left_at='2026-10-21T09:00:00Z',region_display='EU',full_shard_id='old')
        new=dict(joined_at='2026-10-22T07:00:00Z',active=True,region_display='Asia',full_shard_id='new',server_name='Example')
        rows=recent_visits(dict(sessions=[old,new,dict(joined_at='invalid')],session_token='join',full_shard_id='new'))
        self.assertEqual(len(rows),2)
        self.assertTrue(rows[0]['current'])
        self.assertEqual(rows[0]['times'],'2026-10-22 15:00:00 → now')
        self.assertEqual(rows[1]['times'],'2026-10-21 15:00:00 → 2026-10-21 17:00:00')

    def test_open_ended_old_visit_is_not_claimed_current(self):
        rows=recent_visits(dict(sessions=[dict(joined_at='2026-10-22T07:00:00Z',active=True,full_shard_id='old')]))
        self.assertFalse(rows[0]['current'])
        self.assertIn('end unrecorded',rows[0]['times'])

    def test_each_server_hop_is_retained_and_history_is_bounded(self):
        sessions=[dict(joined_at=f'2026-10-22T07:{i:02d}:00Z',region_display='Asia') for i in range(12)]
        self.assertEqual(len(recent_visits(dict(sessions=sessions))),8)
        self.assertEqual(sessions[0]['joined_at'],'2026-10-22T07:00:00Z')

    def test_recent_notifications_formats_friends_tagged_and_uex_messages(self):
        from region_history_hud import recent_notifications
        events=[
            dict(id='1',kind='player_join',category='friend',title='Friend joined: BestFriend',detail='Friend joined your shard',at=1700000000),
            dict(id='2',kind='player_join',category='tagged',title='Trader joined: SpaceMerchant',detail='Tagged player joined your shard · Trader',at=1700000100),
            dict(id='3',kind='uex_message',category='uex',title='UEX Message · Ouratite',detail='From BuyerOne · 25M aUEC',url='https://uexcorp.space/marketplace/negotiate/abc/',at=1700000200),
        ]
        rows=recent_notifications(events,limit=8)
        self.assertEqual([r['id'] for r in rows],['3','2','1'])
        self.assertEqual([r['badge'] for r in rows],['UEX MSG','TAGGED','FRIEND'])
        self.assertEqual(rows[0]['url'],'https://uexcorp.space/marketplace/negotiate/abc/')

    def test_unread_notifications_count_tracks_seen_ids_and_timestamps(self):
        from region_history_hud import unread_notifications_count
        events=[
            dict(id='a',title='Old',at=100.0),
            dict(id='b',title='Newer',at=200.0),
            dict(id='c',title='Latest',at=300.0),
        ]
        self.assertEqual(unread_notifications_count(events,set(),0.0),3)
        self.assertEqual(unread_notifications_count(events,{'a'},200.0),1)
        self.assertEqual(unread_notifications_count(events,{'a','b','c'},300.0),0)
