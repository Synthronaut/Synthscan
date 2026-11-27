"""Safe customization for Star Citizen Main Menu Persistent Universe text keys in global.ini."""
from __future__ import annotations

import json
from pathlib import Path
import re

from installation import PROFILE
from telemetry_ipc import publish_json, read_shared_json

MENU_KEY_SPECS = (
    (
        'ui_pregame_persistentuniverse',
        'Card title',
        'Persistent Universe',
        120,
    ),
    (
        'Frontend_PU_ReenterPU',
        'Enter button text',
        'Enter Star Citizen Universe',
        120,
    ),
    (
        'Frontend_PU_Version',
        'Top version badge',
        'Alpha 4.10: Siege of Orison',
        120,
    ),
    (
        'ui_pregame_persistentuniverse_desc',
        'Hover card description (supports {patch}, {home}, {spawn})',
        'Experience the Star Citizen Alpha universe. Join your friends, visit space stations, execute contracts, all in a persistent expanding universe.',
        500,
    ),
)

ALLOWED_MENU_KEYS: tuple[str, ...] = tuple(spec[0] for spec in MENU_KEY_SPECS)
_LIMITS = {spec[0]: spec[3] for spec in MENU_KEY_SPECS}
_SETTINGS_FILENAME = 'custom_menu_texts.json'


def menu_texts_path(profile: Path | str = PROFILE) -> Path:
    return Path(profile) / _SETTINGS_FILENAME


def _sanitize_value(key: str, raw: object) -> str:
    if key not in _LIMITS:
        raise ValueError(f'Unsupported menu text key: {key}')
    txt = str(raw or '').replace('\r', ' ').replace('\n', ' ').replace('\0', '').strip()
    if len(txt) > _LIMITS[key]:
        txt = txt[:_LIMITS[key]].rstrip()
    low = txt.casefold()
    if key != 'ui_pregame_persistentuniverse_desc' and (
        'potential blueprints' in low or 'multiple blueprint pools' in low
    ):
        raise ValueError('Blueprint pool lists are not allowed in title/button menu keys')
    return txt


def load_custom_menu_texts(profile: Path | str = PROFILE) -> dict[str, str]:
    """Return {menu_key: custom_text} containing only non-empty valid overrides."""
    path = menu_texts_path(profile)
    data = None
    if path.exists():
        try:
            data = read_shared_json(path)
        except (OSError, ValueError):
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                data = None
    if not isinstance(data, dict):
        return {}
    entries = data.get('entries') if isinstance(data.get('entries'), dict) else data
    out: dict[str, str] = {}
    for key in ALLOWED_MENU_KEYS:
        val = entries.get(key)
        if val is None:
            continue
        try:
            clean = _sanitize_value(key, val)
        except ValueError:
            continue
        if clean:
            out[key] = clean
    return out


def save_custom_menu_texts(profile: Path | str, entries: dict[str, str]) -> dict[str, str]:
    clean: dict[str, str] = {}
    for key in ALLOWED_MENU_KEYS:
        if key not in entries:
            continue
        val = _sanitize_value(key, entries[key])
        if val:
            clean[key] = val
    payload = {'schema': 1, 'entries': clean}
    publish_json(menu_texts_path(profile), payload)
    return clean


def resolve_menu_overrides(
    profile: Path | str = PROFILE,
    *,
    game_dir: Path | str | None = None,
) -> dict[str, str]:
    """Expand {patch}, {home}, and {spawn} tokens in saved custom Main Menu entries."""
    saved = load_custom_menu_texts(profile)
    if not saved:
        return {}
    patch_str = ''
    if game_dir:
        try:
            from patch_version import resolve_game_patch
            patch_str = str(resolve_game_patch(game_dir).get('patch') or '')
        except Exception:
            patch_str = ''
    home_str = ''
    spawn_str = ''
    spawn_path = Path(profile) / 'spawn_state.json'
    if spawn_path.exists():
        try:
            sdata = read_shared_json(spawn_path)
            if isinstance(sdata, dict):
                home_str = str(sdata.get('home_location_name') or sdata.get('home_label') or '')
                spawn_str = str(sdata.get('spawn_location_name') or sdata.get('spawn_label') or '')
        except (OSError, ValueError):
            pass
    tokens = {
        '{patch}': patch_str or 'Current Patch',
        '{home}': home_str or 'Unset Home',
        '{spawn}': spawn_str or home_str or 'Default Spawn',
    }
    resolved: dict[str, str] = {}
    for k, v in saved.items():
        text = v
        for tok, rep in tokens.items():
            text = re.sub(re.escape(tok), lambda _m, r=rep: r, text, flags=re.I)
        resolved[k] = text.strip()
    return resolved
