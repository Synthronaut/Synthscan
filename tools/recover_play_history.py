"""Replay retail logs into a private report. Explicit --apply backs up first."""
import csv
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blueprint_strings import item_key
from game_records import walk_nodes
from installation import PROFILE, reference_paths
from mission_log import MissionLog, clean_title
from questing import mission_event
from session_overview import play_events, stamp


def scan(path, subject):
    missions = {}
    grants = {}
    with path.open('rb') as stream:
        head = stream.read(65536)
        if not re.search(rb'Environment:\s+PUB\b', head):
            return None
        version = re.search(rb'Branch: sc-alpha-([\d.]+)', head)
        if not version:
            return None
        stream.seek(0)
        owners = set()
        for raw in stream:
            if b'AccountLoginCharacterStatus_Character' in raw and b'STATE_CURRENT' in raw:
                owners.update(re.findall(rb'accountId (\d+)', raw))
            if not any(x in raw for x in (b'Received Blueprint:', b'Contract Accepted:',
                                          b'<EndMission>', b'<CLocalMissionPhaseMarker::CreateMarker>')):
                continue
            line = raw.decode('utf8', 'replace')
            at = stamp(line[1:line.find('>')])
            if not at:
                continue
            for event in play_events(line):
                if event['type'] == 'blueprint_received':
                    grants.setdefault(item_key(event['name']), (at, event['name']))
            event = mission_event(line)
            if event:
                row = missions.setdefault(event['id'], {})
                key = event.get('status', 'marker')
                if key not in row or (key != 'Accepted' and at > row[key]['at']):
                    row[key] = dict(event, at=at, source='game_log')
        if owners != {subject}:
            return None
    return version[1].decode(), grants, missions


def definitions(folder):
    values = {}
    for path in (folder/'rep50').rglob('*.json'):
        value = json.loads(path.read_bytes())['_RecordValue_']
        if 'reputationAmount' in value:
            values[path.name.lower()] = value['reputationAmount']
    result = {}
    for path in (folder/'missions').rglob('*careerboard*.json'):
        for node in walk_nodes(json.loads(path.read_bytes())):
            if node.get('_Type_') != 'CareerContract':
                continue
            rep, money = [], 'Unknown'
            for outcome in node['contractResults']['contractResults']:
                if not outcome.get('missionResults', [False])[0]:
                    continue
                if outcome['_Type_'] == 'ContractResult_CalculatedReward':
                    money = 'Dynamic'
                params = outcome.get('contractResultReputationAmounts')
                if params:
                    name = Path(params['factionReputation']).stem.lower().removeprefix('factionreputation_')
                    amount = values.get(Path(params['reward']).name.lower(), '?')
                    rep.append(f'{name} {amount}')
            result[node['id']] = (' / '.join(rep), money)
    return result


def main():
    game = reference_paths()['game']
    live = game/'Game.log'
    account, = set(re.findall(rb'accountId (\d+).*?state STATE_CURRENT', live.read_bytes()))
    out = Path(tempfile.mkdtemp(prefix='history-', dir=PROFILE))
    print(out)
    folder = ROOT/'research/audit_5_0_blueprints'
    defs = definitions(folder)
    grants, missions = {}, {}
    paths = sorted((game/'logbackups').glob('Game*.log'), key=lambda p:p.stat().st_mtime)+[live]
    used = 0
    for path in paths:
        data = scan(path, account)
        if not data:
            print('Skipped (version or account unconfirmed)',path.name)
            continue
        used += 1
        version, rewards, rows = data
        for key, pair in rewards.items():
            grants.setdefault(key, pair)
        for mid, row in rows.items():
            combined = missions.setdefault(mid, {})
            for key, event in row.items():
                if key not in combined or (key != 'Accepted' and event['at'] > combined[key]['at']):
                    combined[key] = event
            combined.update(version=version, file=path.name)
    for row in missions.values():
        ends = [key for key in row if key not in ('marker','Accepted','version','file')]
        if ends:
            last = max(ends, key=lambda key:row[key]['at'])
            for key in ends:
                if key != last:
                    del row[key]
    print('logs', used, '/', len(paths), 'distinct grants', len(grants))
    with (out/'contracts.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Log','Version','Accepted local','Title','Status','Configured success rep','Payment rule','Actual UEC','Actual XP','Actual rep','Mission','Definition'])
        for mid, row in missions.items():
            if 'Accepted' not in row:
                continue
            definition = row.get('marker', {}).get('definition_id','')
            rep, money = defs.get(definition, ('','Unknown')) if row['version']=='5.0.0' else ('','Unknown')
            status = next((k for k in row if k not in ('marker','Accepted','version','file')), 'Unknown')
            writer.writerow([row['file'],row['version'],datetime.fromtimestamp(row['Accepted']['at']),
                clean_title(row['Accepted']['title']),status,rep,money,*(['Unknown']*3),mid,definition])
    library = PROFILE/'owned_blueprints.txt'
    original = library.read_bytes()
    lines = original.decode('utf-8-sig').splitlines()
    known = {item_key(fields[2]) for line in lines if len(fields:=line.split('\t'))>=3 and fields[0] in ('owned','not-owned')}
    additions = []
    for key,(at,name) in grants.items():
        if key and key not in known and not re.search(r'[\x00-\x1f\ufffd]', name):
            additions.append(f'owned\t{datetime.fromtimestamp(at, timezone.utc):%Y-%m-%d %H:%M}\t{name}\tlog')
    print('new grants', len(additions), ascii(additions[:6]))
    (out/'additions.txt').write_text('\n'.join(additions),encoding='utf8')
    if '--apply' not in sys.argv:
        return
    shutil.copy2(library, out/library.name)
    db = PROFILE/'mission_log.sqlite3'
    with sqlite3.connect(db) as src, sqlite3.connect(out/db.name) as dst:
        src.backup(dst)
    book = MissionLog(PROFILE)
    try:
        before = book.db.total_changes
        for mid,row in missions.items():
            if 'Accepted' not in row:
                continue
            saved = book.db.execute('SELECT body FROM missions WHERE id=?',(mid,)).fetchone()
            old = json.loads(saved[0]) if saved else {}
            for key,event in row.items():
                if key in ('version','file') or (key=='marker' and old.get('definition_id')):
                    continue
                if old.get('accepted_at' if key=='Accepted' else 'ended_at') and key!='marker':
                    continue
                book.mission(event)
            if row['file'] != live.name and not any(k in row for k in ('Complete','Abandon','Fail','Deactivate')):
                # An archived acceptance alone cannot establish a currently active contract.
                with book.db:
                    book.db.execute("""UPDATE missions SET body=json_set(body,'$.status','Unknown')
                        WHERE id=? AND json_extract(body,'$.status')='Accepted'
                        AND json_extract(body,'$.ended_at') IS NULL""", (mid,))
        print('DB changes', book.db.total_changes-before)
    finally:
        book.close()
    if additions:
        pending = out/'library.tmp'
        pending.write_bytes(original.rstrip(b'\r\n')+b'\r\n'+('\r\n'.join(additions)+'\r\n').encode())
        if library.read_bytes()!=original:
            raise RuntimeError('Library changed during import')
        os.replace(pending,library)


if __name__=='__main__':
    main()
