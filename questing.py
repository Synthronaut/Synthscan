"""Contract observations and verified balances; never book estimated rep as earned."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import re
import time
from telemetry_ipc import publish_json, read_shared_json

ROOT = Path(__file__).resolve().parent
UUID = r'[0-9a-fA-F-]{36}'

def mission_event(line):
    match = re.search(r'<CLocalMissionPhaseMarker::CreateMarker>.*missionId \[(' + UUID + r')\].*contractDefinitionId\[(' + UUID + r')\]',line)
    if match:
        return dict(id=match[1].lower(), definition_id=match[2].lower())
    match = re.search(r'<SHUDEvent_OnNotification> Added notification "Contract Accepted:\s*(.*)".*MissionId: \[(' + UUID + r')\]', line)
    if match:
        title = re.sub(r'<[^>]*>', '', match[1]).rstrip(': ').strip()
        return dict(id=match[2].lower(), title=title, status='Accepted')
    match = re.search(r'<EndMission>.*MissionId\[(' + UUID + r')\].*CompletionType\[([^]]+)\]', line)
    if match:
        return dict(id=match[1].lower(), status=match[2])
    match = re.search(r'<SHUDEvent_OnNotification> Added notification "New Objective:\s*(.*)".*MissionId: \[(' + UUID + r')\]',line)
    if match:
        return dict(id=match[2].lower(), objective=re.sub(r'<[^>]*>','',match[1]).rstrip(': ').strip())
    return None

def own_missions(client):
    q = client.message('sc.external.services.mission_service.v1.QueryActiveMissionsRequest')
    q.queries.add().urn = client.subject
    ids = client.read('mission_service', 'MissionService', 'QueryActiveMissions', q)
    if len(ids.mission_ids) > 100:
        raise ValueError('Mission list exceeds bounded request limit')
    q = client.message('sc.external.services.mission_service.v1.QueryMissionsRequest')
    for row in ids.mission_ids: q.queries.add().mission_id = row.mission_id
    if not q.queries: return []
    response = client.read('mission_service', 'MissionService', 'QueryMissions', q)
    allowed = {row.mission_id for row in ids.mission_ids}
    rows = []
    for m in response.missions:
        if m.mission_id not in allowed or not any(p.player_urn == client.subject for p in m.participants):
            raise ValueError('Mission did not verify own participation')
        def share_values(participant):
            value = getattr(participant, 'share', ())
            values = [value] if type(value) in (int, float) else list(value)
            return [float(v) for v in values if type(v) in (int, float) and math.isfinite(v)]
        shares = [share_values(p) for p in m.participants]
        own_index = next(i for i,p in enumerate(m.participants) if p.player_urn == client.subject)
        normalized = all(len(v) == 1 and 0 <= v[0] <= 1 for v in shares) and abs(sum(v[0] for v in shares)-1) < 1e-5
        owner = getattr(m, 'mission_owner_urn', '')
        rows.append(dict(id=m.mission_id.lower(), definition_id=m.mission_template.contract_definition_id,
                         participants=len(m.participants), state=int(m.mission_state),
                         own_share=shares[own_index][0] if normalized else None,
                         own_share_values=shares[own_index], is_owner=owner == client.subject if owner else None,
                         share_values=shares))
    return rows

def own_wallet(client):
    """Read the signed-in character's funds, validating every returned owner."""
    q = client.message('sc.external.services.ledger.v1.GetFundsRequest')
    response = client.read('ledger', 'LedgerService', 'GetFunds', q)
    if not response.ledgers or any(v.owner_urn != client.subject for v in response.ledgers):
        raise ValueError('Wallet ownership could not be verified')
    balances = {}
    currency = client.pool.FindEnumTypeByName('sc.external.services.ledger.v1.Currency')
    for ledger in response.ledgers:
        label = currency.values_by_number[ledger.funds.currency].name.removeprefix('CURRENCY_')
        if label in balances:
            raise ValueError('Multiple wallets for the same currency; total is ambiguous')
        balances[label] = int(ledger.funds.amount)
    return dict(source='authenticated_ledger_service', own_character_verified=True,
                character_key=hashlib.sha256(client.subject.encode()).hexdigest(), read_at=time.time(), balances=balances)


