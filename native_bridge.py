"""Owned, headless services for the native SynthScan UI. No Tk or game input."""
import argparse,ctypes,json,logging,os,time,sqlite3,subprocess,threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from telemetry_core import IncrementalGameLog,ShardHistory,SHARD_RE
from session_store import ServerLogManager,format_duration
from refinery_orders import atomic_json
from telemetry_labels import translate_region
from network_source import read_network_ping, DEFAULT_PATH as LIVE_NETWORK
from frame_source import read_client_fps, LIVE_FRAMES
from native_workspace_data import migrate,plan_rows
from app_lifecycle import game_process_ids,launcher_process_ids,instance_running,owner_alive,helper_command,send_signal
from feature_modules import enabled
from feature_services import IdleProvider,IdleDiary,IdleNavigation,IdleQuests
from session_timeline import timeline,export_timeline,date_bounds
from telemetry_ipc import publish_json,read_shared_json
from interdiction_watch import InterdictionJournal
from sc_telemetry import GameTelemetryClient, save_passphrase

ROOT=Path(__file__).resolve().parent

def optional_state(path):
    try:
        value=read_shared_json(path)
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError):return {}

def ribbon_snapshot(state):
    """Publish the compact session snapshot before optional catalog/reputation work."""
    keys=('schema','written_at','owner_pid','game_pids','session_token','full_shard_id','joined_at',
          'region','shard_name','game_shard_name','shard_name_source','hop','location','hud_state','sc_telemetry','shard_observation','sessions','interdictions','menu_status')
    out={key:state[key] for key in keys if key in state}
    if isinstance(out.get('sessions'),list):
        out['sessions']=[{k:v for k,v in item.items() if k!='locations'} if isinstance(item,dict) else item for item in out['sessions'][:30]]
    return out

def poll_latest(reader):
    """Publish only the end-of-file state, including after a process/log restart."""
    reader.poll()
    while True:
        try:size=Path(reader.log_path).stat().st_size
        except OSError:break
        if reader.last_pos>=size:break
        before=reader.last_pos;reader.poll()
        if reader.last_pos==before:break

