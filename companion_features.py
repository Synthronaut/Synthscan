"""Buyer watches, player tags and bounded background social operations."""
from concurrent.futures import ThreadPoolExecutor
import json
from html import unescape as html_unescape
import logging
import math
from pathlib import Path
import random
import re
from threading import Event
import time
import uuid
from urllib.parse import quote

from telemetry_ipc import read_shared_json,publish_json
from party_invites import InviteHistory,PartyInviteQueue,validate_batch_size,MAX_BATCH_REQUESTS
from player_services import SOCIAL_SERVICES_ENABLED

MARKET_INTERVAL=1800
ROSTER_INTERVAL=30
UEX_NOTIFY_INTERVAL=60
HANDLE_TAG_PREFIX='handle:'
TAG_PRESETS=('Org','Enemy Org','Friend','Friendly','Aggressive','Trader','Org Affiliate','Crew','Buyer','Avoid')


def tag_labels(value):
    if not isinstance(value,str) or len(value)>240:raise ValueError('Enter up to eight short tags, separated by commas.')
    labels=[];seen=set();canonical={v.casefold():v for v in TAG_PRESETS}
    for part in value.split(','):
        label=' '.join(part.split())
        if not label:continue
        if len(label)>32:raise ValueError('Each tag can contain up to 32 characters.')
        label=canonical.get(label.casefold(),label)
        if label.casefold() not in seen:labels.append(label);seen.add(label.casefold())
    if len(labels)>8:raise ValueError('Use at most eight tags per player.')
    return labels


def is_org(tag):
    return any(label.casefold() in ('org','org affiliate') for label in tag_labels(tag.get('label','')))


def load(path,default):
    try:return read_shared_json(path,limit=8*1024*1024)
    except FileNotFoundError:return default