def own_reputation(client):
    started = time.time()
    q = client.message('sc.external.services.reputation.v1.QueryReputationsRequest')
    q.query.pagination.first = 100
    prop = q.query.filter.property_filter
    prop.property = 'subject'; prop.operator = 1; prop.value = client.subject
    records = []; cursors = set()
    for _ in range(10):
        response = client.read('reputation', 'ReputationService', 'QueryReputations', q)
        for v in response.results:
            if v.reputation.subject != client.subject: raise ValueError('Reputation subject mismatch')
            r = v.reputation
            records.append(dict(entity=r.entity, scope=r.scope, score=r.score, updated_at=r.updated_at,
                                last_drifted_at=r.last_drifted_at, standing_id=r.standings_id, version=v.version,
                                standing=dict(name=v.standing.name, minimum=getattr(v.standing, 'min'), gated=v.standing.gated)))
        if not response.page_info.has_next_page: break
        cursor = response.page_info.end_cursor
        if not cursor or cursor in cursors: raise ValueError('Invalid reputation pagination')
        cursors.add(cursor); q.query.pagination.after = cursor
    else: raise ValueError('Reputation pagination limit')
    if not records: raise ValueError('No reputation records returned')
    return dict(schema=1, source='authenticated_reputation_service', read_at=time.time(), request_started_at=started,
                character_key=hashlib.sha256(client.subject.encode()).hexdigest(),
                own_character_verified=True, complete=True, records=records)


def load_blueprint_guid_map():
    """Map CraftingBlueprintRecord UUIDs (lowercase) -> item display names."""
    mapping = {}
    catalog_path = ROOT / 'data' / 'local_game_catalog.json'
    if catalog_path.exists():
        try:
            data = json.loads(catalog_path.read_text(encoding='utf-8'))
            for bp in data.get('blueprints', []):
                nid = str(bp.get('native_id') or '').strip().lower()
                name = str(bp.get('name') or '').strip()
                if nid and name:
                    mapping[nid] = name
        except (OSError, ValueError, TypeError):
            pass
    try:
        from game_records import GameRecords
        from installation import reference_paths
        paths = reference_paths()
        bp_root = paths['records'] / 'libs/foundry/records/crafting/blueprints'
        if bp_root.exists() and paths['localization'].exists():
            store = GameRecords(paths['records'], paths['localization'])
            for path in bp_root.rglob('*.json'):
                try:
                    raw = store.read(path)
                    guid = str(raw.get('_RecordId_') or '').strip().lower()
                    if not guid or guid in mapping:
                        continue
                    creation = (raw.get('_RecordValue_') or {}).get('blueprint', {}).get('processSpecificData', {})
                    if creation.get('_Type_') == 'CraftingProcess_Creation':
                        name = store.item(creation['entityClass']).get('name', '').strip()
                        if name:
                            mapping[guid] = name
                except Exception:
                    continue
    except Exception:
        pass
    return mapping


def own_blueprints(client, guid_names=None):
    """Read the signed-in character's owned blueprint library from CIG services."""
    guid_names = guid_names or {}
    q = client.message('sc.external.services.blueprint_library.v1.QueryBlueprintEntriesRequest')
    q.query.pagination.first = 100
    entries, cursors = [], set()
    for _ in range(50):
        response = client.read('blueprint_library', 'BlueprintLibraryService', 'QueryBlueprintEntries', q)
        for item in response.results:
            bid = str(getattr(item, 'blueprint_id', '') or '').strip().lower()
            if not bid:
                continue
            entries.append(dict(
                id=bid,
                name=guid_names.get(bid, ''),
                tier=int(getattr(item, 'tier', 0) or 0),
                remaining_uses=int(getattr(item, 'remaining_uses', -1)),
                source=int(getattr(item, 'source', 0) or 0),
            ))
        if not response.page_info.has_next_page:
            break
        cursor = response.page_info.end_cursor
        if not cursor or cursor in cursors:
            raise ValueError('Invalid blueprint pagination')
        cursors.add(cursor)
        q.query.pagination.after = cursor
    else:
        raise ValueError('Blueprint pagination limit')
    names = sorted({e['name'] for e in entries if e.get('name')})
    return dict(
        schema=1,
        source='authenticated_blueprint_library_service',
        read_at=time.time(),
        character_key=hashlib.sha256(client.subject.encode()).hexdigest(),
        own_character_verified=True,
        count=len(entries),
        resolved_count=sum(1 for e in entries if e.get('name')),
        names=names,
        entries=entries,
    )

