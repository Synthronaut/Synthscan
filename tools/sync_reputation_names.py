"""Preview/apply organization-name snapshots while preserving all other strings."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from native_control import DATA
from telemetry_ipc import read_shared_json, publish_json
from game_records import GameRecords
from reputation_strings import annotate_names

from installation import reference_paths
GAME=None


def snapshot_for_annotation(snapshot, previous, now=None):
    now=time.time() if now is None else now
    read_at=snapshot.get('read_at') if isinstance(snapshot,dict) else None
    fresh=(isinstance(snapshot,dict) and snapshot.get('source')=='authenticated_reputation_service'
           and snapshot.get('own_character_verified') is True and snapshot.get('complete') is True
           and isinstance(read_at,(int,float)) and 0 <= now-read_at <= 120
           and isinstance(snapshot.get('records'),list) and bool(snapshot['records']))
    if fresh:return snapshot,True
    entries=(previous or {}).get('entries') or {}
    if not entries:
        raise ValueError('Current reputation unavailable; no stale managed number labels remain to remove')
    # Restore only organization-name lines recorded in our localization journal.
    # Keep the old account snapshot in AppData as history, but never write it
    # back into the current game text after it has gone stale.
    return dict(source='stale-cleanup',own_character_verified=True,complete=True,
                read_at=now,character_key=(previous or {}).get('character_key',''),records=[]),False


def sync(apply=False):
    from localization_lock import localization_lock
    game=reference_paths()['game']
    with localization_lock(game/'Data/Localization/english/global.ini'):
        return _sync(apply)


def _sync(apply=False):
    paths=reference_paths();game=paths['game']
    snapshot=read_shared_json(DATA/'reputation_snapshot.json',limit=1024*1024)
    state_path=DATA/'reputation_localization_state.json'
    previous=read_shared_json(state_path,limit=1024*1024) if state_path.exists() else None
    snapshot,verified=snapshot_for_annotation(snapshot,previous)
    audit=json.loads(paths['audit'].read_text(encoding='utf-8'))
    manifest=json.loads((game/'build_manifest.id').read_text())
    if manifest['Data']['BuildId']!=audit['build']['BuildId']:
        raise ValueError('Game build changed; extract and review reputation definitions first')
    store=GameRecords(paths['records'],paths['localization'])
    factions={}
    for path in (store.root/'libs/foundry/records/factions/factionreputation').rglob('*.json'):
        value=store.read(path)['_RecordValue_']
        if value.get('GEID') and value.get('displayName'):
            kind='npc' if value.get('isNPC') else 'org'
            factions[f"urn:sc:reputations:{kind}:geid:{value['GEID']}"]=dict(key=value['displayName'])
    ini=game/'Data/Localization/english/global.ini'
    before=ini.read_bytes()
    text,state=annotate_names(before.decode('utf-8'),snapshot,factions,{s['name']:s for s in audit['scopes']},previous)
    after=text.encode('utf-8')
    state.update(build_id=manifest['Data']['BuildId'],before_sha256=hashlib.sha256(before).hexdigest(),
                 after_sha256=hashlib.sha256(after).hexdigest(),phase='prepared',requires_game_text_reload=True,
                 source_status='verified' if verified else 'stale-cleanup',verified=verified)
    (DATA/'reputation_names_preview.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
    if apply and after!=before:
        from game_text_lifecycle import Manager,INI
        manager=Manager(game,DATA)
        if not manager.read().get('enabled',True):return dict(applied=False,changed=False,names=0,enabled=False)
        if not publish_json(state_path,state):raise OSError('Could not save restoration journal; game file unchanged')
        try:
            manager.write(INI,after)
        except Exception:
            if previous is not None:publish_json(state_path,previous)
            raise
        state['phase']='applied';publish_json(state_path,state)
    elif apply and not verified:
        state['phase']='applied'
        if not publish_json(state_path,state):raise OSError('Could not save stale-reputation cleanup state')
    return dict(applied=bool(apply),changed=after!=before,names=len(state['entries']),verified=verified,
                          source_status=state['source_status'],
                          skipped=state['skipped'],requires_game_text_reload=True,
                          examples=[e['written'] for e in list(state['entries'].values())[:5]])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    print(json.dumps(sync(args.apply)))


if __name__=='__main__':main()