class SessionService:
    def __init__(self,data_dir,game_log=None):
        self.directory=Path(data_dir);self.directory.mkdir(parents=True,exist_ok=True)
        self.reader=IncrementalGameLog(game_log) if game_log else IncrementalGameLog()
        # Establish the end-of-log state before publishing/recording a current
        # visit. Intermediate historical joins are not new server hops.
        poll_latest(self.reader)
        for event in self.reader.events:event['replayed']=True
        self.interdictions=InterdictionJournal(self.directory)
        self.history=ShardHistory(self.directory/'shard_history.json')
        self.sessions=ServerLogManager(self.directory/'server_log.json')
        self.plans=[];self.last_command='';self.seen_commands=set();self.note='';self.last_token=None
        self.frame_collector=None;self.frame_pid=None
        if enabled('mining_tools'):
            from mining_diary import MiningDiary
            from rock_navigation import RockNavigation
            self.diary=MiningDiary(self.directory);self.navigation=RockNavigation(self.directory)
        else:self.diary=IdleDiary();self.navigation=IdleNavigation()
        self.diary_filters={};self.diary_result={};self.navigation_context={};self.game_pids=[]
        self.session_filters={};self.session_offset=0;self.last_game_running=None
        from session_overview import SessionOverview
        self.overview=SessionOverview(self.directory,self.reader.log_path)
        self.sc_telemetry=GameTelemetryClient(self.directory) if game_log is None else None
        if self.sc_telemetry is not None:self.sc_telemetry.start()

    def diary_inbox(self):
        folder=self.directory/'diary_inbox'
        for path in sorted(folder.glob('*.json'))[:64]:
            try:
                if path.stat().st_size>1024*1024:raise ValueError('Oversized diary observation')
                self.diary.observe(json.loads(path.read_text(encoding='utf-8')))
                path.unlink()
            except (ValueError,KeyError,TypeError) as exc:
                logging.warning('Invalid diary observation %s: %s',path.name,exc)
                path.replace(path.with_suffix('.invalid'))

    def diary_commands(self):
        for path in sorted((self.directory/'diary_commands').glob('*.json'))[:64]:
            try:
                if path.stat().st_size>128*1024:raise ValueError('Oversized diary command')
                command=json.loads(path.read_text(encoding='utf-8'))
                if not str(command.get('action','')).startswith(('diary_','nav_','session_')):raise ValueError('Invalid queued command')
                self.command(command);path.unlink()
            except (ValueError,KeyError,TypeError,OSError) as exc:
                self.note=str(exc);path.replace(path.with_suffix('.invalid'))

    def tick(self,game_running=True,now=None):
        now=time.time() if now is None else now
        r=self.reader
        if game_running:poll_latest(r)
        else:
            was=r.connection_status!='game_closed';r.reset('game_closed',now,'process_observation' if self.last_game_running else 'absence_on_startup')
            if was:r.rewind()
        self.overview.rotate(game_running,now)
        for e in r.drain_events():
            self.overview.consume(e)
            if e['type']=='left':self.sessions.end_session(e['at'],e.get('reason','disconnected'),e.get('time_source','observation'))
            elif e['type']=='joined':
                match=SHARD_RE.fullmatch(e['full_shard_id'])
                if match:
                    from telemetry_core import timestamp
                    known_closed=not game_running and any(s.get('full_shard_id')==e['full_shard_id'] and s.get('left_at') and abs((timestamp(s.get('joined_at')) or 0)-e['at'])<.002 for s in self.sessions.sessions)
                    if not known_closed:self.sessions.start_new_session(*match.groups(),joined_at=e['at'],ip=e.get('ip',''),time_source=e.get('time_source','observation'))
            elif e['type']=='shard_name':self.history.observe_game_name(e['full_shard_id'],e['name'],'game_log',e['at'])
            elif e['type']=='location':self.sessions.record_location(e['name'],observed_at=e['at'])
            elif e['type']=='interdiction':self.interdictions.observe(e,now)
        token=r.session_token if game_running and r.connected else None
        if token:
            hop,_=self.history.observe_shard(r.region_raw,r.shard_id,full_shard_id=r.full_shard_id,join_token=token)
            name=self.history.get_game_name(r.full_shard_id) or self.history.get_known_name(r.region_raw,r.shard_id,r.full_shard_id) or 'Shard '+r.shard_id
        else:
            self.history.leave_current();self.sessions.end_session(reason='disconnected')
            hop='';name='Game closed' if not game_running else 'Main menu'
        telem=self.sc_telemetry.snapshot(now) if game_running and getattr(self,'sc_telemetry',None) else {}
        if token and telem.get('connected') and telem.get('shard_name') and r.full_shard_id:
            self.history.observe_game_name(r.full_shard_id,telem['shard_name'],'sc_telemetry',telem['observed_at'])
        ping=read_network_ping(r,now) if token else None
        frames=read_client_fps(now) if game_running else None
        if telem.get('connected'):
            ts=telem['observed_at']
            if 'ping_ms' in telem:ping={'ping_ms':telem['ping_ms'],'source':'sc_telemetry','observed_at':ts}
            if 'client_fps' in telem:frames={'client_fps':telem['client_fps'],'source':'sc_telemetry','observed_at':ts}
        if token:
            self.sessions.record_live_frame(telem, ping, r.joined_at, now)
        metrics=[]
        if telem.get('connected') and 'server_fps' in telem:metrics.append(f"Server {telem['server_fps']:.1f} FPS")
        if frames:metrics.append(f"Player {frames['client_fps']:.0f} FPS")
        if ping:metrics.append(f"Net RTT {ping['ping_ms']:.1f} ms")
        region=translate_region(r.region_raw) if token else ''
        identity=' · '.join(x for x in [name,region,hop] if x)
        summary=' · '.join(x for x in [name,region,hop,*metrics] if x)
        if token:self.sessions.confirm_seen(now)
        self.sessions.flush()
        sessions=[]
        for row in self.sessions.get_sessions():
            entry=self.history.shards.get(str(row.get('full_shard_id','')).lower(),{})
            game_name=entry.get('game_name');label=game_name or entry.get('name')
            sessions.append(dict(row,server_name=label or row.get('server_name',''),game_shard_name=game_name))
        from shard_observations import observation_index
        observations=observation_index(self.sessions.sessions,self.history.shards,now)
        session_view=timeline(self.sessions.sessions,now,self.session_filters,self.history,self.interdictions.entries)
        offset=max(0,min(self.session_offset,max(0,((session_view['count']-1)//100)*100)))
        session_rows=session_view.pop('rows')[offset:offset+100]
        session_view.update(offset=offset,limit=100)
        live_loc=(telem.get('location') if telem.get('connected') else '') or (r.location_hint if token else '')
        state=dict(schema=1,written_at=now,session_token=token,full_shard_id=r.full_shard_id if token else '',
                   summary=summary,identity=identity,region=region,shard_name=name,hop=hop,location=live_loc,
                   metrics=metrics,cooldowns=self.history.active_cooldowns(r.full_shard_id) if token else [],
                   sessions=sessions[:100],session_count=len(sessions),session_rows=session_rows,session_log=session_view,plans=self.plans,note=self.note,
                   storage_warning=self.history.read_only or self.sessions.read_only)
        state['shard_observation']=observations.get(r.full_shard_id,{}) if token else {}
        state['joined_at']=r.joined_at if token else None
        state['connection_status']=r.connection_status
        state['is_loading_screen']=r.is_loading_screen
        state['gameplay_ready_at']=r.gameplay_ready_at if token else None
        active_session = self.sessions.get_active_session() if token else None
        active_telemetry = (active_session or {}).get('telemetry') or {}
        if telem.get('connected') or active_telemetry.get('avg_sfps') is not None:
            state['server_fps'] = telem.get('server_fps') if telem.get('connected') else None
            state['server_fps_avg'] = active_telemetry.get('avg_sfps')
            state['server_fps_samples'] = active_telemetry.get('sfps_samples', 0)
        state['game_shard_name']=self.history.get_game_name(r.full_shard_id) if token else None
        entry=self.history.shards.get(r.full_shard_id,{}) if token else {}
        state['shard_name_source']=entry.get('game_name_source') if state['game_shard_name'] else entry.get('name_source')
        if enabled('mining_tools'):self.diary_inbox()
        state['diary']=self.diary.view(**self.diary_filters)
        state['diary_result']=self.diary_result
        state['interdictions']=self.interdictions.view(token,now,r.full_shard_id,r.joined_at)
        state['jurisdiction']=r.jurisdiction.view(now,active=bool(token) and not r.is_loading_screen and r.connection_status=='connected',session_token=token)
        state['hud_state']=dict(region_raw=r.region_raw,server_name='--',srv_id='--',metric_meta={})
        for key,value in [('ping_ms',ping),('client_fps',frames)]:
            if value:
                state['hud_state'][key]=value[key]
                state['hud_state']['metric_meta'][key]=dict(source=value['source'],observed_at=value['observed_at'])
        if telem.get('connected'):
            ts=telem['observed_at']
            for k in ('server_fps','loss_pct','bwin_kbps','universe_time_unix_ms','shard_id','shard_name'):
                if k in telem:
                    state['hud_state'][k]=telem[k]
                    if k in ('server_fps','loss_pct','bwin_kbps'):
                        state['hud_state']['metric_meta'][k]=dict(source='sc_telemetry',observed_at=ts)
            if telem.get('shard_name'):state['hud_state']['server_name']=telem['shard_name']
            if telem.get('shard_id'):state['hud_state']['srv_id']=telem['shard_id']
        if telem:state['sc_telemetry']=telem
        self.navigation_context=dict(session_token=token,full_shard_id=state['full_shard_id'],game_pids=list(self.game_pids))
        state['navigation']=self.navigation.tick(self.navigation_context)
        self.last_token=token
        self.last_game_running=bool(game_running)
        return state

    def command(self,command):
        key=str(command.get('id',''))
        if not key or key in self.seen_commands:return
        self.last_command=key;self.seen_commands.add(key)
        action=command.get('action')
        if action=='strings_check':
            from synthstrings_guard import request_check
            request_check(self.directory,'settings',key)
            self.note='SynthStrings check queued; it will run when Star Citizen is closed.'
        elif action in ('session_view','session_export'):
            filters={k:str(command.get(k,'')) for k in ('query','region','date_from','date_to')}
            date_bounds(filters['date_from'],filters['date_to'])
            if action=='session_view':self.session_filters=filters;self.session_offset=max(0,int(command.get('offset',0)));self.note='Session timeline updated.'
            else:
                destination=Path(command['path']).resolve()
                if destination in {self.directory.resolve()/name for name in ('server_log.json','shard_history.json','session_state.json','native_settings.json','rock_bookmarks.json')}:raise ValueError('Choose an export filename outside the application data files')
                view=timeline(self.sessions.sessions,time.time(),filters,self.history,self.interdictions.entries)
                count=export_timeline(command['path'],view,command.get('format','csv'))
                self.note=f'Exported {count} shard visits to {command["path"]}'
        elif action and action.startswith('nav_'):
            self.navigation.command(command,self.navigation_context)
        elif action=='diary_view':
            self.diary_filters={k:command[k] for k in ['query','system','patch','mode','offset'] if k in command}
        elif action and action.startswith('diary_'):
            try:self.diary_result=dict(self.diary.execute(command),command_id=key)
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as exc:
                self.diary_result=dict(note=str(exc),command_id=key,error=True)
            self.note=self.diary_result['note']
        elif action=='plan':
            targets=[x.strip() for x in command.get('targets','').split(',') if x.strip()]
            self.plans=plan_rows(targets,command.get('system','All'),command.get('family','Ship'))
            self.note=f'{len(self.plans)} matching mining destinations.'
        elif action=='cooldown':
            if not self.last_token or command.get('session_token')!=self.last_token:raise ValueError('Join changed; choose the current shard again')
            self.history.mark_cooldown(command.get('label','')[:120],float(command.get('minutes',60)))
            self.note='Reminder saved for this shard.'
        elif action=='name':
            if not self.last_token or command.get('session_token')!=self.last_token:raise ValueError('Join changed; choose the current shard again')
            r=self.reader;name=command.get('name','').strip()[:80]
            if not name:raise ValueError('Enter a shard name')
            self.history.set_shard_name(r.region_raw,r.shard_id,name,r.full_shard_id)
            self.sessions.set_shard_name(r.shard_id,r.region_raw,name,r.full_shard_id)
            self.note='Shard name saved.'
        elif action=='session_note':
            if not self.sessions.set_session_note(command['session_id'],command.get('text','')[:5000]):raise ValueError('That session is no longer available')
            self.note='Session note saved.'
        elif action in ('fabricator_memory','fabricator_file'):
            # Retired: never read an image or infer blueprint ownership here.
            if action=='fabricator_memory':
                atomic_json(self.directory/'fabricator_frame_ack.json',{'frame_name':str(command.get('frame_name',''))[:160]})
            self.note='Fabricator screen import has been retired. Use blueprint ownership checkboxes or game-log imports.'
        elif action=='dismiss_refinery_notices':
            self.overview.dismiss_refinery();self.overview.save();self.note='Refinery reminders dismissed.'
        elif action=='toggle_hide_negative_rep':
            hidden=self.overview.toggle_hide_negative_rep();self.overview.save()
            self.note='Negative reputation changes hidden on Home.' if hidden else 'Showing all reputation changes on Home.'
        elif action=='mute_rep_entry':
            self.overview.mute_rep_entry(command.get('rep_key',''));self.overview.save();self.note='Reputation entry hidden on Home.'
        elif action=='clear_rep_filters':
            self.overview.clear_muted_rep();self.overview.save();self.note='Reputation filters reset on Home.'
        else:raise ValueError('Unknown workspace command')

    def close(self):
        self.navigation.close()
        if getattr(self,'sc_telemetry',None):self.sc_telemetry.stop()
        if self.frame_collector:self.frame_collector.stop()
        self.sessions.flush()
        self.diary.close()

def _configure_bridge_logging(directory):
    root_logger=logging.getLogger()
    root_logger.setLevel(logging.INFO)
    log_path=str((Path(directory)/'bridge.log').resolve())
    for existing in list(root_logger.handlers):
        if isinstance(existing,RotatingFileHandler) and getattr(existing,'baseFilename',None)==log_path:
            return
    handler=RotatingFileHandler(log_path,maxBytes=1024*1024,backupCount=2,encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    root_logger.addHandler(handler)


def start_helper(script, *args, native=None):
    return subprocess.Popen(helper_command(script, *args, native=native), cwd=ROOT,
                            creationflags=subprocess.CREATE_NO_WINDOW,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run(data_dir,owner,native=None):
    directory=Path(data_dir);directory.mkdir(parents=True,exist_ok=True)
    _configure_bridge_logging(directory)
    logging.info('Native bridge started owner=%s',owner)
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
    migrate(directory)
    service=SessionService(directory)
    service.navigation.start()
    quests=IdleQuests();blueprint_texts=IdleProvider();piracy=None
    if enabled('synthstrings') or enabled('missions'):
        from questing import Questing
        quests=Questing(directory,service.reader.log_path)
    if enabled('synthstrings'):
        from blueprint_strings import BlueprintTextSync
        blueprint_texts=BlueprintTextSync(directory,service.reader.log_path)
    if enabled('piracy'):
        from piracy_watch import PiracyReader
        piracy=PiracyReader(directory,service.reader.log_path)
    from reputation_notice import NoticeGate
    from setup_status import reputation_view
    rep_notices=NoticeGate();rep_notice=''
    from synthstrings_guard import GuardService,view as strings_view
    strings_guard=GuardService(directory,native) if enabled('synthstrings') else IdleProvider()
    from launcher_activity import LauncherActivity
    launcher_activity=LauncherActivity(directory,enabled=enabled('synthstrings'))
    from data_updates import DataUpdateService
    updates=DataUpdateService(directory,exclusive=True)
    from pc_telemetry import TelemetryMonitor, launch_scheduled_helper
    telemetry=TelemetryMonitor(directory,game_dir=Path(service.reader.log_path).parent)
    from telemetry_change_journal import TelemetryChangeJournal
    change_journal=TelemetryChangeJournal(directory)
    from patch_version import PlayHistoryTracker
    play_history=PlayHistoryTracker(directory,game_dir=Path(service.reader.log_path).parent)
    from spawn_status import SpawnStatusService
    spawn_service=SpawnStatusService(directory)
    from main_menu_status import MainMenuStatusService
    menu_status=MainMenuStatusService(directory,history=service.history)
    helper_autostart_done=False
    item_directory=finder_market=companion=None;extras=[]
    if enabled('item_finder'):
        from item_directory import ItemDirectoryService
        from finder_market import FinderMarketService
        def catalog_needed():
            status = optional_state(directory/'native_status.json')
            return status.get('pid') == owner and status.get('item_catalog_needed', True)
        item_directory=ItemDirectoryService(directory,owner,catalog_needed=catalog_needed)
        finder_market=FinderMarketService(directory,owner)
    if enabled('people'):
        from companion_features import CompanionRunner
        extras.append(CompanionRunner(directory,owner))
    from knick_knacks import KnickKnacksRunner
    extras.append(KnickKnacksRunner(directory,owner))
    if enabled('hangars'):
        from feature_services import HangarRunner
        extras.append(HangarRunner(directory,owner))
    from finder_services import FinderServices
    try:
        init_games=game_process_ids()
        service.game_pids=sorted(init_games)
        init_state=service.tick(bool(init_games))
        init_state['game_pids']=sorted(init_games);init_state['owner_pid']=owner
        init_state['home']=service.overview.view(quests.balance_names,quests.scopes,flight_state=init_state.get('flight'))
        publish_json(directory/'session_ribbon.json',ribbon_snapshot(init_state))
        publish_json(directory/'session_state.json',init_state)
    except Exception:
        logging.exception('Initial ribbon snapshot publish failed')
    finder_services=FinderServices(item_directory,finder_market,extras=extras)
    finder_services.current_patch=updates.local.get('patch','')
    finder_services.start()
    # The fixed session rail now belongs to the native C++ shell. Keep this
    # lightweight helper only for transient people and interdiction notices;
    # it no longer creates or paints a second top-of-screen ribbon.
    top_script='native_alert_host.py'
    top_hud = contract_helper = None
    acceptance = enabled('acceptance')
    if acceptance:
        from contract_share import acceptance_settings
    mission_stop = threading.Event()
    mission_thread = None
    mission_retry_at = 0
    try:
        while owner_alive(owner):
            try:
                if json.loads((directory/'bridge_stop.json').read_text()).get('owner_pid')==owner:break
            except (OSError,ValueError):pass
            if enabled('missions') and (mission_thread is None or not mission_thread.is_alive()) and time.monotonic() >= mission_retry_at:
                from mission_log_service import run as run_missions
                mission_thread = threading.Thread(target=run_missions, args=(directory, owner, mission_stop),
                                                  name='SynthScan mission log', daemon=True)
                mission_thread.start()
                mission_retry_at = time.monotonic() + 10
            games=game_process_ids()
            contract_needed = False
            if acceptance:
                prefs = optional_state(directory/'contract_share_preferences.json')
                contract_needed = any(acceptance_settings(prefs).values()) or prefs.get('hide_global_chat') is True
            if games:
                if any(enabled(name) for name in ('people','piracy')) and (top_hud is None or top_hud.poll() is not None):
                    top_hud=start_helper(top_script,'--owner',str(owner),native=native)
                if contract_needed and (contract_helper is None or contract_helper.poll() is not None):
                    contract_helper=start_helper('contract_share_helper.py','--owner',str(owner),'--watch',native=native)
            else:
                if top_hud and top_hud.poll() is None:
                    top_hud.terminate()
                if contract_helper and contract_helper.poll() is None:
                    send_signal('contract-share-stop')
            service.game_pids=sorted(games)
            try:
                # Refresh the join before applying a command tagged by the UI.
                state=service.tick(bool(games))
                ran_cmd=False
                command=directory/'workspace_command.json'
                if command.exists():
                    try:
                        cmd_obj=json.loads(command.read_text(encoding='utf-8'))
                        if cmd_obj.get('action')=='dismiss_welcome':
                            play_history.dismiss_welcome();service.note='Welcome notice dismissed.'
                        else:
                            service.command(cmd_obj);ran_cmd=True
                    except (ValueError,KeyError,TypeError,OSError) as exc:service.note=str(exc)
                    command.unlink(missing_ok=True)
                quest_command=directory/'questing_command.json'
                if quest_command.exists():
                    value=read_shared_json(quest_command) or {}
                    if value.get('action')=='next' and value.get('owner_pid')==owner:
                        quests.next_contract();ran_cmd=True
                    quest_command.unlink(missing_ok=True)
                if service.diary_commands():ran_cmd=True
                if ran_cmd:state=service.tick(bool(games))
                state['game_pids']=sorted(games);state['owner_pid']=owner
                hud_map=state.get('hud_state')
                if isinstance(hud_map,dict):
                    if not telemetry.prefs.get('show_hud_fps',True):
                        hud_map.pop('client_fps',None)
                        if isinstance(hud_map.get('metric_meta'),dict):hud_map['metric_meta'].pop('client_fps',None)
                    if not telemetry.prefs.get('show_hud_net_rtt',True):
                        hud_map.pop('ping_ms',None)
                        if isinstance(hud_map.get('metric_meta'),dict):hud_map['metric_meta'].pop('ping_ms',None)
                state['menu_status']=menu_status.view(spawn_state=spawn_service.view(jurisdiction=state.get('jurisdiction'),location=str(state.get('location') or ''),connected=bool(state.get('session_token'))))
                if not publish_json(directory/'session_ribbon.json',ribbon_snapshot(state)):
                    logging.warning('Server ribbon publication delayed; previous snapshot retained')
                try:state['data_updates']=updates.tick(game_running=bool(games))
                except Exception:logging.exception('Data update check failed; HUD collection continues')
                finder_services.current_patch=updates.local.get('patch','')
                inbox=directory/'fabricator_scan_inbox.json'
                state['review_revision']=inbox.stat().st_mtime if inbox.exists() else 0
                quest_settings=optional_state(directory/'native_settings.json')
                desktop=optional_state(directory/'home_status.json')
                pirate_mode=quest_settings.get('hud_mode')=='piracy' or (desktop.get('owner_pid')==owner and desktop.get('visible') and desktop.get('active_page')=='hud_piracy')
                state['piracy_watch']=piracy.tick(pirate_mode,state.get('session_token')) if piracy else {}
                state['flight']=state['piracy_watch'].get('flight',{})
                pirate_command=directory/'piracy_command.json'
                if pirate_command.exists():
                    value=read_shared_json(pirate_command) or {}
                    action=value.get('action')
                    if piracy and value.get('owner_pid')==owner and 0<=time.time()-value.get('at',0)<15 and (pirate_mode or str(action).startswith('piracy_')):
                        piracy.command(action,value,time.time())
                        state['piracy_watch']=piracy.tick(pirate_mode,state.get('session_token'))
                        state['flight']=state['piracy_watch'].get('flight',{})
                    pirate_command.unlink(missing_ok=True)
                from installation import RELEASE
                # Reputation labels are a background feature in every HUD mode,
                # including the development app used before packaging.
                state['questing']=quests.tick(True,bool(games))
                try:
                    if enabled('synthstrings') or enabled('missions'):
                        service.overview.reputation(read_shared_json(directory/'reputation_snapshot.json',limit=2*1024*1024))
                        ms_snap=read_shared_json(directory/'mission_service_snapshot.json',limit=2*1024*1024)
                        if isinstance(ms_snap,dict) and isinstance(ms_snap.get('wallet'),dict):
                            service.overview.wallet(ms_snap['wallet'])
                except (OSError,ValueError,TypeError):pass
                if not instance_running('watcher'):launcher_activity.update(launcher_process_ids(),games)
                strings_guard.tick()
                spawn_service.maybe_refresh(game_running=bool(games),location=str(state.get('location') or ''))
                menu_status.maybe_refresh(game_running=bool(games),in_server=bool(state.get('session_token')))
                service.overview.reconcile_refinery()
                state['home']=service.overview.view(quests.balance_names,quests.scopes,flight_state=state.get('flight'));service.overview.save()
                if not enabled('mining_tools'):state['home']['refinery_notice']=''
                state['home']['synthstrings']=strings_view(directory,games) if enabled('synthstrings') else {}
                state['home']['spawn']=spawn_service.view(jurisdiction=state.get('jurisdiction'),location=str(state.get('location') or ''),connected=bool(state.get('session_token')))
                state['menu_status']=menu_status.view(spawn_state=state['home']['spawn'])
                welcome_info=play_history.update(game_dir=Path(service.reader.log_path).parent,session_started_at=(service.overview.data.get('current') or {}).get('started_at'),game_running=bool(games))
                state['home']['player_welcome']={k:welcome_info.get(k) for k in ('active','message','previous_patch','current_patch','previous_at','days_away')}
                state['home']['game_patch']=welcome_info.get('resolved_patch') or {}
                if desktop.get('owner_pid') == owner and desktop.get('visible') and enabled('blueprints'):
                    try:
                        kk_file=directory/'knick_knacks_state.json'
                        bp_file=directory/'owned_blueprints.txt'
                        bls_file=directory/'blueprint_library_snapshot.json'
                        sig=(kk_file.stat().st_mtime_ns if kk_file.exists() else 0,
                             bp_file.stat().st_mtime_ns if bp_file.exists() else 0,
                             bls_file.stat().st_mtime_ns if bls_file.exists() else 0,
                             bool((directory/'crafting_availability.json').exists()))
                        if sig!=getattr(service,'_craft_avail_sig',None):
                            from craft_planner import write_availability
                            if write_availability(directory) is not None:
                                service._craft_avail_sig=sig
                    except Exception:logging.exception('Craft availability update failed')
                blueprint_texts.tick()
                rep_view=reputation_view(directory,time.time(),state) if enabled('synthstrings') or enabled('missions') else {}
                if rep_notices.consume(rep_view,games):rep_notice='restart:'+','.join(map(str,sorted(games)))
                state['reputation_notice']=rep_notice if rep_view.get('state')=='restart' else ''
                state['fps_permission_required']=bool(games and not read_client_fps(time.time()))
                now_tick=time.time()
                live_frames=read_client_fps(now_tick,current_pids=set(games)) if games else None
                live_ping=read_network_ping(service.reader,now_tick) if state.get('session_token') else None
                frames_raw=optional_state(LIVE_FRAMES)
                net_raw=optional_state(LIVE_NETWORK)
                frame_status=str(frames_raw.get('presentmon') or frames_raw.get('status') or '') if now_tick-float(frames_raw.get('written_at') or 0)<=5 else ''
                net_status=str(net_raw.get('network_rtt') or net_raw.get('status') or '') if now_tick-float(net_raw.get('written_at') or 0)<=5 else ''
                if not frame_status and instance_running('native-timing'):frame_status='waiting_for_game' if not games else 'starting'
                if not net_status and instance_running('network-probe'):net_status='waiting_for_game' if not games else 'starting'
                companion_snap=optional_state(directory/'companion_state.json')
                shard_members=len(companion_snap.get('rows') or []) if companion_snap.get('session_token') and companion_snap.get('session_token')==state.get('session_token') and companion_snap.get('roster_at') else None
                telemetry_cmd=directory/'telemetry_command.json'
                if telemetry_cmd.exists():
                    tcmd=read_shared_json(telemetry_cmd) or {}
                    taction=str(tcmd.get('action') or '')
                    if tcmd.get('owner_pid')==owner and 0<=now_tick-float(tcmd.get('at') or 0)<20:
                        if taction=='telemetry_save_passphrase':
                            phrase=str(tcmd.get('passphrase') or '').strip()
                            if phrase:
                                save_passphrase(directory,phrase)
                                telemetry._action_note='Game Telemetry passphrase saved with Windows user protection.'
                            else:
                                telemetry._action_note='Passphrase was empty; nothing was saved.'
                        elif taction=='telemetry_setup_auto':
                            telemetry._action_note='Requesting Windows administrator approval for one-time telemetry setup…'
                            start_helper('native_control.py','--setup-telemetry',str(owner),native=native)
                            telemetry._last_task_check=0.0
                        elif taction=='telemetry_start_session':
                            telemetry._action_note='Starting telemetry helper (FPS + Network RTT)…'
                            start_helper('native_control.py','--telemetry',str(owner),native=native)
                        elif taction=='telemetry_reset':
                            telemetry.ledger.reset()
                            telemetry.session_by_location.clear();telemetry.session_by_activity.clear();telemetry.session_by_ship.clear()
                            telemetry._action_note='Telemetry comparison history cleared.'
                        elif taction=='telemetry_log_change':
                            try:
                                change=change_journal.add_change(
                                    str(tcmd.get('setting') or ''), str(tcmd.get('before') or ''),
                                    str(tcmd.get('after') or ''), str(tcmd.get('note') or ''),
                                    at=now_tick, patch=str(updates.local.get('patch') or ''))
                                telemetry._action_note=f"Logged {change['setting']}: {change['before'] or 'unknown'} → {change['after']}."
                            except ValueError as exc:
                                telemetry._action_note=str(exc)
                        elif taction=='telemetry_export':
                            export_path=Path(str(tcmd.get('path') or (directory/'telemetry_export.csv')))
                            export_path.write_text(telemetry.ledger.export_csv(),encoding='utf-8')
                            telemetry._last_export=str(export_path)
                            telemetry._action_note=f'Exported CSV to {export_path.name}'
                        elif taction=='telemetry_set_pref':
                            telemetry.set_preference(str(tcmd.get('key') or ''),tcmd.get('value'))
                        elif taction=='telemetry_clear_crashes':
                            telemetry.crashes.clear()
                            telemetry._action_note='Crash history cleared.'
                        elif taction=='telemetry_rescan_crashes':
                            telemetry.crashes.scan(force=True)
                            telemetry._action_note='Crash logs rescanned.'
                        elif taction=='telemetry_stop_helper':
                            helper_autostart_done=True
                            stop_sig=directory.parent/'network-research'/'stop-live-network'
                            stop_sig.parent.mkdir(parents=True,exist_ok=True)
                            stop_sig.write_text(str(now_tick),encoding='utf-8')
                            telemetry._action_note='Telemetry helper stopped for this session.'
                    telemetry_cmd.unlink(missing_ok=True)
                else:
                    tcmd=None
                if games and not helper_autostart_done and telemetry._task_installed:
                    helper_autostart_done=True
                    if not instance_running('network-probe'):
                        try:launch_scheduled_helper()
                        except Exception:logging.exception('Could not auto-start scheduled telemetry helper')
                ctrl_status=optional_state(directory/'control_status.json')
                if ctrl_status and 0<=now_tick-float(ctrl_status.get('at') or 0)<12:
                    telemetry._action_note=str(ctrl_status.get('message') or ctrl_status.get('error') or telemetry._action_note)
                if time.time()-float(state.get('written_at') or 0)>1.5:
                    state['written_at']=time.time()
                    publish_json(directory/'session_ribbon.json',ribbon_snapshot(state))
                telem_state=telemetry.tick(
                    game_pids=sorted(games),
                    session_token=state.get('session_token'),
                    is_loading=bool(state.get('is_loading_screen')),
                    location=str(state.get('location') or ''),
                    jurisdiction=str((state.get('jurisdiction') or {}).get('label') or ''),
                    shard_name=str(state.get('game_shard_name') or state.get('shard_name') or ''),
                    region=str(state.get('region') or ''),
                    flight=state.get('flight') or {},
                    frames=live_frames,
                    ping=live_ping,
                    shard_group_members=shard_members,
                    patch=str(updates.local.get('patch') or ''),
                    now=now_tick,
                    frame_status=frame_status,
                    network_status=net_status,
                )
                sample=telem_state['timeline'][-1] if telem_state['timeline'] else {'t':now_tick}
                change_journal.record_sample(sample, bool(games), str(updates.local.get('patch') or ''))
                change_journal.observe_crashes(telemetry.crashes.crashes)
                telem_state['comparison'].update(change_journal.summary())
                if state.get('session_token'):
                    service.sessions.record_pc_sample(telem_state.get('live') or {}, observed_at=now_tick)
                if tcmd and tcmd.get('action')=='telemetry_snapshot' and tcmd.get('owner_pid')==owner:
                    snap_point=telem_state['timeline'][-1] if telem_state['timeline'] else {'t':now_tick}
                    telemetry.ledger.add_snapshot(str(tcmd.get('label') or ''),snap_point,patch=str(updates.local.get('patch') or ''))
                    telemetry._action_note='Benchmark snapshot recorded.'
                    telem_state['comparison']=telemetry.ledger.summary()
                    telem_state['comparison'].update(change_journal.summary())
                    telem_state['sources']['action_note']=telemetry._action_note
                hud_map=state.get('hud_state')
                if isinstance(hud_map,dict):
                    if not telemetry.prefs.get('show_hud_fps',True):
                        hud_map.pop('client_fps',None)
                        if isinstance(hud_map.get('metric_meta'),dict):hud_map['metric_meta'].pop('client_fps',None)
                    if not telemetry.prefs.get('show_hud_net_rtt',True):
                        hud_map.pop('ping_ms',None)
                        if isinstance(hud_map.get('metric_meta'),dict):hud_map['metric_meta'].pop('ping_ms',None)
                publish_json(directory/'telemetry_state.json',telem_state)
                if time.time()-float(state.get('written_at') or 0)>0.5:
                    state['written_at']=time.time()
                    publish_json(directory/'session_ribbon.json',ribbon_snapshot(state))
                if not publish_json(directory/'session_state.json',state):logging.warning('Session snapshot is temporarily locked; consumers will expire the old reading')
            except Exception:
                logging.exception('Native bridge tick failed')
            time.sleep(1)
    except BaseException:
        logging.exception('Native bridge exited with fatal error')
        raise
    finally:
        mission_stop.set()
        if mission_thread:
            mission_thread.join(timeout=2)
        logging.info('Native bridge stopping owner_alive=%s',owner_alive(owner))
        telemetry.close()
        launcher_activity.close()
        strings_guard.close()
        send_signal('contract-share-stop')
        if piracy:piracy.close()
        finder_services.close()
        updates.close()
        quests.close()
        service.close()
        if top_hud and top_hud.poll() is None:top_hud.terminate();top_hud.wait(timeout=5)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--data-dir',required=True);parser.add_argument('--owner',type=int,required=True)
    parser.add_argument('--native',type=Path)
    args=parser.parse_args();run(args.data_dir,args.owner,args.native)