def fetch_rsi_org_members(symbol,max_members=1000):
    import urllib.request
    import re
    symbol=str(symbol).strip().upper()
    if not symbol:return dict(symbol=symbol,handles=[],total_rows=0,error='Enter an RSI Org symbol.')
    url='https://robertsspaceindustries.com/api/orgs/getOrgMembers'
    headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36','Content-Type':'application/json','Accept':'application/json, text/javascript, */*; q=0.01'}
    handles=[];seen=set();page=1;total_rows=0;pagesize=32
    while len(handles)<max_members:
        payload=json.dumps({'symbol':symbol,'search':'','pagesize':pagesize,'page':page}).encode('utf-8')
        req=urllib.request.Request(url,data=payload,headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=12) as resp:data=json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            if not handles:return dict(symbol=symbol,handles=[],total_rows=0,error=f'RSI request failed: {e}')
            break
        data_obj=data.get('data') or {}
        total_rows=data_obj.get('totalrows') or total_rows
        html=data_obj.get('html','')
        if not html:break
        items=html.split('class="member-item')
        if len(items)<=1:break
        page_added=0
        for item in items[1:]:
            if 'org-visibility-R' in item:continue
            nick_match=re.search(r'class="[^"]*nick[^"]*">([^<]+)<',item)
            if nick_match:
                handle=nick_match.group(1).strip()
                if handle and handle.casefold() not in seen:
                    seen.add(handle.casefold());handles.append(handle);page_added+=1
        if page_added==0 or len(handles)>=total_rows or page*pagesize>=total_rows:break
        page+=1
        time.sleep(0.12)
    return dict(symbol=symbol,handles=handles,total_rows=total_rows,error='' if handles else f'No public members found for {symbol}.')


def fetch_rsi_citizen_main_org(handle,timeout=3):
    """Read the public main-org section of an RSI citizen dossier."""
    import urllib.request
    handle=str(handle or '').strip()
    if not handle:return dict(status='missing')
    url='https://robertsspaceindustries.com/en/citizens/'+quote(handle,safe='')
    request=urllib.request.Request(url,headers={'User-Agent':'SynthScan/1.0 (Star Citizen companion)','Accept':'text/html'})
    try:
        with urllib.request.urlopen(request,timeout=timeout) as response:
            if response.status!=200:return dict(status='unavailable')
            page=response.read(2*1024*1024).decode('utf-8','replace')
    except Exception:
        return dict(status='unavailable')
    opening=re.search(r'<div\b[^>]*class=["\'][^"\']*\bmain-org\b[^"\']*["\'][^>]*>',page,re.I)
    if not opening:return dict(status='hidden')
    start=opening.start();depth=0;end=None
    for match in re.finditer(r'<div\b[^>]*>|</div\s*>',page[start:],re.I):
        if match.group(0).lower().startswith('</div'):
            depth-=1
            if depth==0:
                end=start+match.end();break
        else:depth+=1
    if end is None:return dict(status='unavailable')
    block=page[start:end]
    visibility=re.search(r'\bvisibility-([VRH])\b',opening.group(0),re.I)
    if visibility and visibility.group(1).upper()=='R':return dict(status='redacted')
    if visibility and visibility.group(1).upper()=='H':return dict(status='hidden')
    sid_match=re.search(r'href=["\']/orgs/([A-Za-z0-9_-]{1,20})["\']',block,re.I)
    if not sid_match:return dict(status='none')
    sid=sid_match.group(1).upper()
    name_matches=re.findall(r'<a\b[^>]*href=["\']/orgs/'+re.escape(sid)+r'["\'][^>]*>(.*?)</a>',block,re.I|re.S)
    name=html_unescape(re.sub(r'<[^>]*>',' ',next((value for value in name_matches if re.sub(r'<[^>]*>','',value).strip()),'')))
    name=' '.join(name.split())
    return dict(status='found',name=name or sid,sid=sid)


class PresenceChanges:
    def __init__(self):self.reset()
    def reset(self):self.members=None;self.absent={};self.at=0
    def observe(self,rows,now):
        current={r['id'] for r in rows}
        if self.members is None or not 0<=now-self.at<=120:
            self.members=current;self.absent={};self.at=now;return set()
        arrivals=current-self.members
        for identifier in self.members-current:self.absent[identifier]=self.absent.get(identifier,0)+1
        for identifier in current:self.absent.pop(identifier,None)
        self.members|=current
        self.members-={identifier for identifier,count in self.absent.items() if count>=2}
        self.at=now
        return arrivals


def _is_npc_actor(name):
    s=str(name or '').strip()
    if not s or s.lower()=='none':return True
    if s.startswith(('PU_','AI_','NPC_','AIModule_','Kopion_','QuasiGrazer_','Marok_')):return True
    return '_AI_' in s or '_PU_AI' in s or 'NineTails' in s or 'Xenothreat' in s


def _clean_actor_label(name):
    s=str(name or '').strip()
    if not s or s.lower()=='none':return 'Unknown'
    if not _is_npc_actor(s):return s
    cleaned=re.sub(r'_\d{6,}$','',s)
    for pref in ('PU_Human-','PU_Pilots-','PU_','AIModule_','NPC_','AI_'):
        if cleaned.startswith(pref):cleaned=cleaned[len(pref):]
    cleaned=cleaned.replace('_',' ').replace('-',' · ').strip()
    return f"{cleaned} (NPC)" if cleaned else "NPC"


def _clean_weapon_label(weapon):
    s=str(weapon or '').strip()
    if not s or s.lower() in ('none','unknown'):return ''
    s=re.sub(r'_\d{6,}$','',s)
    return s.replace('_',' ').strip()


def _is_ordnance_flag(reason,flags):
    if str(reason or '')!='Combat':return False
    f=str(flags or '').strip()
    if f=='2022':return True
    if f.isdigit():
        val=int(f)
        return (val & 0x4)!=0 and (val & 0x800)==0
    return False


def _weapon_kind(weapon,weapon_class='',damage_type=''):
    combined=f"{weapon or ''} {weapon_class or ''}".lower()
    dtype=str(damage_type or '').lower()
    if 'torpedo' in combined or re.search(r'(^|[_\s])torp([_\s]|$)',combined):return 'torpedo'
    if re.search(r'\b(bmbl|bomb|moab|colossus|thunderball)\b',combined) or any(k in combined for k in ('bmbl_','_bomb_','colossus','thunderball','moab')):return 'bomb'
    if any(k in combined for k in ('missile','ordnance','grenade','launcher','railgun','s10','s9','s5','s3')):return 'ordnance'
    if dtype in ('explosion','splash'):return 'explosive'
    return ''


def _is_bomb_weapon(weapon,weapon_class='',damage_type=''):
    return bool(_weapon_kind(weapon,weapon_class,damage_type))


def _reason_label(reason):
    reason=str(reason or '').strip()
    labels={'Combat':'Combat','SelfDestruct':'Self-destruct','Collision':'Collision','Impact':'Impact','Environment':'Environmental damage'}
    return labels.get(reason,reason.replace('_',' ') if reason else 'Cause unknown')


class CombatLogWatch:
    """Watches Star Citizen Game.log for <Vehicle Destroyed> (including flags [2022] bomb/ordnance kills) and CActor::Kill events."""
    RE_LOGIN=re.compile(r"<AccountLoginCharacterStatus_Character>.*?geid\s+(\d+)\s+-\s+accountId\s+\d+\s+-\s+name\s+([^\s-]+)")
    RE_CARRIAGE=re.compile(r"Player\s+([A-Za-z0-9_-]{2,64})\[(\d{6,24})\]")
    RE_CHILD=re.compile(r"child id = (\d{6,24}) name = ([A-Za-z0-9_-]{2,64})")
    RE_VEHICLE_DESTROYED=re.compile(
        r"^(?:<([^>]+)>\s+)?.*?<Vehicle Destroyed>\s+Vehicle\s+'([^']+)'\s+\[(\d+)\]\s+class\s+'([^']+)'\s+\(owner player\s+\[(\d+)\],\s+driver\s+\[(\d+)\]\)\s+destroyed:\s+reason\s+\[([^\]]+)\](?:.*?flags\s+\[(\d+)\])?.*?killer\s+'([^']+)'\s+\[(\d+)\]"
    )
    RE_ACTOR_KILL=re.compile(
        r"^(?:<([^>]+)>\s+)?.*?(?:<Actor Death>\s+)?CActor::Kill:\s+'([^']+)'\s+\[(\d+)\](?:\s+in zone\s+'([^']+)')?\s+killed by\s+'([^']+)'\s+\[(\d+)\](?:\s+using\s+'([^']+)'(?:\s+\[Class\s+([^\]]+)\])?)?(?:\s+with damage type\s+'([^']+)')?"
    )

    def __init__(self,log_path=None,auto_discover=False):
        self.log_path=Path(log_path) if log_path else None
        self.auto_discover=bool(auto_discover)
        self.attached_path=None
        self.inode=None
        self.offset=0
        self.player_id=''
        self.player_handle=''
        self.handles_by_geid={}
        self.seen_events=set()

    def sync_self(self,player_id='',player_handle=''):
        pid=str(player_id or '').strip()
        if pid.startswith('urn:sc:global:player:geid:'):
            pid=pid[len('urn:sc:global:player:geid:'):]
        handle=str(player_handle or '').strip()
        if pid and pid!='0':self.player_id=pid
        if handle:self.player_handle=handle
        if self.player_id and self.player_handle:
            self.handles_by_geid[self.player_id]=self.player_handle

    def resolve_log_path(self,override_path=None):
        if override_path:return Path(override_path)
        if self.log_path:return self.log_path
        if self.auto_discover:
            try:
                from flight_tracker import find_default_log_path
                return find_default_log_path()
            except ImportError:
                pass
            try:
                from installation import game_directory
                gdir=game_directory(True)
                if gdir:return Path(gdir)/'Game.log'
            except Exception:
                return None
        return None

    def poll(self,override_path=None):
        target=self.resolve_log_path(override_path)
        if not target or not target.exists():return []
        try:
            st=target.stat()
        except OSError:
            return []
        inode=(st.st_ino,st.st_dev)
        is_initial=(self.attached_path!=target or self.inode!=inode or st.st_size<self.offset)
        if is_initial:
            self.attached_path=target
            self.inode=inode
            self.offset=0
        if st.st_size==self.offset:
            return []
        try:
            with open(target,'r',encoding='utf-8',errors='ignore') as f:
                f.seek(self.offset)
                lines=f.readlines()
                self.offset=f.tell()
        except OSError:
            return []
        return self.parse_lines(lines,emit=not is_initial)

    def parse_lines(self,lines,emit=True):
        events=[]
        for raw in lines or ():
            line=str(raw or '').strip()
            if not line:continue
            if '<AccountLoginCharacterStatus_Character>' in line:
                m=self.RE_LOGIN.search(line)
                if m:
                    self.player_id=m.group(1)
                    self.player_handle=m.group(2)
                    self.handles_by_geid[self.player_id]=self.player_handle
                continue
            if 'Player ' in line and '[' in line:
                m=self.RE_CARRIAGE.search(line)
                if m and not _is_npc_actor(m.group(1)):
                    self.handles_by_geid[m.group(2)]=m.group(1)
            if 'child id = ' in line:
                m=self.RE_CHILD.search(line)
                if m and not _is_npc_actor(m.group(2)):
                    self.handles_by_geid[m.group(1)]=m.group(2)
            if '<Vehicle Destroyed>' in line:
                m=self.RE_VEHICLE_DESTROYED.search(line)
                if m:
                    ts_raw,veh_name,veh_id,ship_class,owner_id,driver_id,reason,flags,killer_name,killer_id=m.groups()
                    flags=flags or ''
                    if killer_id!='0' and not _is_npc_actor(killer_name):
                        self.handles_by_geid[killer_id]=killer_name
                    dedupe=f"vd:{ts_raw or ''}:{veh_id}:{reason}:{killer_id}"
                    if dedupe in self.seen_events:continue
                    self.seen_events.add(dedupe)
                    if emit:
                        events.append(dict(
                            type='vehicle_destroyed',
                            ts=ts_raw or '',
                            veh_name=veh_name,
                            veh_id=veh_id,
                            ship_class=ship_class,
                            owner_id=owner_id,
                            driver_id=driver_id,
                            reason=reason,
                            flags=flags,
                            killer_name=killer_name,
                            killer_id=killer_id,
                        ))
                continue
            if 'CActor::Kill:' in line:
                m=self.RE_ACTOR_KILL.search(line)
                if m:
                    ts_raw,victim_name,victim_id,zone,killer_name,killer_id,weapon,weapon_class,damage_type=m.groups()
                    if victim_id!='0' and not _is_npc_actor(victim_name):
                        self.handles_by_geid[victim_id]=victim_name
                    if killer_id!='0' and not _is_npc_actor(killer_name):
                        self.handles_by_geid[killer_id]=killer_name
                    dedupe=f"ak:{ts_raw or ''}:{victim_id}:{killer_id}:{weapon or ''}"
                    if dedupe in self.seen_events:continue
                    self.seen_events.add(dedupe)
                    if emit:
                        events.append(dict(
                            type='actor_kill',
                            ts=ts_raw or '',
                            victim_name=victim_name,
                            victim_id=victim_id,
                            zone=zone or '',
                            killer_name=killer_name,
                            killer_id=killer_id,
                            weapon=weapon or '',
                            weapon_class=weapon_class or '',
                            damage_type=damage_type or '',
                        ))
        if len(self.seen_events)>4000:
            self.seen_events=set(list(self.seen_events)[-2000:])
        return events


class CompanionStore:
    def __init__(self,directory):
        self.path=Path(directory)/'companion_private.json';self.read_only=False
        self.data=dict(schema=1,watches=[],tags={},notifications=[],commands=[],actions=[],org_rosters={},org_handles={},action_log=[],uex_state=dict(initialized=False,seen_notifications=[],negotiations={}))
        try:
            value=load(self.path,None)
            if value is not None:
                if value.get('schema')!=1 or not isinstance(value.get('watches'),list) or not isinstance(value.get('tags'),dict) or not isinstance(value.get('notifications'),list) or not isinstance(value.get('commands'),list):raise ValueError('Invalid saved companion data')
                for watch in value['watches']:
                    if not isinstance(watch,dict) or not all(k in watch for k in ('id','item_id','name','identity','quality','minimum_price','unit','enabled','initialized','seen','matches')) or not isinstance(watch['seen'],list):raise ValueError('Invalid buyer watch')
                for key,tag in value['tags'].items():
                    if not isinstance(tag,dict) or not isinstance(tag.get('handle'),str) or not isinstance(tag.get('label'),str):raise ValueError('Invalid saved player tag')
                actions=value.setdefault('actions',[])
                if not isinstance(actions,list) or len(actions)>4096 or any(not isinstance(p,dict) or not isinstance(p.get('id'),str) or not isinstance(p.get('handle'),str) for p in actions):raise ValueError('Invalid action list')
                value.setdefault('org_rosters',{})
                value.setdefault('org_handles',{})
                if not isinstance(value.get('action_log'),list):value['action_log']=[]
                if not isinstance(value.get('uex_state'),dict):value['uex_state']=dict(initialized=False,seen_notifications=[],negotiations={})
                self.data=value
                self.prune_notifications()
        except (OSError,ValueError,TypeError):self.read_only=True
    def prune_notifications(self,now=None,max_age_sec=86400):
        now=time.time() if now is None else now
        cutoff=now-max_age_sec
        notices=self.data.get('notifications') or []
        kept=[n for n in notices if not (isinstance(n,dict) and n.get('kind')=='player_join' and float(n.get('at') or 0)<cutoff)]
        if len(kept)!=len(notices):
            self.data['notifications']=kept
        return kept
    def save(self):
        if self.read_only or not publish_json(self.path,self.data):raise ValueError('Saved data is unavailable; original records were preserved.')
    def notice(self,kind,title,detail,url='',session_token=None,now=None,category=''):
        now=time.time() if now is None else now
        self.prune_notifications(now)
        event=dict(id=uuid.uuid4().hex,kind=kind,title=title,detail=detail,url=url,category=category,at=now,session_token=session_token)
        self.data['notifications']=(self.data['notifications']+[event])[-100:]
        return event
    def record_action(self,kind,handle,detail,player_id='',outcome='',session_token=None,now=None,dedupe_key=''):
        now=time.time() if now is None else now
        log=self.data.setdefault('action_log',[])
        if dedupe_key and any(entry.get('dedupe_key')==dedupe_key for entry in log):return None
        entry=dict(id=uuid.uuid4().hex,at=now,kind=kind,player_id=player_id,handle=handle,outcome=outcome,detail=detail,session_token=session_token,dedupe_key=dedupe_key)
        self.data['action_log']=(log+[entry])[-300:]
        return entry
    def watch(self,item,quality,price=0,unit=''):
        if type(quality)!=int or not 0<=quality<=1000:raise ValueError('Quality must be a whole number from 0 to 1000; 0 means any.')
        if isinstance(price,bool) or not isinstance(price,(float,int)) or not math.isfinite(price) or price<0:raise ValueError('Enter a valid minimum price.')
        unit=unit.strip()[:30]
        if price and not unit:raise ValueError('Enter the listing unit for your minimum price, such as unit or SCU.')
        if any(w['item_id']==item['id'] and w['quality']==quality and w['minimum_price']==price and w['unit'].casefold()==unit.casefold() for w in self.data['watches']):raise ValueError('That buyer watch is already saved.')
        if len(self.data['watches'])>=25:raise ValueError('Up to 25 buyer watches can be saved.')
        watch=dict(id=uuid.uuid4().hex,item_id=item['id'],name=item['name'],identity=item['identity'],quality=quality,
                   minimum_price=price,unit=unit,enabled=True,initialized=False,seen=[],checked_at=0,due_at=0,matches=[],error='')
        self.data['watches'].append(watch);self.save();return watch
    def market_result(self,identifier,rows,now,limited=False):
        notified=set()
        for watch in self.data['watches']:
            if watch['item_id']!=identifier or not watch['enabled']:continue
            seen=set(watch['seen']);eligible=[row for row in rows if (not watch['quality'] or row['quality']==watch['quality']) and
                (not watch['minimum_price'] or row['price']>=watch['minimum_price'] and row['unit'].casefold()==watch['unit'].casefold())]
            if watch['initialized']:
                for row in eligible:
                    if row['id'] in seen or row['id'] in notified:continue
                    notified.add(row['id'])
                    quality='Q'+str(int(row['quality'])) if row['quality'] is not None else 'quality unspecified'
                    self.notice('buyer_match','BUY REQUEST · '+watch['name'],quality+' · '+f"{row['price']:,.0f} UEC / {row['unit']}"+' · Details in Buyer alerts',row['url'],now=now,category='uex')
            watch.update(initialized=True,seen=list(dict.fromkeys(watch['seen']+[r['id'] for r in rows]))[-5000:],
                         checked_at=now,due_at=now+MARKET_INTERVAL,matches=eligible[:100],error='',limited=limited)
        self.save()
    def uex_activity_result(self,payload,now):
        if not isinstance(payload,dict):return False
        uex_state=self.data.setdefault('uex_state',dict(initialized=False,seen_notifications=[],negotiations={}))
        seen_ids=list(uex_state.get('seen_notifications') or [])
        seen_set=set(seen_ids)
        neg_map=dict(uex_state.get('negotiations') or {})
        initialized=bool(uex_state.get('initialized'))
        notified=False
        covered_hashes=set()
        for item in (payload.get('notifications') or []):
            if not isinstance(item,dict):continue
            nid=str(item.get('id') or '').strip()
            if not nid or nid in seen_set:continue
            seen_set.add(nid);seen_ids.append(nid)
            nhash=str(item.get('hash') or '').strip()
            if nhash:covered_hashes.add(nhash)
            if initialized or (not item.get('is_read') and item.get('date_added',0) and 0<=now-float(item.get('date_added',0))<=900):
                title=str(item.get('title') or 'UEX Notification').strip()
                detail=str(item.get('detail') or 'New notification on UEX Marketplace').strip()
                url=str(item.get('url') or 'https://uexcorp.space/marketplace/').strip()
                self.notice('uex_notice',title,detail,url=url,now=now,category='uex')
                notified=True
        for neg in (payload.get('negotiations') or []):
            if not isinstance(neg,dict):continue
            nhash=str(neg.get('hash') or '').strip()
            if not nhash:continue
            mod=int(float(neg.get('date_modified') or 0))
            prev_mod=int(float(neg_map.get(nhash,0) or 0))
            neg_map[nhash]=max(mod,prev_mod)
            if initialized and (prev_mod==0 or mod>prev_mod) and nhash not in covered_hashes:
                title=str(neg.get('title') or 'UEX Message').strip()
                detail=str(neg.get('detail') or 'New activity on your UEX marketplace negotiation').strip()
                url=str(neg.get('url') or f'https://uexcorp.space/marketplace/negotiate/{nhash}/').strip()
                self.notice('uex_message',title,detail,url=url,now=now,category='uex')
                notified=True
        uex_state['initialized']=True
        uex_state['seen_notifications']=seen_ids[-1000:]
        uex_state['negotiations']=neg_map
        if not self.read_only:self.save()
        return notified


def load_uex_key(directory):
    import os
    path=Path(directory)/'uex_key.dat'
    if not path.exists():return ''
    try:raw=path.read_bytes()
    except OSError:return ''
    if not raw:return ''
    if len(raw)==40 and all(chr(b).isalnum() for b in raw):
        return raw.decode('ascii')
    if os.name=='nt':
        try:
            import ctypes
            from ctypes import wintypes as w
            class DATA_BLOB(ctypes.Structure):
                _fields_=[('cbData',w.DWORD),('pbData',ctypes.POINTER(ctypes.c_char))]
            buf=ctypes.create_string_buffer(raw,len(raw))
            in_blob=DATA_BLOB(len(raw),ctypes.cast(buf,ctypes.POINTER(ctypes.c_char)))
            out_blob=DATA_BLOB()
            crypt32=ctypes.windll.crypt32
            if crypt32.CryptUnprotectData(ctypes.byref(in_blob),None,None,None,None,1,ctypes.byref(out_blob)):
                try:
                    val=ctypes.string_at(out_blob.pbData,out_blob.cbData).decode('utf-8',errors='ignore').strip()
                    if len(val)==40 and val.isalnum():return val
                finally:
                    ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        except Exception:
            pass
    try:
        txt=raw.decode('utf-8',errors='ignore').strip()
        if len(txt)==40 and txt.isalnum():return txt
    except Exception:
        pass
    return ''


def save_uex_key(directory,key):
    import os
    path=Path(directory)/'uex_key.dat'
    key=str(key or '').strip()
    if not key:
        path.unlink(missing_ok=True)
        return ''
    if len(key)!=40 or not key.isalnum():
        raise ValueError('Enter a valid 40-character UEX secret key from uexcorp.space/api/my-apps.')
    raw=key.encode('ascii')
    sealed=raw
    if os.name=='nt':
        try:
            import ctypes
            from ctypes import wintypes as w
            class DATA_BLOB(ctypes.Structure):
                _fields_=[('cbData',w.DWORD),('pbData',ctypes.POINTER(ctypes.c_char))]
            buf=ctypes.create_string_buffer(raw,len(raw))
            in_blob=DATA_BLOB(len(raw),ctypes.cast(buf,ctypes.POINTER(ctypes.c_char)))
            out_blob=DATA_BLOB()
            if ctypes.windll.crypt32.CryptProtectData(ctypes.byref(in_blob),'SynthScan UEX key',None,None,None,1,ctypes.byref(out_blob)):
                try:sealed=ctypes.string_at(out_blob.pbData,out_blob.cbData)
                finally:ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        except Exception:
            sealed=raw
    tmp=path.with_suffix('.dat.new')
    tmp.write_bytes(sealed)
    tmp.replace(path)
    return key


def fetch_uex_user_activity(key):
    import urllib.request
    import re
    key=str(key or '').strip()
    if len(key)!=40 or not key.isalnum():return dict(notifications=[],negotiations=[])
    def _ask(endpoint):
        req=urllib.request.Request(
            'https://api.uexcorp.uk/2.0/'+endpoint,
            headers={'User-Agent':'SynthScan-Companion/1.0','Accept':'application/json','secret-key':key}
        )
        with urllib.request.urlopen(req,timeout=12) as resp:
            if not resp.geturl().startswith('https://api.uexcorp.uk/'):
                raise ValueError('Unexpected UEX redirect')
            raw=resp.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise ValueError('UEX response exceeds limit')
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get('status')!='ok':return []
        rows=data.get('data')
        return rows if isinstance(rows,list) else []
    raw_notifs=[]
    raw_negs=[]
    try:raw_notifs=_ask('user_notifications')
    except Exception:raw_notifs=[]
    try:raw_negs=_ask('marketplace_negotiations')
    except Exception:raw_negs=[]
    path_by_hash={}
    notifications=[]
    for row in raw_notifs:
        if not isinstance(row,dict):continue
        redir=str(row.get('redir') or row.get('url') or '').strip()
        msg=str(row.get('message') or row.get('title') or row.get('text') or row.get('notification') or '').strip()
        sender=str(row.get('sender_username') or row.get('user_username') or row.get('username') or '').strip()
        added=int(float(row.get('date_added') or row.get('date_created') or 0))
        read_at=int(float(row.get('date_read') or row.get('is_read') or 0))
        nid=str(row.get('id') or row.get('id_notification') or f'{redir}|{msg}|{added}').strip()
        if not nid:continue
        url=('https://uexcorp.space'+(redir if redir.startswith('/') else '/'+redir)) if redir and not redir.startswith('http') else (redir or 'https://uexcorp.space/marketplace/')
        nhash=''
        m=re.search(r'/([A-Za-z0-9_-]{6,64})/?$',redir)
        if m:
            nhash=m.group(1)
            path_by_hash[nhash]=url
        title=f'UEX · {sender}' if sender else 'UEX Notification'
        detail=msg or ('New notification on UEX' + (f' from {sender}' if sender else ''))
        notifications.append(dict(id=nid,title=title,detail=detail,url=url,hash=nhash,date_added=added,is_read=bool(read_at>0)))
    negotiations=[]
    for row in raw_negs:
        if not isinstance(row,dict):continue
        nhash=str(row.get('hash') or row.get('id') or '').strip()
        if not nhash:continue
        mod=int(float(row.get('date_modified') or row.get('date_added') or 0))
        item_name=str(row.get('listing_title') or row.get('item_name') or row.get('commodity_name') or row.get('title') or f"Listing #{row.get('id_listing') or ''}").strip()
        peer=str(row.get('client_username') or row.get('advertiser_username') or row.get('user_username') or '').strip()
        last_msg=str(row.get('last_message') or row.get('message') or '').strip()
        url=path_by_hash.get(nhash) or f'https://uexcorp.space/marketplace/negotiate/{nhash}/'
        title=f'UEX Message · {item_name}' if item_name else 'UEX Marketplace Message'
        detail_parts=[p for p in (f'From {peer}' if peer else '',last_msg or 'New message or offer on UEX Marketplace') if p]
        negotiations.append(dict(hash=nhash,date_modified=mod,title=title,detail=' · '.join(detail_parts),url=url))
    return dict(notifications=notifications,negotiations=negotiations)


def fetch_buyers(identifier):
    from finder_market import listings
    from item_directory import uex_json
    return listings(uex_json(f'marketplace_listings?id_item={identifier}&operation=buy'),identifier,'buy',time.time())


class CompanionService:
    def __init__(self,directory,owner,social=None,market=fetch_buyers,pool=None,uex_notify=fetch_uex_user_activity,combat_log_path=None,auto_combat_log=False):
        from player_services import social_job
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True)
        self.owner=owner;self.store=CompanionStore(directory);self.social=social or social_job;self.market=market;self.uex_notify=uex_notify
        self.combat_watch=CombatLogWatch(combat_log_path,auto_discover=auto_combat_log)
        self.rsi_org_cache={}
        self.pool=pool or ThreadPoolExecutor(max_workers=4,thread_name_prefix='companion')
        self.context={};self.session=None;self.roster=[];self.search=[];self.roster_at=0;self.roster_due=0
        self.known_handles={};self._warm_resume=None;self._cold_wait=0;self._load_startup_cache()
        self.roster_error='';self.roster_stale=False;self.action_status='Select a player to tag, add as a friend, or invite.'
        if len(self.store.data['actions'])>MAX_BATCH_REQUESTS and not self.store.read_only:
            self.store.data['actions']=self.store.data['actions'][:MAX_BATCH_REQUESTS];self.store.save()
            self.action_status=f'Action list limited to the first {MAX_BATCH_REQUESTS} saved players. Review the list before sending.'
        self.search_query='';self.search_limited=False;self.gate=PresenceChanges();self.jobs={};self.next_publish=0
        self.relationships={};self.relationships_due=0
        self.known_friends=None;self.known_party=None
        self.pending_friend_out=set();self.pending_party_out=set()
        self.pending_friend_known=False;self.pending_party_known=False
        self.awaiting_friend_response=set();self.awaiting_party_response=set()
        self.batch_results=[];self.invited=set()
        self.invite_queue=None;self.invite_history=InviteHistory(directory)
        self.friend_history=InviteHistory(directory,'friend_request_attempts.json');self.friend_requested=set()
        self.cancel_batch=Event()
        self.started_at=time.time();self.revision=0;self.notice_revision=0;self.market_last_request=0
        self.uex_notify_due=0;self.uex_notify_error=''
        from chat_codec import ChatTranslator
        self.translator=ChatTranslator(self.directory/'chat_translations_cache.json')
        self.chat_active=False;self.chat_auto_translate=True
        self.chat_channels=[];self.chat_messages=[];self.chat_at=0;self.chat_due=0;self.chat_error=''
        from voice_dictation import VoiceDictationService
        self.voice_dictation=VoiceDictationService.get_instance()
        self.voice_dictating=False;self.last_dictated_text=''
        self.party_auto_share=False;self.party_auto_share_due=0.0
        self.party_auto_share_last_at=0.0;self.party_auto_share_status=''
        self.party_auto_share_known_missions=None;self.party_auto_share_party_ids=None
        self.party_auto_share_pending=False
        self.party_auto_share_pending_missions=None;self.party_auto_share_pending_recipients=None
        self.command_dir=self.directory/'companion_commands';self.command_dir.mkdir(exist_ok=True)
    def _load_startup_cache(self):
        prev=load(self.directory/'companion_state.json',None)
        if not isinstance(prev,dict):return
        for key in ('rows','friend_people','party_people','search'):
            for row in (prev.get(key) or ()):
                if isinstance(row,dict) and row.get('id') and row.get('handle'):
                    self.known_handles[str(row['id'])]=str(row['handle'])
        tok=prev.get('session_token');rows=prev.get('rows')
        if tok and isinstance(rows,list) and rows:
            valid=[dict(r) for r in rows if isinstance(r,dict) and r.get('id') and r.get('handle')]
            if valid:
                self._warm_resume=(tok,float(prev.get('roster_at') or 0),valid)
    def changed(self):self.revision+=1;self.next_publish=0
    def _mark_auto_party_share(self,mission_ids=None,party_ids=None):
        if not self.party_auto_share:return
        if not self.party_auto_share_pending:
            self.party_auto_share_pending=True
            self.party_auto_share_pending_missions=None if mission_ids is None else set(mission_ids)
            self.party_auto_share_pending_recipients=None if party_ids is None else set(party_ids)
            return
        if self.party_auto_share_pending_missions is not None and mission_ids is not None:
            self.party_auto_share_pending_missions.update(mission_ids)
        else:self.party_auto_share_pending_missions=None
        if self.party_auto_share_pending_recipients is not None and party_ids is not None:
            self.party_auto_share_pending_recipients.update(party_ids)
        else:self.party_auto_share_pending_recipients=None
    def _queue_auto_party_share(self,now):
        if not self.party_auto_share or not self.session:return False
        party=self.party_ids(now)
        self_id=str(self.relationships.get('self_id','') or '')
        recipients=sorted(uid for uid in party if uid and uid!=self_id)
        if self.party_auto_share_pending_recipients is not None:
            recipients=[uid for uid in recipients if uid in self.party_auto_share_pending_recipients]
        if not recipients:
            self.party_auto_share_status='Watching for a party; contracts will share when members join.'
            return False
        if 'party_share' in self.jobs:
            return False
        missions=self.party_auto_share_pending_missions
        if missions is not None and not missions:
            self.party_auto_share_pending=False
            self.party_auto_share_status='No active contracts to share with your party.'
            return False
        self.jobs['party_share']=(self.pool.submit(self.social,'share_party_contracts',dict(self.context),confirmed=True,mission_ids=missions,party_ids=recipients),dict(self.context))
        self.party_auto_share_pending=False
        self.party_auto_share_pending_missions=None;self.party_auto_share_pending_recipients=None
        self.party_auto_share_status='Checking active contracts to share with your party…'
        return True
    def _sync_combat_identity(self):
        self_id=str(self.relationships.get('self_id','') or '')
        self_handle=''
        for p in self.roster:
            if p.get('is_self') or (self_id and p.get('id')==self_id):
                if not self_id:self_id=str(p.get('id') or '')
                self_handle=str(p.get('handle') or '')
                break
        if self_id or self_handle:
            self.combat_watch.sync_self(self_id,self_handle)
    def _resolve_combat_handle(self,geid,fallback=''):
        g=str(geid or '').strip()
        if g.startswith('urn:sc:global:player:geid:'):
            g=g[len('urn:sc:global:player:geid:'):]
        if not g or g=='0':return fallback
        pref=f'urn:sc:global:player:geid:{g}'
        avail=self.available_people()
        for k in (pref,g):
            row=avail.get(k) or self.store.data['tags'].get(k)
            if row and row.get('handle'):return str(row['handle'])
        if g in self.combat_watch.handles_by_geid:
            return self.combat_watch.handles_by_geid[g]
        return fallback
    def _combat_rsi_org_suffix(self,handle,now):
        key=str(handle or '').strip().casefold()
        if not key:return ''
        cached=self.rsi_org_cache.get(key)
        if not cached or now-cached[0]>=300:
            result=fetch_rsi_citizen_main_org(handle)
            cached=(now,result);self.rsi_org_cache[key]=cached
            if len(self.rsi_org_cache)>500:
                self.rsi_org_cache={k:v for k,v in self.rsi_org_cache.items() if now-v[0]<300}
        result=cached[1]
        if result.get('status')=='found':return f" · [RSI main org: {result['name']} ({result['sid']})]"
        if result.get('status')=='redacted':return ' · [RSI main org: redacted]'
        if result.get('status')=='hidden':return ' · [RSI main org: hidden]'
        if result.get('status')=='none':return ' · [RSI main org: none listed]'
        return ''
    def _combat_tag_suffix(self,geid,handle,now):
        g=str(geid or '').strip()
        if g.startswith('urn:sc:global:player:geid:'):
            g=g[len('urn:sc:global:player:geid:'):]
        pref=f'urn:sc:global:player:geid:{g}' if g and g!='0' else ''
        h_cf=str(handle or '').strip().casefold()
        tags=self.store.data['tags']
        tag_entry=None
        if pref and pref in tags:tag_entry=tags[pref]
        elif g and g in tags:tag_entry=tags[g]
        elif h_cf:
            tag_entry=tags.get(f'{HANDLE_TAG_PREFIX}{h_cf}') or next((v for v in tags.values() if str(v.get('handle','')).strip().casefold()==h_cf),None)
        labels=tag_labels(tag_entry.get('label','')) if tag_entry else []
        friends=self.friend_ids(now)
        if ((pref and pref in friends) or (g and g in friends)) and 'Friend' not in labels:
            labels.append('Friend')
        tag_suffix=f" · [{', '.join(labels)}]" if labels else ''
        org_suffix=self._combat_rsi_org_suffix(handle,now)
        return tag_suffix+org_suffix
    def observe_combat_logs(self,lines,now=None,emit=True):
        now=time.time() if now is None else now
        self._sync_combat_identity()
        raw_events=self.combat_watch.parse_lines(lines,emit=emit)
        if not emit or not raw_events:return []
        return self._emit_combat_notices(raw_events,now)
    def _poll_combat_logs(self,now,override_path=None):
        self._sync_combat_identity()
        raw_events=self.combat_watch.poll(override_path=override_path)
        if not raw_events:return []
        return self._emit_combat_notices(raw_events,now)
    def _emit_combat_notices(self,raw_events,now):
        from flight_tracker import resolve_ship_identity
        own_id=self.combat_watch.player_id
        own_handle=self.combat_watch.player_handle
        emitted=[]
        blast_totals={}
        for ev in raw_events:
            if ev.get('type')=='vehicle_destroyed':
                bkey=(ev['killer_id'],ev['killer_name'].lower(),ev['ts'][:19] if ev.get('ts') else 'batch')
                blast_totals[bkey]=blast_totals.get(bkey,0)+1
        own_losses_by_blast={}
        own_kills_by_blast={}
        for ev in raw_events:
            if ev.get('type')=='vehicle_destroyed':
                is_own_veh=bool(own_id and (ev['owner_id']==own_id or ev['driver_id']==own_id))
                killer_is_self=bool((own_id and ev['killer_id']==own_id) or (own_handle and ev['killer_name'].lower()==own_handle.lower()))
                killer_is_other=bool(ev['killer_name'].lower()!='none' and not killer_is_self)
                bkey=(ev['killer_id'],ev['killer_name'].lower(),ev['ts'][:19] if ev.get('ts') else 'batch')
                if is_own_veh and killer_is_other:
                    own_losses_by_blast.setdefault(bkey,[]).append(ev)
                elif killer_is_self and not is_own_veh:
                    is_bomb=_is_ordnance_flag(ev['reason'],ev['flags'])
                    v_geid=ev['driver_id'] if ev['driver_id']!='0' else ev['owner_id']
                    is_ai=(v_geid=='0') or ('_PU_AI' in ev['ship_class']) or ('_AI_' in ev['ship_class'])
                    if not is_ai or is_bomb:
                        own_kills_by_blast.setdefault(bkey,[]).append(ev)
        for bkey,group in own_losses_by_blast.items():
            first=group[0]
            is_bomb=any(_is_ordnance_flag(e['reason'],e['flags']) for e in group)
            ships=[]
            for e in group:
                sname,_,_=resolve_ship_identity(e['ship_class'])
                ships.append(sname)
            ship_summary=', '.join(ships[:2])+(f' +{len(ships)-2} more' if len(ships)>2 else '')
            killer_display=_clean_actor_label(self._resolve_combat_handle(first['killer_id'],first['killer_name']))
            tag_suffix=self._combat_tag_suffix(first['killer_id'],killer_display,now)
            total_in_blast=blast_totals.get(bkey,len(group))
            other_in_blast=max(0,total_in_blast-len(group))
            if is_bomb:
                title=f'EXPLOSIVE HIT BY: {killer_display}'
                extra_blast=f" (+{other_in_blast} other vehicle{'s' if other_in_blast!=1 else ''} in blast)" if other_in_blast>0 else ''
                detail=f"Destroyed your {ship_summary} · Explosive blast{extra_blast}{tag_suffix}"
                emitted.append(self.store.notice('bomb_kill',title,detail,session_token=self.session,now=now,category='bomb_kill'))
            elif first['reason']=='SelfDestruct':
                title=f'KILLED BY: {killer_display}'
                detail=f"Your {ship_summary} self-destructed{tag_suffix}"
                emitted.append(self.store.notice('combat_death',title,detail,session_token=self.session,now=now,category='killed_by'))
            else:
                title=f'KILLED BY: {killer_display}'
                detail=f"Destroyed your {ship_summary} · {_reason_label(first['reason'])}{tag_suffix}"
                emitted.append(self.store.notice('combat_death',title,detail,session_token=self.session,now=now,category='killed_by'))
        for bkey,group in own_kills_by_blast.items():
            is_bomb=any(_is_ordnance_flag(e['reason'],e['flags']) for e in group)
            enriched=[]
            for e in group:
                sname,_,_=resolve_ship_identity(e['ship_class'])
                v_geid=e['driver_id'] if e['driver_id']!='0' else e['owner_id']
                v_handle=self._resolve_combat_handle(v_geid,'') if v_geid!='0' else ''
                if v_handle:
                    t_label=f"{v_handle} ({sname})"
                    t_tag=self._combat_tag_suffix(v_geid,v_handle,now)
                elif v_geid!='0':
                    t_label=f"Player {sname} [{v_geid[-4:]}]"
                    t_tag=self._combat_tag_suffix(v_geid,'',now)
                else:
                    t_label=sname
                    t_tag=''
                enriched.append(dict(ev=e,ship_name=sname,victim_handle=v_handle,target_label=t_label,target_tag=t_tag))
            if len(enriched)>1 and is_bomb:
                count=len(enriched)
                summary=', '.join(g['target_label'] for g in enriched[:2])+(f' +{count-2} more' if count>2 else '')
                title=f'ORDNANCE MULTI-KILL (×{count} vehicles): {summary}'
                all_targets=', '.join(g['target_label'] for g in enriched[:5])+(f' +{count-5} more' if count>5 else '')
                detail=f"Destroyed {count} vehicles in one explosive blast · {all_targets}"
                emitted.append(self.store.notice('bomb_kill',title,detail,session_token=self.session,now=now,category='bomb_kill'))
            else:
                for g in enriched:
                    e=g['ev']
                    if _is_ordnance_flag(e['reason'],e.get('flags')):
                        title=f"ORDNANCE KILL: {g['target_label']}"
                        detail=f"Destroyed ship {g['target_label']} · Explosive blast{g['target_tag']}"
                        emitted.append(self.store.notice('bomb_kill',title,detail,session_token=self.session,now=now,category='bomb_kill'))
                    else:
                        title=f"YOU KILLED: {g['target_label']}"
                        detail=f"Destroyed ship {g['target_label']} · {_reason_label(e['reason'])}{g['target_tag']}"
                        emitted.append(self.store.notice('combat_kill',title,detail,session_token=self.session,now=now,category='you_killed'))
        for ev in raw_events:
            if ev.get('type')!='actor_kill':continue
            victim_is_self=bool((own_id and ev['victim_id']==own_id) or (own_handle and ev['victim_name'].lower()==own_handle.lower()))
            killer_is_self=bool((own_id and ev['killer_id']==own_id) or (own_handle and ev['killer_name'].lower()==own_handle.lower()))
            weapon_kind=_weapon_kind(ev['weapon'],ev['weapon_class'],ev['damage_type'])
            is_bomb=bool(weapon_kind)
            weapon_display=_clean_weapon_label(ev['weapon_class'] or ev['weapon'])
            if victim_is_self and not killer_is_self and ev['killer_name'].lower()!='none':
                killer_display=_clean_actor_label(self._resolve_combat_handle(ev['killer_id'],ev['killer_name']))
                tag_suffix=self._combat_tag_suffix(ev['killer_id'],killer_display,now)
                w_part=f" with {weapon_display}" if weapon_display else (' with explosive ordnance' if is_bomb else '')
                d_part=f" ({ev['damage_type']})" if ev['damage_type'] else ''
                if is_bomb:
                    title=f'{weapon_kind.upper()} HIT BY: {killer_display}'
                    detail=f"Killed you{w_part}{d_part}{tag_suffix}"
                    emitted.append(self.store.notice('bomb_kill',title,detail,session_token=self.session,now=now,category='bomb_kill'))
                else:
                    title=f'KILLED BY: {killer_display}'
                    detail=f"Killed you{w_part}{d_part}{tag_suffix}"
                    emitted.append(self.store.notice('combat_death',title,detail,session_token=self.session,now=now,category='killed_by'))
            elif killer_is_self and not victim_is_self:
                is_npc=_is_npc_actor(ev['victim_name'])
                if is_npc and not is_bomb:continue
                victim_display=_clean_actor_label(self._resolve_combat_handle(ev['victim_id'],ev['victim_name']))
                tag_suffix=self._combat_tag_suffix(ev['victim_id'],victim_display,now)
                w_part=f" with {weapon_display}" if weapon_display else (' with explosive ordnance' if is_bomb else '')
                d_part=f" ({ev['damage_type']})" if ev['damage_type'] else ''
                if is_bomb:
                    title=f'{weapon_kind.upper()} KILL: {victim_display}'
                    detail=f"Eliminated {victim_display}{w_part}{d_part}{tag_suffix}"
                    emitted.append(self.store.notice('bomb_kill',title,detail,session_token=self.session,now=now,category='bomb_kill'))
                else:
                    title=f'YOU KILLED: {victim_display}'
                    detail=f"Eliminated {victim_display}{w_part}{d_part}{tag_suffix}"
                    emitted.append(self.store.notice('combat_kill',title,detail,session_token=self.session,now=now,category='you_killed'))
        if emitted:
            if not self.store.read_only:
                try:self.store.save()
                except (OSError,ValueError):pass
            self.changed()
        return emitted
    def fetch_org_members(self,symbol,tag_label,alert):
        res=fetch_rsi_org_members(symbol)
        res['tag_label']=tag_label
        res['alert']=alert
        return res
    def start_party_queue(self,targets,command,operation='party'):
        if command.get('confirmed') is not True:raise ValueError('Confirm the selected recipients first.')
        # Reject the entire batch before recording or submitting any work.
        # A larger Action list is still useful for tags and selecting a subset.
        validate_batch_size(targets)
        if 'action' in self.jobs:raise ValueError('A social action is already running.')
        history=self.friend_history if operation=='friend' else self.invite_history
        if history.error:raise ValueError(history.error)
        identifier=command['id']
        self.store.data['commands']=(self.store.data['commands']+[identifier])[-1000:];self.store.save()
        self.batch_results=[];self.cancel_batch=Event()
        remembered=self.friend_requested if operation=='friend' else self.invited;remembered.update(history.ids(self.session))
        next_send=self.invite_queue.due if self.invite_queue else 0.
        self.invite_queue=PartyInviteQueue(targets,identifier,cancel=self.cancel_batch,history=history,session=self.session,operation=operation)
        self.invite_queue.due=next_send
        previous=[] if command.get('resend') is True else list(remembered)
        self.jobs['action']=(self.pool.submit(self.social,'friend_many' if operation=='friend' else 'party_many',dict(self.context),people=[dict(p) for p in targets],confirmed=True,previous=previous,
                            cancel=self.cancel_batch,control=self.invite_queue,require_shard=True,allow_friends=operation=='party' and (command.get('from_actions') is True or command.get('allow_friends') is True)),dict(self.context))
        label='friend request' if operation=='friend' else 'party invite'
        self.action_status=f'Queued {len(targets)} {label}(s). Random 0.09–0.99s gaps; Pause / Cancel is available.'
    def friend_ids(self,now):
        stamp=self.relationships.get('friends_at',0)
        return set(self.relationships.get('friends',[])) if stamp and 0<=now-stamp<120 else set()
    def party_ids(self,now):
        stamp=self.relationships.get('party_at',0)
        return set(self.relationships.get('party',[])) if stamp and 0<=now-stamp<120 else set()
    def _resolve_tag_target(self,player_id,handle):
        tags=self.store.data['tags']
        available=self.available_people()
        pid=str(player_id or '').strip()
        h_clean=str(handle or '').strip()
        if pid and pid in available and not available[pid].get('is_self'):
            return pid,h_clean or available[pid]['handle']
        if pid and pid in tags:
            return pid,h_clean or tags[pid]['handle']
        if not h_clean:
            raise ValueError('Enter a valid Star Citizen handle (2–64 characters: letters, numbers, _ or -).')
        if not re.fullmatch(r'[A-Za-z0-9_-]{2,64}',h_clean):
            raise ValueError('Enter a valid Star Citizen handle (2–64 characters: letters, numbers, _ or -).')
        h_lower=h_clean.casefold()
        for p in self.roster+self.relationships.get('party_rows',[])+self.relationships.get('friend_rows',[])+self.search:
            if not p.get('is_self') and str(p.get('handle','')).strip().casefold()==h_lower:
                return p['id'],p['handle']
        for key,entry in tags.items():
            if not key.startswith(HANDLE_TAG_PREFIX) and str(entry.get('handle','')).strip().casefold()==h_lower:
                return key,entry.get('handle') or h_clean
        h_key=f'{HANDLE_TAG_PREFIX}{h_lower}'
        if h_key in tags:
            return h_key,h_clean
        return h_key,h_clean
    def _reconcile_handle_tags(self,people_list,now):
        tags=self.store.data['tags']
        changed=False
        for p in people_list or ():
            pid=str(p.get('id') or '').strip()
            handle=str(p.get('handle') or '').strip()
            if not pid or not handle or p.get('is_self') or pid.startswith(HANDLE_TAG_PREFIX):
                continue
            h_key=f'{HANDLE_TAG_PREFIX}{handle.casefold()}'
            pending=tags.pop(h_key,None)
            if pending:
                existing=tags.get(pid,{})
                merged=tag_labels(existing.get('label','')+', '+pending.get('label',''))
                if merged:
                    tags[pid]=dict(
                        handle=handle,
                        label=', '.join(merged),
                        labels=merged,
                        alert=bool(existing.get('alert',False) or pending.get('alert',False)),
                        updated_at=max(float(existing.get('updated_at') or 0),float(pending.get('updated_at') or now)),
                        **({'org':existing.get('org') or pending.get('org')} if (existing.get('org') or pending.get('org')) else {}),
                    )
                changed=True
            elif pid in tags and tags[pid].get('handle')!=handle:
                tags[pid]['handle']=handle
                changed=True
        return changed
    def available_people(self):
        saved=[dict(id=key,handle=value['handle']) for key,value in self.store.data['tags'].items()]
        chat_senders=[dict(id=m['sender_id'],handle=m['sender_handle'],is_self=m.get('is_self',False)) for m in getattr(self,'chat_messages',[]) if m.get('sender_id') and m.get('sender_handle')]
        return {p['id']:p for p in reversed(self.roster+self.relationships.get('party_rows',[])+self.relationships.get('friend_rows',[])+self.search+self.store.data['actions']+chat_senders+saved)}
    def stage(self,targets,friends=()):
        if self.invite_queue and self.invite_queue.snapshot()['active']:raise ValueError('Cancel the running queue before changing the Action list.')
        current={p['id']:p for p in self.store.data['actions']}
        before=len(current);omitted=set()
        for p in targets:
            if p.get('is_self'):continue
            if p['id'] not in current and len(current)>=MAX_BATCH_REQUESTS:omitted.add(p['id']);continue
            current[p['id']]=dict(id=p['id'],handle=p['handle'],friend_scope=p['id'] in friends)
        self.store.data['actions']=list(current.values());self.store.data['actions_session']=self.session
        self.action_status=f'Added {len(current)-before} player(s). Action list: {len(current)}/{MAX_BATCH_REQUESTS}.'
        if omitted:self.action_status+=f' {len(omitted)} not added because the list is full; remove players to make room.'
    def command(self,command,now):
        if command.get('owner_pid')!=self.owner or not isinstance(command.get('at'),(int,float)) or not 0<=now-command['at']<30:return
        identifier=command.get('id','')
        if not isinstance(identifier,str) or not identifier or len(identifier)>100 or identifier in self.store.data['commands']:return
        if self.store.read_only:raise ValueError('Saved companion records are unavailable.')
        action=command.get('action')
        if action in ('friend','party','party_many','friend_many','kick_party_member','transfer_party_leader','leave_party','share_party_contracts','stage_people','stage_tag','pause_invites','resume_invites','cancel_invites','search','refresh_people','refresh_chat','send_chat_message','start_voice_dictation','stop_voice_dictation','tag','tag_many','mark_org'):
            if not self.session or command.get('session_token')!=self.session:raise ValueError('Session changed. Refresh People before continuing.')
        if action=='stage_people':
            ids=command.get('player_ids');available=self.available_people()
            active={p['id'] for p in self.roster}|self.friend_ids(now)
            if not isinstance(ids,list) or not ids or len(ids)>4096 or any(not isinstance(key,str) or key not in available or key not in active for key in ids):raise ValueError('Only current shard members or verified friends can be added to the Action list.')
            self.stage([available[key] for key in ids],self.friend_ids(now))
        elif action=='stage_tag':
            if command.get('scope','shard')!='shard':raise ValueError('Add by tag is limited to current shard members.')
            label=command.get('label','');wanted=tag_labels(label)
            if len(wanted)!=1:raise ValueError('Choose one exact tag to add.')
            matched={key for key,tag in self.store.data['tags'].items() if wanted[0].casefold() in {v.casefold() for v in tag_labels(tag['label'])} or command.get('include_org_affiliate') is True and wanted[0]=='Org' and is_org(tag)}
            available={p['id']:p for p in self.roster}
            if wanted[0]=='Friend':
                matched=self.friend_ids(now);available=self.available_people()
                if not self.relationships.get('friends_at') or not 0<=now-self.relationships['friends_at']<120:raise ValueError('Friends are still loading or stale. Refresh People and try again.')
            self.stage([p for key,p in available.items() if key in matched],self.friend_ids(now))
        elif action in ('unstage_people','clear_actions'):
            if self.invite_queue and self.invite_queue.snapshot()['active']:raise ValueError('Cancel the running queue before changing the Action list.')
            ids=command.get('player_ids',[])
            if not isinstance(ids,list) or any(not isinstance(key,str) for key in ids):raise ValueError('Invalid Action list selection')
            self.store.data['actions']=[] if action=='clear_actions' else [p for p in self.store.data['actions'] if p['id'] not in ids]
            self.action_status='Action list updated.'
        elif action in ('pause_invites','resume_invites','cancel_invites'):
            if not self.invite_queue or command.get('queue_id')!=self.invite_queue.identifier:raise ValueError('Invitation queue changed. Review the current queue.')
            if action=='cancel_invites':self.invite_queue.cancel();self.action_status='Cancelling invitations after any request already in flight.'
            else:self.invite_queue.pause(action=='pause_invites');self.action_status='Invitation queue paused after any request in flight.' if action=='pause_invites' else 'Invitation queue resumed.'
        elif action=='refresh_people':self.roster_due=0;self.relationships_due=0
        elif action=='set_chat_active':
            self.chat_active=bool(command.get('active',True))
            if self.chat_active:self.chat_due=0
        elif action=='set_chat_translate':
            self.chat_auto_translate=bool(command.get('enabled',True))
            self.chat_due=0
        elif action=='refresh_chat':
            self.chat_active=True;self.chat_due=0
        elif action in ('kick_party_member','transfer_party_leader','leave_party'):
            if command.get('confirmed') is not True:raise ValueError('Confirm the party action first.')
            if 'action' in self.jobs:raise ValueError('A social action is already running.')
            player_id=str(command.get('player_id') or '').strip()
            target=self.available_people().get(player_id,dict(id=player_id,handle=player_id))
            if action!='leave_party':
                party_set=set(self.relationships.get('party',[]))
                if not player_id or target.get('is_self') or (party_set and player_id not in party_set):
                    raise ValueError('Select another current party member first.')
            self.store.data['commands']=(self.store.data['commands']+[identifier])[-1000:];self.store.save()
            self.jobs['action']=(self.pool.submit(self.social,action,dict(self.context),player_id=player_id,handle=target.get('handle',''),confirmed=True),dict(self.context))
            if action=='kick_party_member':
                self.action_status=f"Removing {target.get('handle') or player_id} from party…"
                self.store.record_action('party_manage',target.get('handle') or player_id,'Removed from party',player_id=player_id,outcome='Removed',session_token=self.session,now=now)
            elif action=='transfer_party_leader':
                self.action_status=f"Making {target.get('handle') or player_id} party leader…"
                self.store.record_action('party_manage',target.get('handle') or player_id,'Promoted to party leader',player_id=player_id,outcome='Promoted',session_token=self.session,now=now)
            else:
                self.action_status='Leaving party…'
                self.store.record_action('party_manage','Party','Left party',player_id='',outcome='Left',session_token=self.session,now=now)
        elif action=='share_party_contracts':
            if command.get('confirmed') is not True:raise ValueError('Confirm sharing active contracts with the party.')
            if 'party_share' in self.jobs:raise ValueError('Contract share is already in progress.')
            if not self.session:raise ValueError('Join Star Citizen before sharing contracts.')
            party_set=set(self.relationships.get('party',[]))
            self_id=str(self.relationships.get('self_id','') or '')
            if len([uid for uid in party_set if uid and uid!=self_id])==0:
                raise ValueError('Join a party with other players first.')
            self.store.data['commands']=(self.store.data['commands']+[identifier])[-1000:];self.store.save()
            self.jobs['party_share']=(self.pool.submit(self.social,'share_party_contracts',dict(self.context),confirmed=True),dict(self.context))
            self.action_status='Sharing active contracts with party…'
            self.party_auto_share_status='Sharing active contracts with party…'
        elif action=='set_auto_share_contracts':
            enabled=bool(command.get('enabled',False))
            self.party_auto_share=enabled
            if enabled:
                self.party_auto_share_due=now
                self.party_auto_share_known_missions=None
                self.party_auto_share_party_ids=None
                self.party_auto_share_pending=False
                self.party_auto_share_pending_missions=None;self.party_auto_share_pending_recipients=None
                self._mark_auto_party_share()
                self.party_auto_share_status='Watching for party and contract changes.'
                self._queue_auto_party_share(now)
            else:
                self.party_auto_share_due=0.0
                self.party_auto_share_known_missions=None
                self.party_auto_share_party_ids=None
                self.party_auto_share_pending=False
                self.party_auto_share_pending_missions=None;self.party_auto_share_pending_recipients=None
                self.party_auto_share_status='Auto-share paused.'
            self.changed()
        elif action=='send_chat_message':
            if command.get('confirmed') is not True:raise ValueError('Confirm sending the chat message.')
            if 'chat_send' in self.jobs:raise ValueError('A chat message is already being sent.')
            group_id=str(command.get('group_id') or '').strip()
            content=str(command.get('text') or command.get('query') or '').strip()
            encode_zh=bool(command.get('encode_zh',False))
            if not group_id:raise ValueError('Select a chat channel before sending.')
            if not content:raise ValueError('Enter a message to send.')
            self.store.data['commands']=(self.store.data['commands']+[identifier])[-1000:];self.store.save()
            self.jobs['chat_send']=(self.pool.submit(self.social,'send_chat',dict(self.context),group_id=group_id,content=content,confirmed=True,encode_zh=encode_zh,translator=self.translator),dict(self.context))
            self.action_status='Sending chat message…'
        elif action=='start_voice_dictation':
            ok=self.voice_dictation.start_recording()
            self.voice_dictating=ok
            self.action_status='Listening to microphone (Push-To-Talk)…' if ok else 'Microphone unavailable.'
            self.changed()
        elif action=='stop_voice_dictation':
            send=bool(command.get('send',True))
            group_id=str(command.get('group_id') or '').strip()
            encode_zh=bool(command.get('encode_zh',False))
            text=self.voice_dictation.stop_recording_and_recognize()
            self.voice_dictating=False
            self.last_dictated_text=text
            if text:
                if send and group_id:
                    if 'chat_send' in self.jobs:
                        self.action_status=f'Voice: "{text}" (sending queued)'
                    else:
                        self.store.data['commands']=(self.store.data['commands']+[identifier])[-1000:];self.store.save()
                        self.jobs['chat_send']=(self.pool.submit(self.social,'send_chat',dict(self.context),group_id=group_id,content=text,confirmed=True,encode_zh=encode_zh,translator=self.translator),dict(self.context))
                        self.action_status=f'Voice sent: "{text}"'
                else:
                    self.action_status=f'Voice transcribed: "{text}"'
            else:
                self.action_status='No speech detected.'
            self.changed()
        elif action=='search':
            if 'search' in self.jobs:raise ValueError('A player search is already running.')
            query=str(command.get('query','')).strip()
            self.search_query=query;self.search=[];self.action_status='Searching handles…'
            self.jobs['search']=(self.pool.submit(self.social,'search',dict(self.context),query=query),dict(self.context))
        elif action in ('tag','friend','party'):
            saved=[dict(id=key,handle=value['handle']) for key,value in self.store.data['tags'].items()]
            target=self.available_people().get(command.get('player_id'))
            chat_ids={m['sender_id'] for m in self.chat_messages if m.get('sender_id')}
            if not target or target.get('is_self') or target['id'] not in ({p['id'] for p in self.roster}|self.friend_ids(now)|self.party_ids(now)|chat_ids):raise ValueError('Select another current-shard player first.')
            if action=='tag':
                labels=tag_labels(command.get('label',''))
                if 'Friend' in labels:raise ValueError('Friend is automatic from your game friends list; use Friendly for a custom tag.')
                if labels:
                    self.store.data['tags'][target['id']]=dict(handle=target['handle'],label=', '.join(labels),labels=labels,alert=command.get('alert') is True)
                    self.store.record_action('tag',target['handle'],'Tagged: '+', '.join(labels),player_id=target['id'],outcome='Tagged',session_token=self.session,now=now)
                else:
                    self.store.data['tags'].pop(target['id'],None)
                    self.store.record_action('tag',target['handle'],'Tags cleared',player_id=target['id'],outcome='Cleared',session_token=self.session,now=now)
            elif action=='party':self.start_party_queue([target],command)
            else:
                self.start_party_queue([target],command,'friend')
        elif action in ('tag_many','mark_org','party_many','friend_many'):
            ids=command.get('player_ids')
            if not isinstance(ids,list) or not ids or len(ids)>4096 or any(not isinstance(v,str) for v in ids):raise ValueError('Select one or more verified players.')
            ids=list(dict.fromkeys(ids))
            saved=[dict(id=key,handle=value['handle']) for key,value in self.store.data['tags'].items()]
            available=self.available_people()
            active={p['id'] for p in self.roster}|self.friend_ids(now)
            if any(key not in available or available[key].get('is_self') or key not in active for key in ids):raise ValueError('Selection changed. Actions are limited to current shard members or verified friends.')
            targets=[available[key] for key in ids]
            if action in ('party_many','friend_many'):
                if command.get('from_actions') is True and not set(ids).issubset({p['id'] for p in self.store.data['actions']}):raise ValueError('Action list changed. Review the recipients again.')
                if command.get('org_only'):
                    current={p['id'] for p in self.roster}
                    if any(key not in current or not is_org(self.store.data['tags'].get(key,{})) for key in ids):raise ValueError('Org membership or shard list changed. Review the recipients again.')
                self.start_party_queue(targets,command,'friend' if action=='friend_many' else 'party')
            else:
                labels=['Org'] if action=='mark_org' else tag_labels(command.get('label',''))
                if 'Friend' in labels:raise ValueError('Friend is automatic from your game friends list; use Friendly for a custom tag.')
                if not labels and command.get('clear_tags') is not True:raise ValueError('Choose a tag to add, or use Remove tags.')
                updates={}
                for p in targets:
                    old=self.store.data['tags'].get(p['id'],{})
                    # Bulk additions preserve each person's existing tags and alert choice.
                    merged=tag_labels(old.get('label','')+', '+', '.join(labels)) if labels else []
                    updates[p['id']]=dict(handle=p['handle'],label=', '.join(merged),labels=merged,alert=old.get('alert',False)) if merged else None
                for key,value in updates.items():
                    if value:
                        self.store.data['tags'][key]=value
                        self.store.record_action('tag',value['handle'],'Tagged: '+value['label'],player_id=key,outcome='Tagged',session_token=self.session,now=now)
                    else:
                        old_handle=(self.store.data['tags'].get(key) or {}).get('handle') or available.get(key,{}).get('handle',key)
                        self.store.data['tags'].pop(key,None)
                        self.store.record_action('tag',old_handle,'Tags cleared',player_id=key,outcome='Cleared',session_token=self.session,now=now)
                self.action_status=f'Updated tags for {len(targets)} player(s).'
        elif action=='add_watch':
            catalog=load(self.directory/'finder_market_index.json',{}) or {}
            item=catalog.get('items',{}).get(str(command.get('item_id')))
            if not item:raise ValueError('Choose an exact UEX material or item from the list.')
            self.store.watch(item,command.get('quality'),command.get('price',0),str(command.get('unit','')))
            self.action_status='Buyer watch saved. Existing matches will load quietly.'
        elif action in ('remove_watch','toggle_watch'):
            watch=next((w for w in self.store.data['watches'] if w['id']==command.get('watch_id')),None)
            if not watch:raise ValueError('Select a saved buyer watch first.')
            if action=='remove_watch':self.store.data['watches'].remove(watch)
            else:watch['enabled']=not watch['enabled'];watch['due_at']=0 if watch['enabled'] else now+MARKET_INTERVAL
        elif action=='refresh_market':
            if now-self.market_last_request<10:raise ValueError('Please wait a few seconds before refreshing again.')
            for watch in self.store.data['watches']:watch['due_at']=0
            self.uex_notify_due=0
            self.market_last_request=now
        elif action=='set_uex_key':
            key=str(command.get('key') or '').strip()
            saved_key=save_uex_key(self.directory,key)
            self.uex_notify_due=0
            self.uex_notify_error=''
            if not saved_key:
                self.store.data['uex_state']=dict(initialized=False,seen_notifications=[],negotiations={})
                self.action_status='UEX secret key removed.'
            else:
                self.action_status=f'UEX account connected (…{saved_key[-4:]}) · live message & notification alerts active.'
        elif action=='test_hud_notice':
            title=str(command.get('title') or 'UEX Message · Ouratite (Q960)').strip()
            detail=str(command.get('detail') or 'Preview: 25,000,000 aUEC / SCU · 10s Server HUD scroll-down notification active').strip()
            cat=str(command.get('category') or 'uex').strip()
            kind=str(command.get('kind') or 'uex_message').strip()
            self.store.notice(kind,title,detail,url='https://uexcorp.space/marketplace/',session_token=self.session,now=now,category=cat)
            self.action_status='Sent preview alert to in-game Server HUD.'
        elif action=='import_org':
            symbol=str(command.get('symbol','')).strip().upper()
            tag_label=str(command.get('tag_label','Org')).strip() or 'Org'
            alert=command.get('alert',True) is True
            if not symbol or len(symbol)>20:raise ValueError('Enter a valid RSI Org Symbol / SID (e.g. TEST).')
            if 'import_org' in self.jobs:raise ValueError('An org import is already running.')
            self.action_status=f'Importing {symbol} members from RSI…'
            self.jobs['import_org']=(self.pool.submit(self.fetch_org_members,symbol,tag_label,alert),dict(symbol=symbol,tag_label=tag_label,alert=alert))
        elif action=='save_manual_tag':
            key,canonical_handle=self._resolve_tag_target(command.get('player_id'),command.get('handle'))
            raw_lbl=command.get('label') if command.get('label') is not None else command.get('tag_label','')
            labels=tag_labels(raw_lbl)
            if 'Friend' in labels:raise ValueError('Friend is automatic from your game friends list; use Friendly for a custom tag.')
            old=self.store.data['tags'].get(key,{})
            mode=str(command.get('mode') or 'replace')
            if mode=='merge' and old.get('label'):
                labels=tag_labels(old.get('label','')+', '+', '.join(labels))
            alert_val=command.get('alert') if isinstance(command.get('alert'),bool) else bool(old.get('alert',False))
            if labels or alert_val:
                entry=dict(handle=canonical_handle,label=', '.join(labels),labels=labels,alert=alert_val,updated_at=now)
                if old.get('org'):entry['org']=old['org']
                self.store.data['tags'][key]=entry
                detail='Tagged: '+', '.join(labels) if labels else 'Join alert enabled'
                self.store.record_action('tag',canonical_handle,detail,player_id=key,outcome='Tagged',session_token=self.session,now=now)
                self.action_status=f"Saved tags for {canonical_handle}."
            else:
                self.store.data['tags'].pop(key,None)
                self.store.record_action('tag',canonical_handle,'Tags cleared',player_id=key,outcome='Cleared',session_token=self.session,now=now)
                self.action_status=f"Removed tags for {canonical_handle}."
        elif action=='remove_manual_tag':
            tags_map=self.store.data['tags']
            org_handles=self.store.data.get('org_handles',{})
            ids=command.get('player_ids')
            if not isinstance(ids,list):
                pid=command.get('player_id')
                if pid:ids=[pid]
                elif command.get('handle'):
                    key,_=self._resolve_tag_target('',command.get('handle'))
                    ids=[key]
                else:ids=[]
            ids=[str(k) for k in ids if isinstance(k,str) and k]
            fallback_handle=str(command.get('handle') or '').strip()
            if not ids and not fallback_handle:raise ValueError('Select one or more tagged citizens first.')
            drop_label=str(command.get('tag_label') or command.get('label') or '').strip()
            def resolve_existing_tag_key(raw_key,hint_handle=''):
                if raw_key in tags_map:return raw_key
                geid_prefix='urn:sc:global:player:geid:'
                if raw_key.startswith(geid_prefix):
                    bare=raw_key[len(geid_prefix):]
                    if bare in tags_map:return bare
                elif raw_key and not raw_key.startswith(HANDLE_TAG_PREFIX):
                    pref=geid_prefix+raw_key
                    if pref in tags_map:return pref
                if hint_handle:
                    hkey=f'{HANDLE_TAG_PREFIX}{hint_handle.casefold()}'
                    if hkey in tags_map:return hkey
                    h_cf=hint_handle.casefold()
                    for k,v in tags_map.items():
                        if isinstance(v,dict) and str(v.get('handle','')).strip().casefold()==h_cf:
                            return k
                return None
            removed_count=0
            target_keys=[]
            for raw_k in ids:
                rk=resolve_existing_tag_key(raw_k,fallback_handle if len(ids)==1 else '')
                if rk and rk not in target_keys:target_keys.append(rk)
            if not target_keys and fallback_handle:
                rk=resolve_existing_tag_key('',fallback_handle)
                if rk:target_keys.append(rk)
            for key in target_keys:
                old=tags_map.get(key)
                if not old:continue
                handle=old.get('handle') or fallback_handle or key
                h_cf=str(handle).strip().casefold()
                raw_old_label=old.get('label','')
                if not raw_old_label and isinstance(old.get('labels'),list):
                    raw_old_label=', '.join(str(x) for x in old['labels'] if x)
                old_labels=tag_labels(raw_old_label)
                if drop_label:
                    kept=[lbl for lbl in old_labels if lbl.casefold()!=drop_label.casefold()]
                    if h_cf in org_handles and str(org_handles[h_cf].get('tag','')).casefold()==drop_label.casefold():
                        org_handles.pop(h_cf,None)
                    if kept:
                        old['labels']=kept;old['label']=', '.join(kept);old['updated_at']=now
                        self.store.record_action('tag',handle,f'Removed tag: {drop_label}',player_id=key,outcome='Updated',session_token=self.session,now=now)
                    else:
                        tags_map.pop(key,None)
                        self.store.record_action('tag',handle,'Tags cleared',player_id=key,outcome='Cleared',session_token=self.session,now=now)
                else:
                    if h_cf in org_handles:org_handles.pop(h_cf,None)
                    tags_map.pop(key,None)
                    self.store.record_action('tag',handle,'Tags cleared',player_id=key,outcome='Cleared',session_token=self.session,now=now)
                removed_count+=1
            self.action_status=f"Updated tags for {removed_count} citizen(s)." if removed_count else 'No matching tagged citizens found.'
        elif action=='toggle_tag_alert':
            key,canonical_handle=self._resolve_tag_target(command.get('player_id'),command.get('handle'))
            old=self.store.data['tags'].get(key)
            if not old:raise ValueError('Tag this citizen first before toggling join alerts.')
            next_alert=bool(command['alert']) if isinstance(command.get('alert'),bool) else not bool(old.get('alert',False))
            old['alert']=next_alert;old['updated_at']=now
            self.store.record_action('tag',canonical_handle,'Join alert '+('enabled' if next_alert else 'disabled'),player_id=key,outcome='Alert',session_token=self.session,now=now)
            self.action_status=f"Join alerts {'enabled' if next_alert else 'disabled'} for {canonical_handle}."
        elif action=='bulk_tag_manage':
            op=str(command.get('operation') or '').strip()
            tags_dict=self.store.data['tags']
            if op in ('rename_tag','delete_label'):
                old_lbl=str(command.get('label') or command.get('tag_label') or '').strip()
                if not old_lbl:raise ValueError('Choose a tag label first.')
                new_lbls=tag_labels(str(command.get('new_label') or '')) if op=='rename_tag' else []
                if op=='rename_tag' and (len(new_lbls)!=1 or new_lbls[0]=='Friend'):
                    raise ValueError('Enter one valid replacement tag name.')
                touched=0
                for key in list(tags_dict.keys()):
                    entry=tags_dict[key]
                    cur=tag_labels(entry.get('label',''))
                    if not any(l.casefold()==old_lbl.casefold() for l in cur):continue
                    updated=[]
                    for l in cur:
                        if l.casefold()==old_lbl.casefold():
                            if op=='rename_tag':updated.append(new_lbls[0])
                        else:
                            updated.append(l)
                    dedup=tag_labels(', '.join(updated))
                    if dedup:
                        entry['labels']=dedup;entry['label']=', '.join(dedup);entry['updated_at']=now
                    else:
                        tags_dict.pop(key,None)
                    touched+=1
                if op=='rename_tag':
                    self.action_status=f"Renamed '{old_lbl}' to '{new_lbls[0]}' across {touched} citizen(s)."
                else:
                    self.action_status=f"Removed '{old_lbl}' from {touched} citizen(s)."
            elif op in ('add_tag','remove_tag','clear_all','clear_tags','alerts_on','alerts_off'):
                ids=command.get('player_ids') or []
                if not isinstance(ids,list) or not ids:raise ValueError('Select one or more tagged citizens first.')
                extra_labels=tag_labels(str(command.get('label') or command.get('tag_label') or '')) if op in ('add_tag','remove_tag') else []
                if op in ('add_tag','remove_tag') and not extra_labels:raise ValueError('Enter or select a tag label first.')
                if op=='add_tag' and 'Friend' in extra_labels:raise ValueError('Friend is automatic from your game friends list.')
                touched=0
                for key in ids:
                    entry=tags_dict.get(str(key))
                    if not entry:continue
                    handle=entry.get('handle',str(key))
                    if op in ('clear_all','clear_tags'):
                        tags_dict.pop(str(key),None)
                        self.store.record_action('tag',handle,'Tags cleared',player_id=str(key),outcome='Cleared',session_token=self.session,now=now)
                    elif op in ('alerts_on','alerts_off'):
                        entry['alert']=(op=='alerts_on');entry['updated_at']=now
                    elif op=='add_tag':
                        merged=tag_labels(entry.get('label','')+', '+', '.join(extra_labels))
                        entry['labels']=merged;entry['label']=', '.join(merged);entry['updated_at']=now
                        self.store.record_action('tag',handle,'Tagged: '+entry['label'],player_id=str(key),outcome='Tagged',session_token=self.session,now=now)
                    elif op=='remove_tag':
                        drop_cf={l.casefold() for l in extra_labels}
                        kept=[l for l in tag_labels(entry.get('label','')) if l.casefold() not in drop_cf]
                        if kept:
                            entry['labels']=kept;entry['label']=', '.join(kept);entry['updated_at']=now
                        else:
                            tags_dict.pop(str(key),None)
                    touched+=1
                self.action_status=f"Updated {touched} tagged citizen(s)."
            else:
                raise ValueError('Unknown tag management operation.')
        elif action=='dismiss_notices':self.store.data['notifications']=[]
        elif action=='clear_action_log':self.store.data['action_log']=[];self.action_status='Actions log cleared.'
        else:raise ValueError('Unknown companion action')
        if identifier not in self.store.data['commands']:self.store.data['commands']=(self.store.data['commands']+[identifier])[-1000:]
        self.store.save();self.changed()
    def tick(self,context,people_visible=False,now=None,in_game_alerts=False):
        now=time.time() if now is None else now
        if not SOCIAL_SERVICES_ENABLED:
            people_visible=False
            in_game_alerts=False
            self.chat_active=False
            self.party_auto_share=False
            self.party_auto_share_due=0.0
        self.context=dict(context);token=context.get('session_token')
        if token!=self.session:
            was_none=self.session is None
            self.cancel_batch.set()
            if self.invite_queue:self.invite_queue.cancel()
            warm=self._warm_resume if (was_none and token and self._warm_resume and self._warm_resume[0]==token) else None
            if token or context.get('connection_status') in ('main_menu','game_closed'):
                self._warm_resume=None
            self.session=token
            if self.party_auto_share:
                self.party_auto_share_due=now
                self.party_auto_share_known_missions=None
                self.party_auto_share_party_ids=None
                self._mark_auto_party_share()
            if warm:
                self.roster=[dict(r) for r in warm[2]];self.roster_at=warm[1];self.gate.observe(self.roster,now)
            else:
                self.roster=[];self.roster_at=0;self.gate.reset()
            self.search=[];self.roster_due=0;self.roster_error='';self.roster_stale=False;self.relationships={};self.relationships_due=0;self.invited=self.invite_history.ids(token);self.friend_requested=self.friend_history.ids(token);self.batch_results=[];self.invite_queue=None
            self.known_friends=None;self.known_party=None;self.pending_friend_out=set();self.pending_party_out=set();self.pending_friend_known=False;self.pending_party_known=False;self.awaiting_friend_response=set();self.awaiting_party_response=set()
            self.chat_channels=[];self.chat_messages=[];self.chat_at=0;self.chat_due=0;self.chat_error=''
            self.changed()
            if token and self.store.data.get('actions_session')!=token and not self.store.read_only:
                self.store.data['actions']=[];self.store.data['actions_session']=token
                try:self.store.save()
                except (OSError,ValueError):self.action_status='Could not save the Action list for this session.'
        for path in sorted(self.command_dir.glob('*.json'))[:12]:
            try:
                command=read_shared_json(path,limit=1024*1024);self.command(command,now)
            except (ValueError,TypeError,OSError,KeyError) as error:self.action_status=str(error)[:240];self.changed()
            finally:path.unlink(missing_ok=True)
        for kind,(job,scope) in list(self.jobs.items()):
            if not job.done():continue
            del self.jobs[kind]
            try:
                result=job.result()
                if kind.startswith('market:'):
                    identifier=int(kind.split(':')[1]);self.store.market_result(identifier,result[0],now,limited=result[1])
                elif kind=='uex_notify':
                    self.uex_notify_error=''
                    self.store.uex_activity_result(result,now)
                elif kind=='import_org':
                    symbol=scope['symbol'];tag_label=scope['tag_label'];alert=scope['alert']
                    if result.get('error'):
                        self.action_status=f'Org import failed: {result["error"]}'
                    else:
                        handles=result.get('handles',[]);total_rows=result.get('total_rows',len(handles))
                        self.store.data.setdefault('org_rosters',{})[symbol]=dict(symbol=symbol,tag=tag_label,alert=alert,total=total_rows,count=len(handles),handles=handles,updated_at=now)
                        org_handles=self.store.data.setdefault('org_handles',{})
                        for h in handles:org_handles[h.casefold()]=dict(handle=h,org=symbol,tag=tag_label,alert=alert)
                        tagged_count=0
                        for person in self.roster:
                            if person['handle'].casefold() in org_handles:
                                old_tag=self.store.data['tags'].get(person['id'],{})
                                merged=tag_labels(old_tag.get('label','')+ ', ' + tag_label)
                                self.store.data['tags'][person['id']]=dict(handle=person['handle'],label=', '.join(merged),labels=merged,alert=old_tag.get('alert',alert),org=symbol)
                                tagged_count+=1
                        self.store.save()
                        self.action_status=f'Imported {len(handles)} members for {symbol} ({tag_label}).'+(f' {tagged_count} on shard tagged!' if tagged_count else '')
                elif scope.get('session_token')!=self.session:
                    if kind=='action':self.action_status='Session changed while sending. Check in-game before retrying.'
                    continue
                elif kind=='roster':
                    self.roster=result['rows'];self.roster_at=result['observed_at'];self.roster_error='';self.roster_stale=bool(result.get('stale'))
                    for p in self.roster:
                        if p.get('id') and p.get('handle'):self.known_handles[str(p['id'])]=str(p['handle'])
                    active={p['id'] for p in self.roster};old=len(self.store.data['actions'])
                    self.store.data['actions']=[p for p in self.store.data['actions'] if p['id'] in active or p.get('friend_scope')]
                    if old!=len(self.store.data['actions']):self.store.save()
                    arrivals=self.gate.observe(self.roster,now)
                    notified=self._reconcile_handle_tags(self.roster,now)
                    friends=self.friend_ids(now)|(self.known_friends or set())
                    org_handles=self.store.data.get('org_handles',{})
                    tags_map=self.store.data.get('tags',{})
                    tags_by_handle={str(v.get('handle','')).strip().casefold():v for v in tags_map.values() if isinstance(v,dict) and v.get('handle')}
                    for person in self.roster:
                        if person.get('is_self'):continue
                        h_lower=str(person.get('handle','')).casefold()
                        if h_lower in org_handles:
                            org_info=org_handles[h_lower]
                            old_tag=tags_map.get(person['id'],{})
                            if org_info['tag'] not in tag_labels(old_tag.get('label','')):
                                merged=tag_labels(old_tag.get('label','')+ ', ' + org_info['tag'])
                                tags_map[person['id']]=dict(handle=person['handle'],label=', '.join(merged),labels=merged,alert=old_tag.get('alert',org_info['alert']),org=org_info['org'])
                                tags_by_handle[h_lower]=tags_map[person['id']]
                                notified=True

                        pid=str(person.get('id',''))
                        bare_id=pid[len('urn:sc:global:player:geid:'):] if pid.startswith('urn:sc:global:player:geid:') else pid
                        pref_id=pid if pid.startswith('urn:sc:global:player:geid:') else (f'urn:sc:global:player:geid:{pid}' if pid else '')
                        tag=tags_map.get(pid) or (tags_map.get(bare_id) if bare_id else None) or (tags_map.get(pref_id) if pref_id else None) or (tags_by_handle.get(h_lower) if h_lower else None)
                        labels=tag_labels(tag.get('label','')) if tag else []
                        if not labels and tag and isinstance(tag.get('labels'),list):
                            labels=[str(l) for l in tag['labels'] if l]
                        is_enemy_org='Enemy Org' in labels
                        is_hostile_tag=any(l.casefold() in ('aggressive','avoid','enemy','pirate','hostile') for l in labels)
                        is_org_member='Org' in labels or 'Org Affiliate' in labels

                        if pid in arrivals:
                            if is_enemy_org:
                                self.store.notice('player_join','Enemy Org joined: '+person['handle'],'Enemy Org member joined your shard · '+((tag.get('org') if tag else '') or 'Enemy Org'),category='enemy_org',session_token=self.session,now=now)
                                notified=True
                            elif is_hostile_tag:
                                label_str=', '.join(labels)
                                self.store.notice('player_join',label_str+' joined: '+person['handle'],'Tagged player joined your shard · '+label_str,category='enemy_org',session_token=self.session,now=now)
                                notified=True
                            elif is_org_member:
                                self.store.notice('player_join','Org member joined: '+person['handle'],'Org member joined your shard · '+((tag.get('org') if tag else '') or ', '.join(labels) or 'Org'),category='org',session_token=self.session,now=now)
                                notified=True
                            elif [label for label in labels if label!='Friend'] or (tag and tag.get('alert') and not labels):
                                remaining_labels=[label for label in labels if label!='Friend']
                                label_str=', '.join(remaining_labels) if remaining_labels else ((tag.get('label') if tag else '') or 'Tagged')
                                self.store.notice('player_join',label_str+' joined: '+person['handle'],'Tagged player joined your shard · '+label_str,category='tagged',session_token=self.session,now=now)
                                notified=True
                    if notified:self.store.save()
                elif kind=='search':
                    self.search=result['rows'];self.search_limited=result['limited']
                    if self._reconcile_handle_tags(self.search,now) and not self.store.read_only:self.store.save()
                    self.action_status=f"{len(self.search)} search result(s). Select the exact handle."
                elif kind=='relationships':
                    # A failed read invalidates that highlight independently.
                    self.relationships=result
                    if result.get('access_denied'):
                        self.relationships_due=now+300
                    log_changed=self._reconcile_handle_tags(result.get('friend_rows',[])+result.get('party_rows',[]),now)
                    avail=self.available_people()
                    def handle_for(uid):
                        return (avail.get(uid) or {}).get('handle') or (uid[len('urn:sc:global:player:geid:'):] if uid.startswith('urn:sc:global:player:geid:') else uid)
                    if result.get('friends_at'):
                        new_friends=set(result.get('friends',[]))
                        allowed={p['id'] for p in self.roster}|new_friends
                        self.store.data['actions']=[p for p in self.store.data['actions'] if p['id'] in allowed]
                        if self.known_friends is not None:
                            for uid in sorted(new_friends-self.known_friends):
                                if uid in self.awaiting_friend_response or uid in self.friend_requested or uid in self.pending_friend_out:
                                    self.store.record_action('friend_accepted',handle_for(uid),'Accepted your friend request',player_id=uid,outcome='Accepted',session_token=self.session,now=now)
                                    self.awaiting_friend_response.discard(uid);log_changed=True
                        self.known_friends=new_friends
                        if result.get('pending_friend_known'):
                            new_pf=set(result.get('pending_friend_out',[]))
                            if self.pending_friend_known:
                                for uid in sorted(self.pending_friend_out-new_pf):
                                    if uid not in new_friends and (uid in self.awaiting_friend_response or uid in self.friend_requested):
                                        self.store.record_action('friend_rejected',handle_for(uid),'Friend request declined or cancelled',player_id=uid,outcome='Declined',session_token=self.session,now=now)
                                        self.awaiting_friend_response.discard(uid);log_changed=True
                            self.pending_friend_out=new_pf;self.pending_friend_known=True
                        self.store.save()
                    if result.get('party_at'):
                        new_party=set(result.get('party',[]))
                        if self.party_auto_share:
                            if self.party_auto_share_party_ids is not None and new_party-self.party_auto_share_party_ids:
                                self._mark_auto_party_share(self.party_auto_share_known_missions,new_party-self.party_auto_share_party_ids)
                            self.party_auto_share_party_ids=new_party
                        if self.known_party is not None:
                            for uid in sorted(new_party-self.known_party):
                                if uid in self.awaiting_party_response or uid in self.invited or uid in self.pending_party_out:
                                    self.store.record_action('party_accepted',handle_for(uid),'Accepted your party invite',player_id=uid,outcome='Accepted',session_token=self.session,now=now)
                                    self.awaiting_party_response.discard(uid);log_changed=True
                        self.known_party=new_party
                        if result.get('pending_party_known'):
                            new_pp=set(result.get('pending_party_out',[]))
                            if self.pending_party_known:
                                for uid in sorted(self.pending_party_out-new_pp):
                                    if uid not in new_party and (uid in self.awaiting_party_response or uid in self.invited):
                                        self.store.record_action('party_rejected',handle_for(uid),'Party invite declined or expired',player_id=uid,outcome='Declined',session_token=self.session,now=now)
                                        self.awaiting_party_response.discard(uid);log_changed=True
                            self.pending_party_out=new_pp;self.pending_party_known=True
                    if log_changed and not self.store.read_only:self.store.save()
                elif kind=='action':
                    if isinstance(result,dict):
                        self.action_status=result['status'];self.batch_results=result['results']
                        if self.invite_queue:self.invite_queue.finish(result['results'])
                        remembered=self.friend_requested if self.invite_queue and self.invite_queue.operation=='friend' else self.invited
                        remembered.update(row['id'] for row in self.batch_results if row['outcome'] in ('Sent','Check in game'))
                    else:self.action_status=result
                    self.relationships_due=0
                elif kind=='chat':
                    self.chat_channels=result.get('channels',[])
                    self.chat_messages=result.get('messages',[])
                    self.chat_at=result.get('observed_at',now)
                    self.chat_error=''
                elif kind=='chat_send':
                    self.action_status='Chat message sent.'
                    self.chat_due=0
                elif kind=='party_missions':
                    active=set(str(mid) for mid in result if mid)
                    if self.party_auto_share:
                        previous=self.party_auto_share_known_missions
                        if previous is not None and active-previous:
                            self._mark_auto_party_share(active-previous)
                        self.party_auto_share_known_missions=active
                        if not self.party_auto_share_pending and 'party_share' not in self.jobs:
                            self.party_auto_share_status='Watching for party or contract changes.'
                elif kind=='party_share':
                    msg=result.get('status') or 'Shared active contracts with party.'
                    self.action_status=msg
                    self.party_auto_share_status=msg
                    self.party_auto_share_last_at=result.get('at',now)
                    if self.party_auto_share and not self.party_auto_share_pending:
                        if isinstance(result.get('mission_ids'),list):
                            if self.party_auto_share_known_missions is None:self.party_auto_share_known_missions=set()
                            self.party_auto_share_known_missions.update(result['mission_ids'])
                        if isinstance(result.get('party_ids'),list):
                            if self.party_auto_share_party_ids is None:self.party_auto_share_party_ids=set()
                            self.party_auto_share_party_ids.update(result['party_ids'])
                    self.store.record_action('party_share','Party',msg,player_id='',outcome=f"Shared {result.get('shared',0)}",session_token=self.session,now=now)
                    if not self.store.read_only:self.store.save()
            except Exception as error:
                message=str(error)[:240] if isinstance(error,ValueError) else 'Refresh unavailable. Previous data retained.'
                if kind=='roster':
                    from player_services import SocialAccessDenied
                    self.roster_error=message
                    self.gate.reset()
                    if isinstance(error,SocialAccessDenied):
                        self.roster_due=now+300
                elif kind=='relationships':self.relationships={}
                elif kind=='chat':self.chat_error=message
                elif kind=='uex_notify':self.uex_notify_error=message
                elif kind=='party_share':
                    self.action_status=message
                    self.party_auto_share_status=message
                elif kind=='party_missions':
                    self.party_auto_share_status='Active contract check failed; will retry.'
                    self.party_auto_share_due=now+60
                elif kind.startswith('market:'):
                    for watch in self.store.data['watches']:
                        if watch['item_id']==int(kind.split(':')[1]):watch.update(error='UEX refresh unavailable; cached matches retained.',due_at=now+MARKET_INTERVAL)
                    if not self.store.read_only:self.store.save()
                else:
                    self.action_status=message
                    if kind=='action' and self.invite_queue:self.invite_queue.finish(error=message)
            self.changed()
        has_any_tags=any(bool(tag_labels(t.get('label',''))) or t.get('alert') for t in self.store.data['tags'].values()) or bool(self.store.data.get('org_handles'))
        want_people=SOCIAL_SERVICES_ENABLED and (people_visible or in_game_alerts or has_any_tags)
        roster_pending_initial=bool(self.session and want_people and self.roster_at==0 and not self.roster_error)
        if self.session and (people_visible or in_game_alerts or self.party_auto_share) and 'relationships' not in self.jobs and now>=self.relationships_due:
            rel_interval=15 if (self.awaiting_friend_response or self.awaiting_party_response) else 60
            self.jobs['relationships']=(self.pool.submit(self.social,'relationships',dict(self.context)),dict(self.context));self.relationships_due=now+rel_interval
        if self.session and want_people and 'roster' not in self.jobs and now>=self.roster_due:
            known=dict(self.known_handles)
            for p in self.roster:
                if p.get('id') and p.get('handle'):known[p['id']]=p['handle']
            cached_rows=[dict(p,session_token=self.context.get('session_token')) for p in self.roster]
            self.jobs['roster']=(self.pool.submit(self.social,'roster',dict(self.context),known=known,cached_rows=cached_rows),dict(self.context));self.roster_due=now+ROSTER_INTERVAL
        if self.session and people_visible and self.chat_active and 'chat' not in self.jobs and now>=self.chat_due:
            known={p['id']:p['handle'] for p in self.available_people().values() if p.get('id') and p.get('handle')}
            self.jobs['chat']=(self.pool.submit(self.social,'chat_snapshot',dict(self.context),known=known,translator=self.translator,auto_translate=self.chat_auto_translate),dict(self.context));self.chat_due=now+4
        if self.session and self.party_auto_share:
            if self.party_auto_share_pending and 'party_share' not in self.jobs:
                self._queue_auto_party_share(now)
            party=self.party_ids(now);self_id=str(self.relationships.get('self_id','') or '')
            has_mates=any(uid and uid!=self_id for uid in party)
            if has_mates and 'party_missions' not in self.jobs and now>=self.party_auto_share_due:
                self.jobs['party_missions']=(self.pool.submit(self.social,'active_missions',dict(self.context)),dict(self.context))
                self.party_auto_share_due=now+60
                if not self.party_auto_share_pending and 'party_share' not in self.jobs:
                    self.party_auto_share_status='Watching for party or contract changes.'
        if not roster_pending_initial and not self.store.read_only and not any(k.startswith('market:') for k in self.jobs):
            for watch in self.store.data['watches']:
                if watch['enabled'] and now>=watch.get('due_at',0):
                    catalog=load(self.directory/'finder_market_index.json',{}) or {}
                    item=catalog.get('items',{}).get(str(watch['item_id']))
                    if item is not None and item.get('identity')!=watch['identity']:
                        watch.update(error='UEX item identity changed; recreate this watch.',due_at=now+MARKET_INTERVAL);self.store.save();self.changed();continue
                    self.jobs['market:'+str(watch['item_id'])]=(self.pool.submit(self.market,watch['item_id']),{});break
        if not roster_pending_initial and not self.store.read_only and 'uex_notify' not in self.jobs and now>=self.uex_notify_due:
            uex_key=load_uex_key(self.directory)
            if uex_key:
                self.jobs['uex_notify']=(self.pool.submit(self.uex_notify,uex_key),{});self.uex_notify_due=now+UEX_NOTIFY_INTERVAL
            else:
                self.uex_notify_due=now+15
        try:
            self._poll_combat_logs(now,override_path=context.get('log_path'))
        except Exception:
            logging.exception('Combat log poll failed')
        if self.session is None and self._warm_resume and context.get('connection_status') not in ('main_menu','game_closed') and self._cold_wait<5:
            self._cold_wait+=1
            return
        if now>=self.next_publish:
            self.publish(now);self.next_publish=now+(1 if self.invite_queue and self.invite_queue.snapshot()['active'] else 5)
    def publish(self,now):
        self.invited.update(self.invite_history.ids(self.session))
        self.friend_requested.update(self.friend_history.ids(self.session))
        queue=self.invite_queue.snapshot() if self.invite_queue else {}
        if queue:self.batch_results=queue['results']
        saved_changed=False
        if self.session and self.store.data.get('request_results_session')!=self.session:
            self.store.data['request_results_session']=self.session;self.store.data['request_results']={};saved_changed=True
        saved=self.store.data.setdefault('request_results',{})
        if queue and queue.get('operation') in ('friend','party'):
            operation=queue['operation']
            for row in queue.get('results',[]):
                outcome=row.get('outcome','')
                if outcome in ('Sent','Skipped','Check in game','Not sent'):
                    person=saved.setdefault(row['id'],{})
                    if person.get(operation,{}).get('queue_id')!=queue['id']:
                        person[operation]=dict(queue_id=queue['id'],outcome=outcome,detail=row.get('detail',''),at=now);saved_changed=True
                    log_kind='friend_sent' if operation=='friend' else 'party_sent'
                    if outcome=='Sent':
                        if operation=='friend':self.awaiting_friend_response.add(row['id'])
                        else:self.awaiting_party_response.add(row['id'])
                    detail_text=row.get('detail','') or ('Friend request sent' if operation=='friend' else 'Party invite sent')
                    if self.store.record_action(log_kind,row.get('handle',row['id']),detail_text,player_id=row['id'],outcome=outcome,session_token=self.session,now=now,dedupe_key=f"{queue['id']}:{operation}:{row['id']}:{outcome}"):
                        saved_changed=True
        if saved_changed and not self.store.read_only:self.store.save()
        def request_status(identifier):
            if self.store.data.get('request_results_session')!=self.session:return {}
            result=dict(saved.get(identifier,{}) if isinstance(saved.get(identifier),dict) else {})
            if queue and queue.get('operation') in ('friend','party'):
                row=next((r for r in queue.get('results',[]) if r.get('id')==identifier),None)
                if row:result[queue['operation']]=dict(outcome=row.get('outcome',''),detail=row.get('detail',''))
            return result
        tags=self.store.data['tags'];relations=self.relationships;active={p['id'] for p in self.roster};available=self.available_people()
        friends_known=bool(relations.get('friends_at')) and 0<=now-relations['friends_at']<120
        party_known=bool(relations.get('party_at')) and 0<=now-relations['party_at']<120
        friends=set(relations.get('friends',[])) if friends_known else set();eligible=active|friends;party=set(relations.get('party',[])) if party_known else set()
        tags_by_handle={str(v.get('handle','')).strip().casefold():v for v in tags.values() if v.get('handle')}
        def decorate(p):
            is_friend=p['id'] in friends;in_party=p['id'] in party
            relationship='You' if p.get('is_self') else 'Party + Friend' if in_party and is_friend else 'Party' if in_party else 'Friend' if is_friend else '—' if friends_known and party_known else 'Unknown'
            tag_entry=tags.get(p['id']) or tags_by_handle.get(str(p.get('handle','')).strip().casefold(),{})
            manual=', '.join(label for label in tag_labels(tag_entry.get('label','')) if label!='Friend')
            labels=([manual] if manual else [])+(['Friend'] if is_friend else [])
            return dict(p,tag=', '.join(labels),manual_tag=manual,requests=request_status(p['id']),alert=tag_entry.get('alert',False),is_org=is_org(tag_entry),is_friend=is_friend,in_party=in_party,relationship=relationship,invited_before=p['id'] in self.invited,friend_requested_before=p['id'] in self.friend_requested,on_shard=p['id'] in active)
        rows=[decorate(p) for p in self.roster];search=[decorate(p) for p in self.search]
        party_group_id=str(relations.get('party_group_id','') or '') if party_known else ''
        party_leader_id=str(relations.get('party_leader_id','') or '') if party_known else ''
        self_id=str(relations.get('self_id','') or next((p['id'] for p in self.roster if p.get('is_self')),''))
        is_party_leader=bool(party_known and party and (not party_leader_id or party_leader_id==self_id))
        party_people=[]
        if party_known and party:
            for uid in party:
                base=available.get(uid) or dict(id=uid,handle=uid[len('urn:sc:global:player:geid:'):] if uid.startswith('urn:sc:global:player:geid:') else uid,is_self=(uid==self_id))
                dec=decorate(dict(base,is_self=bool(base.get('is_self') or uid==self_id)))
                dec['is_leader']=bool(uid==party_leader_id or (not party_leader_id and uid==self_id))
                party_people.append(dec)
            party_people.sort(key=lambda p:(0 if p.get('is_leader') else 1 if p.get('is_self') else 2,str(p.get('handle','')).casefold()))
        chat_messages=[]
        tags_by_handle={str(v.get('handle','')).strip().casefold():v for v in tags.values() if v.get('handle')}
        for m in self.chat_messages:
            sid=str(m.get('sender_id','') or '')
            bare_id=sid[len('urn:sc:global:player:geid:'):] if sid.startswith('urn:sc:global:player:geid:') else sid
            pref_id=sid if sid.startswith('urn:sc:global:player:geid:') else (f"urn:sc:global:player:geid:{sid}" if sid else '')
            shandle=str(m.get('sender_handle') or '').strip().casefold()
            tag_entry=tags.get(sid) or (tags.get(bare_id) if bare_id else None) or (tags.get(pref_id) if pref_id else None) or (tags_by_handle.get(shandle) if shandle else None) or {}
            is_friend=sid in friends or bare_id in friends or (pref_id in friends if pref_id else False)
            in_party=sid in party or bare_id in party or (pref_id in party if pref_id else False)
            raw_labels=tag_labels(tag_entry.get('label','')) if tag_entry else []
            stags=[lbl for lbl in raw_labels if lbl not in ('Friend','Party')]
            if is_friend and 'Friend' not in stags:stags.append('Friend')
            if in_party and not m.get('is_self') and 'Party' not in stags:stags.append('Party')
            chat_messages.append(dict(
                m,
                sender_tags=stags,
                sender_tag=', '.join(stags),
                is_friend=is_friend,
                in_party=in_party,
                is_org=is_org(tag_entry) if tag_entry else False,
            ))
        tagged={key:dict(tag,labels=tag_labels(tag.get('label','')),pending_match=key.startswith(HANDLE_TAG_PREFIX),is_friend=key in friends,in_party=key in party,on_shard=key in active,relationship='Party + Friend' if key in party and key in friends else 'Party' if key in party else 'Friend' if key in friends else 'Pending shard match' if key.startswith(HANDLE_TAG_PREFIX) else '—' if friends_known and party_known else 'Unknown') for key,tag in tags.items()}
        notices=self.store.prune_notifications(now)
        watches=[{key:value for key,value in watch.items() if key not in ('seen','identity')} for watch in self.store.data['watches']]
        uex_key=load_uex_key(self.directory)
        view=dict(owner_pid=self.owner,written_at=now,revision=self.revision,session_token=self.session,rows=rows,search=search,action_limit=MAX_BATCH_REQUESTS,
            search_query=self.search_query,search_limited=self.search_limited,roster_at=self.roster_at,roster_error=self.roster_error,roster_stale=self.roster_stale,
            roster_loading='roster' in self.jobs,status=self.action_status,read_only=self.store.read_only,
            watches=watches,tags=tagged,notifications=list(reversed(notices[-40:])),market_interval=MARKET_INTERVAL,
            uex_connected=bool(uex_key),uex_key_tail=(uex_key[-4:] if len(uex_key)>=4 else ''),uex_notify_error=self.uex_notify_error,
            org_rosters=self.store.data.get('org_rosters',{}),
            friends_known=friends_known,party_known=party_known,friend_people=[decorate(p) for p in sorted(available.values(),key=lambda p:p['handle'].casefold()) if p['id'] in friends],friend_names_error=relations.get('friend_names_error',''),
            party_people=party_people,party_group_id=party_group_id,party_leader_id=party_leader_id,is_party_leader=is_party_leader,
            party_auto_share=self.party_auto_share,party_auto_share_due=self.party_auto_share_due,
            party_auto_share_last_at=self.party_auto_share_last_at,party_auto_share_status=self.party_auto_share_status,
            party_share_busy=('party_share' in self.jobs),
            chat_active=self.chat_active,chat_auto_translate=self.chat_auto_translate,chat_channels=self.chat_channels,chat_messages=chat_messages,
            chat_at=self.chat_at,chat_loading='chat' in self.jobs,chat_sending='chat_send' in self.jobs,chat_error=self.chat_error,
            voice_dictating=self.voice_dictating,last_dictated_text=self.last_dictated_text,voice_available=self.voice_dictation.is_available,
            social_busy='action' in self.jobs,search_busy='search' in self.jobs,batch_results=self.batch_results,invite_queue=queue,
            action_log=list(reversed(self.store.data.get('action_log',[])[-200:])),
            action_people=[decorate(dict(available.get(p['id'],p))) for p in self.store.data['actions'] if p['id'] in eligible],tag_options=sorted({label for t in tags.values() for label in tag_labels(t['label'])}|set(TAG_PRESETS),key=lambda label:(0 if label=='Org' else 1 if label=='Friend' else 2 if label=='Friendly' else 3,label.casefold())))
        publish_json(self.directory/'companion_state.json',view)
        publish_json(self.directory/'companion_alerts.json',dict(owner_pid=self.owner,written_at=now,events=notices[-20:]))
    def close(self):
        self.cancel_batch.set()
        if self.invite_queue:self.invite_queue.cancel()
        self.pool.shutdown(wait=False,cancel_futures=True)


class CompanionRunner:
    """Adapter to the existing independent Finder worker; no additional poll thread."""
    def __init__(self,directory,owner):
        self.service=CompanionService(directory,owner,auto_combat_log=True);self.directory=Path(directory);self.owner=owner;self.due=0;self.context={}
    def tick(self,current_patch=''):
        now=time.time()
        if now<self.due:return
        from player_session import require_current_session
        published=load(self.directory/'session_ribbon.json',None)
        context=self.context if published is None else published
        stamp=context.get('written_at',0) if isinstance(context,dict) else 0
        if not isinstance(context,dict) or context.get('owner_pid')!=self.owner or type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp:
            context={}
        else:
            try:require_current_session(context)
            except (OSError,ValueError,TypeError):context={}
        self.context=dict(context)
        desktop=load(self.directory/'home_status.json',{}) or {}
        visible=desktop.get('owner_pid')==self.owner and desktop.get('visible') and desktop.get('active_page')=='people'
        self.service.tick(context,visible,now,in_game_alerts=bool(context.get('session_token')))
        self.due=now+(0.2 if self.service.jobs else 1.0)
    def close(self):self.service.close()
