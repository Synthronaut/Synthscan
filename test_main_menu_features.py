"""Tests for Main Menu friends shard decoding, Main Menu overlay, and custom PU menu texts."""
import json
from pathlib import Path
import tempfile
import tkinter as tk
import unittest

import custom_menu_texts
import main_menu_status
import menu_hud_overlay
import synthstrings_guard
import synthstrings_healer


class _DummyHistory:
    def get_known_name(self, region, shard, full_shard_id=None):
        if full_shard_id == 'pub_apse1a_13220821_014':
            return 'LOTUS'
        return None


class MainMenuFeatureTests(unittest.TestCase):
    def test_decode_friend_shard_extracts_region_number_and_history_name(self):
        asia = main_menu_status.decode_friend_shard(
            'pub_apse1a_13220821_014',
            'persistent_universe',
            history=_DummyHistory(),
        )
        self.assertEqual(asia['region_short'], 'ASIA')
        self.assertEqual(asia['region_label'], 'ASIA-SE (APSE1A)')
        self.assertEqual(asia['shard_num'], '014')
        self.assertEqual(asia['shard_name'], 'LOTUS')
        self.assertEqual(asia['activity_label'], 'In Verse')

        us = main_menu_status.decode_friend_shard('pub_use1b_13165946_020', 'menu')
        self.assertEqual(us['region_short'], 'US')
        self.assertEqual(us['shard_num'], '020')
        self.assertEqual(us['activity_label'], 'Menu')

    def test_custom_menu_texts_and_healer_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profile = root / 'profile'
            game = root / 'LIVE'
            profile.mkdir()
            game.mkdir()
            (game / 'build_manifest.id').write_text(json.dumps({
                'Data': {'Branch': 'sc-alpha-4.10.0', 'RequestedP4ChangeNum': '13220821', 'BuildId': 'test-b'}
            }), encoding='utf-8')
            (profile / 'spawn_state.json').write_text(json.dumps({
                'schema': 1, 'home_location_name': 'Orbituary', 'spawn_location_name': 'Pyro Gateway',
            }), encoding='utf-8')
            custom_menu_texts.save_custom_menu_texts(profile, {
                'ui_pregame_persistentuniverse': 'ENTER THE VERSE',
                'ui_pregame_persistentuniverse_desc': 'Home: {home} | Spawn: {spawn}',
                'Frontend_PU_ReenterPU': 'LAUNCH NOW',
                'Frontend_PU_Version': 'Custom 4.10.3',
            })
            resolved = custom_menu_texts.resolve_menu_overrides(profile, game_dir=game)
            self.assertEqual(resolved['ui_pregame_persistentuniverse'], 'ENTER THE VERSE')
            self.assertEqual(resolved['ui_pregame_persistentuniverse_desc'], 'Home: Orbituary | Spawn: Pyro Gateway')

            # Build minimal valid base global.ini with 1005 keys + menu keys
            lines = [
                'ui_pregame_persistentuniverse=Persistent Universe',
                'ui_pregame_persistentuniverse_desc=Original Desc',
                'Frontend_PU_ReenterPU=Enter Star Citizen Universe',
                'Frontend_PU_Version=Alpha 4.10: Siege of Orison',
            ] + [f'k_{i}=v_{i}' for i in range(1005)]
            base_bytes = ('\r\n'.join(lines) + '\r\n').encode('utf-8')
            rendered, report = synthstrings_healer.render_healed_global_ini(
                base_bytes, set(), custom_overrides=resolved, version_label='4.10.3',
            )
            txt = rendered.decode('utf-8-sig')
            self.assertIn('ui_pregame_persistentuniverse=ENTER THE VERSE', txt)
            self.assertIn('ui_pregame_persistentuniverse_desc=Home: Orbituary | Spawn: Pyro Gateway', txt)
            self.assertIn('Frontend_PU_ReenterPU=LAUNCH NOW', txt)
            self.assertGreaterEqual(report['custom_overrides_applied'], 3)
            # Validate guard accepts custom menu overrides cleanly
            val = synthstrings_guard.validate_render(base_bytes, rendered, min_keys=1000)
            self.assertGreaterEqual(val['keys'], 1000)

    def test_main_menu_overlay_shows_only_on_main_menu(self):
        root = tk.Tk()
        root.withdraw()
        ov = menu_hud_overlay.MainMenuOverlay(root)
        try:
            bounds = {'left': 0, 'top': 0, 'width': 1920, 'height': 1080}
            menu_state = {
                'connection_status': 'main_menu',
                'menu_status': {
                    'verified': True,
                    'auec': 1234567,
                    'party_count': 2,
                    'home_label': 'Orbituary (Pyro)',
                    'spawn_label': 'Pyro Gateway (Pyro)',
                    'online_friends': [
                        {'handle': 'AcePilot', 'region_short': 'ASIA', 'shard_num': '014', 'shard_name': 'LOTUS', 'activity_label': 'In Verse', 'activity_state': 'persistent_universe', 'region_color': '#ef4444'},
                    ],
                },
            }
            ov.update(menu_state, bounds, enabled=True)
            self.assertTrue(ov.visible)
            ov.update(dict(menu_state, connection_status='unavailable'), bounds, enabled=False)
            self.assertFalse(ov.visible)
            ov.update(menu_state, bounds, enabled=True)
            ov.update(dict(menu_state, connection_status='unavailable'), bounds, enabled=True)
            self.assertFalse(ov.visible)
            ov.update(menu_state, bounds, enabled=True)
            ov.update(dict(menu_state, connection_status='connected'), bounds, enabled=True)
            self.assertFalse(ov.visible)
        finally:
            ov.close()
            root.destroy()


if __name__ == '__main__':
    unittest.main()