class Questing:
    def __init__(self, directory, log):
        self.directory = Path(directory); self.log = Path(log)
        self.offset = 0; self.stamp = None; self.pending = b''
        self.journal = {}; self.selected = ''; self.service = []; self.read_at = 0
        self.error = ''; self.next_poll = 0; self.future = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='questing-read')
        try:
            from reputation_ranks import load_reputation_catalog
            fallback = load_reputation_catalog()
        except Exception:
            fallback = {'factions_by_geid': {}, 'scopes': {}}
        self.catalog = {}; self.catalog_by_title = {}
        self.balance_names = dict(fallback.get('factions_by_geid') or {})
        self.scopes = dict(fallback.get('scopes') or {})
        self.blueprint_guid_names = None
        self._last_blueprints = None
        self.label_stamp=None;self.label_retry_at=0
        self.game_running=False

    def sync_names(self,now):
        from feature_modules import enabled
        if not enabled('synthstrings'):return
        from installation import reference_paths
        if now<self.label_retry_at:return
        try:
            channel=reference_paths()['game']
            from game_text_lifecycle import enabled
            if not enabled(channel,self.directory):return
            ini=channel/'Data/Localization/english/global.ini'
            snapshot=self.directory/'reputation_snapshot.json'
            stamp=(ini.stat().st_mtime_ns,snapshot.stat().st_mtime_ns)
            if stamp==self.label_stamp:return
            self.label_retry_at=now+2
            from tools.sync_reputation_names import sync
            from app_lifecycle import game_process_ids
            previous={}
            try:previous=read_shared_json(self.directory/'reputation_labels_status.json')
            except (OSError,ValueError):pass
            result=sync(True)
            changed=result['changed']
            written=now if changed else previous.get('labels_written_at',now)
            pids=sorted(game_process_ids()) if changed else previous.get('written_game_pids',sorted(game_process_ids()))
            publish_json(self.directory/'reputation_labels_status.json',dict(at=now,ok=True,
                labels_written_at=written,written_game_pids=pids,**result))
            self.label_stamp=(ini.stat().st_mtime_ns,snapshot.stat().st_mtime_ns)
        except Exception as exc:
            self.label_retry_at=now+3
            help=('Windows blocked game-text updates. Open More → Setup & reputation, then choose Allow game-text access.'
                  if isinstance(exc,PermissionError) else 'Waiting for your signed-in character and a fresh reputation response. If this persists, open More → Setup & reputation and choose Repair setup.')
            publish_json(self.directory/'reputation_labels_status.json',dict(at=now,ok=False,help=help,error=str(exc)))

    def load_catalog(self):
        from game_records import GameRecords, walk_nodes
        from installation import reference_paths
        paths=reference_paths()
        audit=json.loads(paths['audit'].read_text(encoding='utf-8'))
        manifest=json.loads((paths['game']/'build_manifest.id').read_text())
        if manifest['Data']['BuildId'] != audit['build']['BuildId']:
            raise ValueError('Game build changed; reward catalog requires extraction')
        store = GameRecords(paths['records'],paths['localization'])
        catalog={};catalog_by_title={}
        balance_names=dict(self.balance_names)
        scopes=dict(self.scopes)
        for s in audit['scopes']:
            if s.get('name'):
                merged=dict(scopes.get(s['name']) or {}, **s)
                if not (merged.get('display_name') or '').strip():
                    from reputation_ranks import humanize_scope_name
                    merged['display_name']=humanize_scope_name(s['name'])
                scopes[s['name']]=merged
        for p in (store.root/'libs/foundry/records/factions/factionreputation').rglob('*.json'):
            v = store.read(p)['_RecordValue_']
            if v.get('GEID'):
                txt = store.text(v.get('displayName'))
                if txt and not txt.startswith('@'):
                    balance_names[str(v['GEID'])] = txt
        for m in audit['missions']:
            v = store.read(store.root/m['source'])['_RecordValue_']
            # Keep outcome identity explicit until its enum mapping is validated.
            candidates = [o for o in m['outcomes'] if any(isinstance(r['configured_amount'], (int,float)) and r['configured_amount'] > 0 for r in o['rewards'])]
            rewards = candidates[0]['rewards'] if len(candidates) == 1 else []
            row = dict(title=m['title'], payout=(v.get('missionReward') or {}).get('reward'), rewards=rewards)
            catalog[m['id'].lower()] = row
            catalog_by_title.setdefault(m['title'].strip().casefold(), []).append(row)
        # Current career missions are embedded contracts, not MissionBrokerEntry
        # records. Their IDs are the contractDefinitionId emitted by Game.log.
        career_root=paths['career']
        for path in (career_root/'libs/foundry/records/contracts/contractgenerator').rglob('*.json'):
            record=json.loads(path.read_text(encoding='utf-8'))
            for contract in walk_nodes(record):
                if contract.get('_Type_')!='CareerContract' or not contract.get('id'):continue
                strings=(contract.get('paramOverrides') or {}).get('stringParamOverrides',[])
                key=next((v.get('value') for v in strings if v.get('param')=='Title'),None)
                rewards=[];extras=[]
                for result in (contract.get('contractResults') or {}).get('contractResults',[]):
                    flags=result.get('missionResults',[])
                    # The preserved native contract generator uses completion
                    # slot 0. Base definitions remain estimates, never balances.
                    if not flags or flags[0] is not True:continue
                    if result.get('_Type_')=='ContractResult_LegacyReputation':
                        params=result.get('contractResultReputationAmounts') or {}
                        try:
                            faction=store.value(params['factionReputation'])
                            scope=store.value(params['reputationScope'])
                            reward=store.value(params['reward'])
                            amount=reward.get('reputationAmount')
                            if isinstance(amount,(int,float)):
                                rewards.append(dict(faction=store.text(faction.get('displayName')),scope=scope.get('scopeName',''),configured_amount=amount))
                        except (KeyError,ValueError,OSError):pass
                    if result.get('_Type_')=='BlueprintRewards':extras.append('Blueprint pool reward')
                    if result.get('_Type_')=='ContractResult_Item':
                        extras.append(str(result.get('amount','?'))+' item reward'+(' · owner only' if result.get('awardOnlyToMissionOwner') else ''))
                row=dict(title=store.text(key) or contract.get('debugName',''),payout=None,rewards=rewards,extras=extras)
                catalog[contract['id'].lower()]=row
                if row['title']:catalog_by_title.setdefault(row['title'].strip().casefold(),[]).append(row)

        self.catalog=catalog;self.catalog_by_title=catalog_by_title
        self.balance_names=balance_names;self.scopes=scopes

    def poll_log(self):
        try:
            st = self.log.stat()
            identity = (st.st_dev, st.st_ino)
            if identity != self.stamp or st.st_size < self.offset:
                self.offset = 0; self.pending = b''; self.journal = {}; self.selected = ''; self.stamp = identity
            with self.log.open('rb') as f:
                f.seek(self.offset); raw = f.read(2*1024*1024); self.offset = f.tell()
            parts = (self.pending + raw).split(b'\n'); self.pending = parts.pop()
            if len(self.pending)>65536: self.pending=b''
            changed = False
            for raw in parts:
                event = mission_event(raw.decode('utf-8',errors='replace'))
                if event:
                    old = self.journal.get(event['id'], {})
                    merged=dict(old, **event)
                    if old != merged:
                        stamp=re.match(r'<(\d{4}-[^>]+)>',raw.decode('utf-8',errors='replace'))
                        if stamp:merged['event_timestamp']=stamp[1]
                        if stamp and event.get('status')=='Accepted':
                            from session_overview import stamp as log_stamp
                            merged['accepted_log_at']=old.get('accepted_log_at') or log_stamp(stamp[1])
                        self.journal[event['id']] = merged
                        if event.get('status')=='Accepted': self.selected=event['id']
                        changed=True
            if changed:
                self.next_poll = min(self.next_poll, time.time()+2)
                publish_json(self.directory/'questing_journal.json', dict(schema=1, missions=list(self.journal.values())))
        except OSError: pass

    def query(self):
        from game_account import OwnAccount
        client=OwnAccount()
        try:
            # Each account RPC is independently optional. Patch 5.0 can deny
            # one or all external services; local Game.log mission history and
            # extracted catalogs must still publish instead of being discarded
            # because a live account endpoint failed.
            errors=[]
            try:
                snapshot=own_reputation(client)
            except Exception as exc:
                snapshot=dict(schema=1,source='authenticated_reputation_service',read_at=time.time(),
                              character_key=hashlib.sha256(client.subject.encode()).hexdigest(),
                              own_character_verified=False,complete=False,records=[],
                              reputation_error='Reputation read unavailable ('+type(exc).__name__+')')
                errors.append(snapshot['reputation_error'])
            for rec in snapshot.get('records') or []:
                ent = str(rec.get('entity') or '')
                geid = ent.rsplit(':', 1)[-1] if ':' in ent else ent
                if geid in self.balance_names and not rec.get('faction_name'):
                    rec['faction_name'] = self.balance_names[geid]
                scope_info = self.scopes.get(rec.get('scope') or '')
                if isinstance(scope_info, dict) and scope_info.get('display_name') and not rec.get('scope_display'):
                    rec['scope_display'] = scope_info['display_name']
            if not self.catalog:
                try:self.load_catalog()
                except Exception as exc:errors.append('Reward catalog unavailable ('+type(exc).__name__+')')
            try: missions = own_missions(client)
            except Exception as exc:
                missions=[];errors.append('Mission read unavailable ('+type(exc).__name__+')')
            snapshot['mission_read_at'] = time.time()
            snapshot['mission_error'] = '; '.join(errors)
            try: snapshot['wallet'] = own_wallet(client)
            except Exception as exc:
                snapshot['wallet_error'] = 'Wallet read unavailable ('+type(exc).__name__+')'
                errors.append(snapshot['wallet_error'])
            try:
                if self.blueprint_guid_names is None:
                    self.blueprint_guid_names = load_blueprint_guid_map()
                self._last_blueprints = own_blueprints(client, self.blueprint_guid_names)
            except Exception as exc:
                self._last_blueprints = None
                snapshot['blueprint_error'] = 'Blueprint library read unavailable ('+type(exc).__name__+')'
                errors.append(snapshot['blueprint_error'])
            return missions, snapshot, '; '.join(errors)
        finally: client.close()

    def tick(self, enabled, game_running=True, now=None):
        now=time.time() if now is None else now
        if game_running and not self.game_running:self.next_poll=0
        self.game_running=game_running
        if game_running: self.poll_log()
        if self.future and self.future.done():
            try:
                self.service, snapshot, mission_error = self.future.result()
                if not snapshot.get('reputation_error') and not publish_json(self.directory/'reputation_snapshot.json', snapshot):
                    raise OSError('Could not publish refreshed reputation')
                if isinstance(self._last_blueprints, dict):
                    publish_json(self.directory/'blueprint_library_snapshot.json', self._last_blueprints)
                self.read_at = snapshot['read_at']; self.error=mission_error
                publish_json(self.directory/'mission_service_snapshot.json', dict(
                    character_key=snapshot.get('character_key'), read_at=snapshot.get('mission_read_at', self.read_at),
                    own_character_verified=snapshot.get('own_character_verified', False),
                    missions=self.service, mission_error=snapshot.get('mission_error', ''),
                    wallet=snapshot.get('wallet'), wallet_error=snapshot.get('wallet_error', '')))
            except Exception as exc:
                # Never publish RPC details, credentials or request metadata.
                self.error = 'Account read unavailable ('+type(exc).__name__+')'
            self.future = None
        if enabled and game_running and not self.future and now >= self.next_poll:
            self.future=self.pool.submit(self.query);self.next_poll=now+30
        # A final in-flight response can arrive just after the game exits.
        # Write it before the next launch rather than waiting for login again.
        if enabled:self.sync_names(now)
        active = [dict(m, **self.journal.get(m['id'],{})) for m in self.service
                  if m['state'] in (1,2,3) and self.journal.get(m['id'],{}).get('status','Accepted')=='Accepted'] if 0<=now-self.read_at<65 else []
        known={m['id'] for m in active}
        active.extend(m for m in self.journal.values() if m.get('status')=='Accepted' and m['id'] not in known)
        if not game_running: active=[]
        selected = next((m for m in active if m['id']==self.selected), active[-1] if active else {})
        self.selected=selected.get('id','')
        definition = self.catalog.get(selected.get('definition_id','').lower(),{})
        title = selected.get('title') or definition.get('title') or ('Contract '+selected['id'][:8] if selected else 'No active contract observed')
        plain = re.sub(r'\s*\[\d+ Rep\].*$', '', title).strip()
        if not definition:
            matches=self.catalog_by_title.get(plain.casefold(),[])
            if len(matches)==1: definition=matches[0]
        lines=[]
        if not selected:
            lines=['Accept a contract in game to begin.', 'Account checks run every 30s in Missions.']
            ended=[m for m in self.journal.values() if m.get('status') not in (None,'Accepted')]
            if ended: lines.append('Last contract: '+ended[-1]['status'])
        else:
            if selected.get('objective'):lines.append('Objective: '+selected['objective'])
            amount=definition.get('payout')
            lines.append(f'Configured payout: {amount:,} aUEC' if isinstance(amount,(int,float)) else 'Payout: not exposed by current source')
            participants=selected.get('participants')
            lines.append(f'Mission participants: {participants}' if participants else 'Mission participants: unknown')
            if participants and participants>1 and isinstance(amount,(int,float)):
                lines.append(f'Equal-split scenario: {amount/participants:,.0f} aUEC each')
            for reward in definition.get('rewards',[])[:3]:
                if isinstance(reward['configured_amount'], (int,float)) and reward['configured_amount']>0:
                    label=self.scopes.get(reward['scope'],{}).get('display_name') or reward['scope']
                    lines.append(f"{reward['faction']} / {label}: +{reward['configured_amount']:,} base rep")
                    if participants and participants>1: lines.append(f"Equal-split scenario: +{reward['configured_amount']/participants:,.1f} rep each")
            if not definition.get('rewards'): lines.append('Reputation reward: not yet resolved')
            for extra in dict.fromkeys(definition.get('extras',[])):lines.append(extra)
        try: snapshot=read_shared_json(self.directory/'reputation_snapshot.json',limit=1024*1024) or {}
        except (OSError,ValueError): snapshot={}
        verified=snapshot.get('complete') and snapshot.get('own_character_verified') and 0<=now-self.read_at<65 and snapshot.get('read_at')==self.read_at
        balances=[]
        if verified:
            for r in snapshot.get('records',[]):
                name=self.balance_names.get(r['entity'].rsplit(':',1)[-1],'')
                if name and (name.casefold() in plain.casefold() or any(v.get('faction')==name and v.get('scope')==r['scope'] for v in definition.get('rewards',[]))):
                    scope=self.scopes.get(r['scope'],{})
                    above=sorted(s['minimum'] for s in scope.get('standings',[]) if s['minimum']>r['score'])
                    label=scope.get('display_name') or r['scope']
                    balances.append(f"{name} / {label}: {r['score']:,}"+(f" / {above[0]:,}" if above else '')+' verified')
        # Current points are the most useful number; don't truncate them behind
        # additional item rewards or split scenarios.
        lines=balances[:2]+lines
        # These are observations, not the HUD tracking target. Keep instance IDs
        # distinct even when multiple accepts use the same definition.
        observations = [{k: m.get(k) or '' for k in ('id', 'definition_id', 'title', 'objective')}
                        for m in active[-100:]]
        return dict(title=title, lines=lines[:8], count=len(active), observations=observations,
                    source='Selected contract · not game tracking',
                    footer=self.error or (f'Balances verified {max(0,int(now-self.read_at))}s ago' if verified else 'Balance refresh pending'),
                    warning='Configured rewards / split scenarios are estimates.', selected_id=selected.get('id',''), active_ids=[m['id'] for m in active])

    def next_contract(self):
        ids=self.tick(False).get('active_ids',[])
        if ids: self.selected=ids[(ids.index(self.selected)+1)%len(ids)] if self.selected in ids else ids[0]

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
