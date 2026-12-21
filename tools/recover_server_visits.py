"""Merge confirmed 5.0 LIVE joins without replacing any existing visit."""
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from installation import PROFILE, reference_paths
from session_store import ServerLogManager
from telemetry_core import IncrementalGameLog, SHARD_RE, timestamp, atomic_json


def recover(game, profile, apply=False):
    path = profile/'server_log.json'
    original = path.read_bytes()
    doc = json.loads(original)
    saved = doc['sessions']
    live = game/'Game.log'
    account, = set(re.findall(rb'accountId (\d+).*?state STATE_CURRENT',live.read_bytes()))
    additions = []
    with tempfile.TemporaryDirectory() as tmp:
        for log in [*(game/'logbackups').glob('Game*.log'), live]:
            with log.open('rb') as stream:
                if b'Branch: sc-alpha-5.0.0' not in stream.read(65536):
                    continue
            data = log.read_bytes()
            if set(re.findall(rb'<AccountLoginCharacterStatus_Character>.*?accountId (\d+)',data)) != {account}:
                continue
            reader = IncrementalGameLog(log)
            while reader.last_pos < len(data):
                offset = reader.last_pos
                reader.poll()
                if reader.last_pos <= offset:
                    raise IOError('Log changed during replay')
            book = ServerLogManager(Path(tmp)/log.name)
            for e in reader.events:
                if e['type']=='joined':
                    book.start_new_session(*SHARD_RE.fullmatch(e['full_shard_id']).groups(),joined_at=e['at'])
                elif e['type']=='left':
                    book.end_session(e['at'],e.get('reason','disconnect'),e.get('time_source'))
                elif e['type']=='location':
                    book.record_location(e['name'],e['at'])
            if book.get_active_session():
                last = next((timestamp(m[1].decode()) for line in reversed(data.splitlines())
                             if (m:=re.match(rb'<(\d{4}-[^>]+Z)>',line))),None)
                if not last or last < timestamp(book.get_active_session()['joined_at']):
                    raise ValueError('No valid last observation')
                book.end_session(last,'last log observation','last_log_bound')
            for row in book.sessions:
                if any(s.get('full_shard_id')==row['full_shard_id'] and
                       abs((timestamp(s.get('joined_at')) or 0)-timestamp(row['joined_at']))<.01
                       for s in saved+additions):
                    continue
                row['recovered_from']=log.name
                additions.append(row)
    print('Previous',len(saved),'new',len(additions))
    if apply and additions:
        backup = Path(tempfile.mkdtemp(prefix='server-history-',dir=profile))/path.name
        backup.write_bytes(original)
        print('Backup',backup)
        if path.read_bytes()!=original:
            raise RuntimeError('Server history changed during recovery')
        doc['sessions']=sorted(saved+additions,key=lambda s:timestamp(s.get('joined_at')) or 0)
        atomic_json(path,doc)
        after=json.loads(path.read_bytes())['sessions']
        assert len(after)==len(saved)+len(additions) and all(s in after for s in saved)


if __name__=='__main__':
    recover(reference_paths()['game'], PROFILE, '--apply' in sys.argv)
