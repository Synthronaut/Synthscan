"""Original top ribbon, fed read-only by the native app's session service."""
import argparse,json,logging,math,os,time
from pathlib import Path
from telemetry_core import SHARD_RE

def server_hud_enabled(settings):
    # show_hud belongs to the pop-out; the server ribbon has its own setting.
    return bool(settings.get('session_strip',True))

def hud_state(snapshot,owner,now):
    stamp=snapshot.get('written_at',0)
    if snapshot.get('owner_pid')!=owner or not isinstance(stamp,(int,float)) or not math.isfinite(stamp) or not 0<=now-stamp<4:
        return dict(connection_status='unavailable',callsign='SESSION SERVICE UNAVAILABLE',session_token=None)
    source=dict(snapshot.get('hud_state') or {})
    full=snapshot.get('full_shard_id','');match=SHARD_RE.fullmatch(full)
    # Star Citizen 5.0 can keep the local telemetry stream alive while the
    # legacy Game.log session marker is briefly absent.  The protobuf stream
    # explicitly reports IN_GAME and the full shard identity in that case, so
    # the ribbon can remain truthful instead of falling back to MAIN MENU.
    sc_telem=snapshot.get('sc_telemetry') if isinstance(snapshot.get('sc_telemetry'),dict) else {}
    telemetry_in_game=bool(sc_telem.get('connected') and int(sc_telem.get('game_state') or 0)==3 and sc_telem.get('shard_id'))
    if not match and telemetry_in_game:
        full=str(sc_telem.get('shard_id'))
        match=SHARD_RE.fullmatch(full)
        source.setdefault('server_fps', sc_telem.get('server_fps'))
        source.setdefault('client_fps', sc_telem.get('client_fps'))
        source.setdefault('ping_ms', sc_telem.get('ping_ms'))
    source.update(session_token=snapshot.get('session_token'),full_shard_id=full,
                  shard_id=match.groups()[-1] if match else '--',
                  region_display=snapshot.get('region','--'),shard_name_source=snapshot.get('shard_name_source'),callsign=snapshot.get('game_shard_name') or snapshot.get('shard_name','MAIN MENU'),
                  hop_status=snapshot.get('hop',''),location_display=snapshot.get('location') or '--',
                  menu_status=snapshot.get('menu_status') or {},
                  connection_status='connected' if (snapshot.get('session_token') or telemetry_in_game) else ('game_closed' if not snapshot.get('game_pids') else 'main_menu'))
    if telemetry_in_game and not source.get('session_token'):
        source['session_token']='telemetry:'+full
        source['full_shard_id']=full
        source['shard_id']=match.groups()[-1] if match else str(sc_telem.get('shard_id'))
        current_callsign=str(source.get('callsign') or '')
        source['callsign']=sc_telem.get('shard_name') or (current_callsign if current_callsign.upper() not in ('MAIN MENU','AWAITING TELEMETRY') else 'SHARD '+source['shard_id'])
        for key in ('server_fps','client_fps','ping_ms'):
            if sc_telem.get(key) is not None: source[key]=sc_telem[key]
        matching=[row for row in (snapshot.get('sessions') or []) if isinstance(row,dict) and row.get('full_shard_id')==full]
        if matching:
            tel=(matching[0].get('telemetry') or {})
            source['server_fps_avg']=tel.get('avg_sfps')
            source['server_fps_samples']=tel.get('sfps_samples',0)
    observation=snapshot.get('shard_observation') or {}
    source['shard_observation']=observation if snapshot.get('session_token') and observation.get('full_shard_id')==full else {}
    for key,ttl in [('client_fps',2.9),('ping_ms',4.0)]:
        metadata=(source.get('metric_meta') or {}).get(key) or {}
        age=now-metadata.get('observed_at',0)
        if not -.25<=age<=ttl:source.pop(key,None)
    return source


class RibbonSessionState:
    """Retain labelled identity briefly, never stale live metrics or a join claim."""
    def __init__(self):
        self.last=None

    def update(self,snapshot,owner,now,game_pids=None):
        state=hud_state(snapshot,owner,now)
        if state['connection_status']!='unavailable':
            self.last=dict(snapshot) if state.get('session_token') and SHARD_RE.fullmatch(snapshot.get('full_shard_id','')) else None
            return state
        previous=self.last
        if not previous:return state
        # An owner change, process restart, clock reversal, newer contradictory
        # lifecycle observation or a long outage must not retain a former shard.
        age=now-previous['written_at']
        changed=(isinstance(snapshot.get('written_at'),(int,float)) and snapshot['written_at']>previous['written_at'] and
                 (snapshot.get('session_token')!=previous.get('session_token') or snapshot.get('full_shard_id')!=previous.get('full_shard_id')))
        same_game=bool(game_pids) and set(game_pids)==set(previous.get('game_pids',[]))
        if snapshot.get('owner_pid',owner)!=owner or changed or not same_game or not 0<=age<30:
            self.last=None
            return state
        confirmed=hud_state(previous,owner,previous['written_at'])
        retained={key:confirmed[key] for key in ('callsign','shard_id','full_shard_id','region_raw','region_display','hop_status','shard_observation') if key in confirmed}
        retained.update(connection_status='refreshing',session_token=None,last_known_identity=True,
                        feed_status='UPDATING · LAST KNOWN SHARD',feed_age_seconds=age)
        return retained

class CalmRibbonTelemetry:
    """Rate-limit and smooth fast-changing metrics for a stable ribbon."""

    LIVE_KEYS = ('client_fps', 'ping_ms', 'server_fps')
    DEADBANDS = {'client_fps': 3.0, 'ping_ms': 3.0, 'server_fps': 1.0}

    def __init__(self, refresh_seconds=5.0, hold_seconds=9.0):
        self.refresh_seconds = float(refresh_seconds)
        self.hold_seconds = float(hold_seconds)
        self._last_sample_at = 0.0
        self._session_key = None
        self._settled = {}
        self._seen_at = {}

    def apply(self, state, now, show_fps=True, show_rtt=True):
        out = dict(state or {})
        conn = out.get('connection_status')
        token = out.get('session_token')
        is_connected = bool(token or out.get('last_known_identity'))
        session_key = (conn, token or out.get('full_shard_id'))
        if session_key != self._session_key:
            was_connected = bool(self._session_key and (self._session_key[1] or self._session_key[0] == 'connected'))
            if conn in ('main_menu', 'game_closed', 'unavailable') and not is_connected:
                self._settled.clear()
                self._seen_at.clear()
            elif not was_connected:
                self._settled.clear()
                self._seen_at.clear()
            self._session_key = session_key
            self._last_sample_at = 0.0

        pref_off = set()
        if not show_fps:
            pref_off.add('client_fps')
            out.pop('client_fps', None)
        if not show_rtt:
            pref_off.add('ping_ms')
            out.pop('ping_ms', None)
        for key in pref_off:
            self._settled.pop(key, None)
            self._seen_at.pop(key, None)

        if conn == 'unavailable':
            self._settled.clear()
            self._seen_at.clear()
            return out

        interval_elapsed = (self._last_sample_at <= 0.0) or (now - self._last_sample_at >= self.refresh_seconds)
        first_seen_any = any(key not in self._settled and out.get(key) is not None for key in self.LIVE_KEYS)
        if interval_elapsed or first_seen_any:
            for key in self.LIVE_KEYS:
                if key in pref_off:
                    continue
                val = out.get(key)
                if val is not None:
                    val_f = float(val)
                    if key in ('client_fps', 'ping_ms'):
                        val_f = float(int(round(val_f)))
                    prev = self._settled.get(key)
                    band = self.DEADBANDS.get(key, 0.0)
                    if prev is None or abs(val_f - prev) >= band:
                        self._settled[key] = val_f
                    self._seen_at[key] = now
            if interval_elapsed:
                self._last_sample_at = now
        else:
            for key in self.LIVE_KEYS:
                if key not in pref_off and out.get(key) is not None and key in self._settled:
                    self._seen_at[key] = now

        for key in self.LIVE_KEYS:
            if key in pref_off:
                continue
            if conn == 'refreshing' or (not is_connected and key != 'client_fps'):
                self._settled.pop(key, None)
                self._seen_at.pop(key, None)
                continue
            if key in self._settled:
                seen_at = self._seen_at.get(key, 0.0)
                if now - seen_at <= self.hold_seconds:
                    out[key] = self._settled[key]
                else:
                    self._settled.pop(key, None)
                    self._seen_at.pop(key, None)
        return out


def stabilize_ribbon_width(raw_width, current_stable, mode_changed, *, connected=True, step=64):
    """Keep one stable compact-ribbon canvas; telemetry/menu transitions never reflow it."""
    if not raw_width or raw_width <= 0:
        return current_stable
    # The ribbon contains optional telemetry, alerts, and history controls.
    # Resetting the width on a connection transition made the whole window
    # jump. Keep a single floor for both states and only ever grow if content
    # genuinely needs more room.
    floor_w = 1280
    target = max(floor_w, int(raw_width))
    quant_w = ((target + step - 1) // step) * step
    if not current_stable or quant_w > current_stable:
        return quant_w
    return current_stable


def main():
    started_at=time.time()
    p=argparse.ArgumentParser();p.add_argument('--owner',type=int,required=True);args=p.parse_args()
    from app_lifecycle import SingleInstance
    from app_lifecycle import game_process_ids
    lock=SingleInstance('native-top-hud')
    if not lock.acquired:return
    from installation import PROFILE as DATA
    from app_lifecycle import owner_alive
    from telemetry_ipc import read_shared_json
    logging.basicConfig(filename=DATA/'top_hud.log',level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    import ctypes,tkinter as tk,tkinter.font as tkfont
    from config import load_config
    from hud_controller import TopTelemetryHUD
    from hud_controller import game_window_rect
    from hud_controller import get_monitor_by_id
    from activity_hud import ActivityButton,ActivityQuickControls
    from feature_modules import enabled as feature_enabled
    from region_history_hud import RegionHistory,NotificationHistory
    from interdiction_watch import AlertGate,piracy_alerts_enabled
    from menu_hud_overlay import MainMenuOverlay
    try:ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except OSError:pass
    class ReadOnlyHistory:
        snapshot={}
        def get_last_visited(self):
            from telemetry_core import timestamp
            sessions=self.snapshot.get('sessions',[])
            last=max(sessions,key=lambda s:timestamp(s.get('joined_at')) or 0,default=None)
            return dict(last,name=last.get('server_name')) if last else None
    class Ribbon(TopTelemetryHUD):
        def __init__(self,master):
            # Initialize presentation only: no second log/history/OCR writer.
            self.master=master;self.cfg=load_config();self.game_monitor=int(self.cfg.get('game_monitor',1))
            self.enabled=True;self.opacity=float(self.cfg.get('top_hud_opacity',.7));self.layout='ribbon';self.scale=1.
            self.position=dict(x=.5,y=0)
            self.server_bar_locked=True
            try:
                preferences=read_shared_json(DATA/'ribbon_position.json')
                self.position.update(preferences.get('hud_position',{}))
                self.server_bar_locked=bool(preferences.get('locked',True))
            except (OSError,ValueError,TypeError):pass
            self.editing=False;self.mining=None;self.rock=None;self.mining_enabled=False
            self._drag_origin=None;self._redraw_job=None;self.compact=bool(self.cfg.get('top_hud_compact',True))
            self.BAR_HEIGHT=24 if self.compact else 28;self._content_width=None;self._stable_width=None;self._last_conn_mode=None;self._last_bounds=None
            self.state={};self._last_rendered_key=None
            self.bar_win=None;self.bar_canvas=None;self.shard_tracker=ReadOnlyHistory()
            self.font=tkfont.Font(root=master,family='Consolas',size=9,weight='bold');self._init_windows()
        def _drag_start(self,event):
            from overlay_input import input_blocked
            if not input_blocked(self):super()._drag_start(event)
        def _drag_move(self,event):
            from overlay_input import input_blocked
            if not input_blocked(self):super()._drag_move(event)
        def _drag_end(self,event):
            from overlay_input import input_blocked
            if input_blocked(self):self._drag_origin=None;return
            super()._drag_end(event)
        def _canvas_resized(self,event):
            if (getattr(event,'width',None),getattr(event,'height',None))==(self.bar_width,self.BAR_HEIGHT) and self._last_rendered_key is not None:
                return
            super()._canvas_resized(event)
        def _place_bar(self):
            prev_geom=getattr(self,'_last_geometry',None)
            super()._place_bar()
            bounds=game_window_rect() or get_monitor_by_id(self.game_monitor)
            bounds_key=(bounds.get('left'),bounds.get('top'),bounds.get('width'),bounds.get('height')) if isinstance(bounds,dict) else None
            if prev_geom==getattr(self,'_last_geometry',None) and bounds_key==getattr(self,'_last_bounds',None):
                return
            self._last_bounds=bounds_key
            button=getattr(self,'activity_button',None)
            if button:button.follow(self,bounds)
            history=getattr(self,'region_history',None)
            if history:history.follow(self,bounds)
            notice_hist=getattr(self,'notification_history',None)
            if notice_hist:notice_hist.follow(self,bounds)
        def _save_preferences(self, changes):
            from telemetry_ipc import publish_json
            try:preferences=read_shared_json(DATA/'ribbon_position.json')
            except (OSError,ValueError):preferences={}
            preferences.update(changes);publish_json(DATA/'ribbon_position.json',preferences)
        def _sync_visibility(self):
            # Placement input must not override the player's show/hide setting.
            editing=self.editing;self.editing=False
            try:super()._sync_visibility()
            finally:self.editing=editing
        def close(self):
            if self._redraw_job:self.bar_canvas.after_cancel(self._redraw_job)
            self.bar_win.destroy()
        def render_bar(self):
            if getattr(self,'layout','ribbon')=='panel':
                super().render_bar();return
            if self.state.get('connection_status')=='unavailable':
                if getattr(self,'_last_rendered_key',None)!=('unavailable',self.bar_width):
                    self.bar_canvas.delete('all');self.bar_canvas.create_rectangle(0,0,self.bar_width,self.BAR_HEIGHT,fill='#070a0f',outline='#1e293b')
                    self.bar_canvas.create_text(12,self.BAR_HEIGHT//2,anchor='w',text='SERVER INFORMATION UNAVAILABLE · waiting for session service',fill='#62ccff',font=('Consolas',9,'bold'))
                    self._last_rendered_key=('unavailable',self.bar_width)
                return
            conn_connected=bool(self.state.get('session_token') or self.state.get('last_known_identity'))
            mode_changed=conn_connected!=self._last_conn_mode
            self._last_conn_mode=conn_connected
            if self.compact and self._stable_width and not mode_changed:
                self._content_width=self._stable_width
            from hud_appearance import render_original_bar
            render_original_bar(self)
            raw_w=self._content_width
            if raw_w and self.compact:
                self._stable_width=stabilize_ribbon_width(raw_w,self._stable_width,mode_changed,connected=conn_connected)
                self._content_width=self._stable_width
            if self.compact and self.bar_win and self._content_width and self._content_width!=self.bar_width and getattr(self,'_visible',False):
                self._place_bar()
                if self._redraw_job:
                    self.bar_canvas.after_cancel(self._redraw_job);self._redraw_job=None
                render_original_bar(self)
                if raw_w:self._content_width=self._stable_width or raw_w
    class SilentVisual:
        shown=0
        def update(self,*args,**kwargs):pass
        def consume(self,*args,**kwargs):return []
    root=tk.Tk();root.withdraw();ribbon=Ribbon(root);gate=AlertGate(started_at);alert=SilentVisual();activity=ActivityButton(root,DATA,args.owner);collapse=ActivityQuickControls(root,DATA,args.owner);ribbon.activity_button=activity
    menu_overlay=MainMenuOverlay(root)
    from memory_recovery_hud import MemoryRecoveryButton
    memory_recovery=MemoryRecoveryButton(root,DATA,args.owner)
    ribbon.memory_recovery=memory_recovery
    if feature_enabled('piracy'):
        from snare_alert_ui import SnareAlertWindow
        alert=SnareAlertWindow(root,game_window_rect)
    companion_gate=companion_toast=SilentVisual()
    banner_anim=None
    if feature_enabled('people'):
        from companion_toasts import NoticeGate,CompanionToast,RibbonBannerAnimator
        companion_gate=NoticeGate(started_at);companion_toast=CompanionToast(root,lambda: game_window_rect() or get_monitor_by_id(getattr(ribbon,'game_monitor',0)))
        banner_anim=RibbonBannerAnimator()
    session_view=RibbonSessionState();calm_telemetry=CalmRibbonTelemetry();cached_settings={};cached_telem_prefs={};last_feed_status=None;anim_job=None
    def callback_error(kind,value,traceback):
        logging.error('HUD input callback failed',exc_info=(kind,value,traceback))
    root.report_callback_exception=callback_error
    history=RegionHistory(root) if feature_enabled('server_history') else None
    if history:ribbon.region_history=history
    def send_clear_notices():
        from telemetry_ipc import publish_json
        import uuid
        cmd_dir=DATA/'companion_commands';cmd_dir.mkdir(exist_ok=True)
        cid='dismiss_'+uuid.uuid4().hex[:12]
        publish_json(cmd_dir/f'{cid}.json',dict(id=cid,action='dismiss_notices',owner_pid=args.owner,at=time.time(),session_token=ribbon.state.get('session_token')))
        ribbon.notifications_history=[]
        ribbon.render_bar()
    def _ribbon_anchor_rect():
        if not getattr(ribbon, '_visible', False):
            return None
        import re as _re
        m = _re.fullmatch(r'(\d+)x(\d+)([+-]\d+)([+-]\d+)', ribbon._last_geometry or '')
        if not m:
            return None
        return (int(m[3]), int(m[4]), int(m[1]), int(m[2]))

    def trigger_replay(sample_event):
        if companion_toast:
            companion_toast.update(
                [sample_event],
                True,
                time.time(),
                ribbon.state.get('session_token'),
                anchor_geometry=_ribbon_anchor_rect(),
            )
    notice_history=NotificationHistory(root,DATA,args.owner,on_replay=trigger_replay,on_clear=send_clear_notices,on_read_state=ribbon.render_bar) if feature_enabled('people') else None
    if notice_history:ribbon.notification_history=notice_history
    def schedule_banner_anim():
        nonlocal anim_job
        if not banner_anim:return
        if anim_job is not None:
            try:root.after_cancel(anim_job)
            except Exception:pass
            anim_job=None
        now_t=time.time()
        companion_enabled=bool(ribbon.enabled and (game_window_rect() or ribbon._visible) and not getattr(ribbon,'hide_hud_alerts',False))
        ribbon.banner_state=banner_anim.step(now_t,ribbon.state.get('session_token'),companion_enabled)
        ribbon.render_bar()
        bounds=game_window_rect() or get_monitor_by_id(ribbon.game_monitor)
        if history:history.follow(ribbon,bounds)
        if notice_history:notice_history.follow(ribbon,bounds)
        if banner_anim.active():
            delay=16 if ribbon.banner_state.get('phase') in ('scrolling_in','scrolling_out') else 80
            anim_job=root.after(delay,schedule_banner_anim)
    def protected_now():
        from overlay_input import foreground_process_id,protect_game_input
        return protect_game_input(foreground_process_id(),{os.getpid(),args.owner},bool(game_window_rect()))
    ribbon.input_guard=protected_now
    # The region arrow/popup and notifications arrow/popup are explicit controls,
    # like HUD +/-. Keep their non-activating click handling available while the
    # ribbon body is passive.
    if history:
        for control in (history,history.window,history.popup):control.input_guard=lambda:False
    if notice_history:
        for control in (notice_history,notice_history.window,notice_history.popup):control.input_guard=lambda:False
    def protect_input():
        from overlay_input import set_passthrough
        protected=protected_now()
        if history:history.input_protected=False
        if notice_history:notice_history.input_protected=False
        api=ctypes.windll.user32
        from ctypes import wintypes as w
        api.GetParent.argtypes=[w.HWND];api.GetParent.restype=w.HWND
        bar_hwnd=api.GetParent(ribbon.bar_win.winfo_id()) or ribbon.bar_win.winfo_id()
        set_passthrough(bar_hwnd,protected)
        interactive_hwnds=((history.hwnd,history.popup_hwnd) if history else ())+((notice_history.hwnd,notice_history.popup_hwnd) if notice_history else ())+(activity.hwnd,collapse.hwnd,memory_recovery.hwnd)
        for hwnd in interactive_hwnds:set_passthrough(hwnd,False)
        return protected
    def poll():
        nonlocal last_feed_status
        if not owner_alive(args.owner):root.destroy();return
        protected=protect_input()  # independent of snapshot/JSON parsing failures
        try:
            try:
                path=DATA/'session_ribbon.json'
                snapshot=read_shared_json(path if path.exists() else DATA/'session_state.json',limit=8*1024*1024)
                if not isinstance(snapshot,dict):raise ValueError('Invalid session snapshot')
            except (OSError,ValueError):snapshot={}
            try:cached_settings.update(read_shared_json(DATA/'native_settings.json'))
            except (OSError,ValueError,TypeError):pass
            settings=cached_settings;now=time.time()
            games=None
            if hud_state(snapshot,args.owner,now)['connection_status']=='unavailable':
                try:games=game_process_ids()
                except OSError:games=None
            raw_state=session_view.update(snapshot,args.owner,now,games)
            try:cached_telem_prefs.update(read_shared_json(DATA/'telemetry_preferences.json'))
            except (OSError,ValueError,TypeError):pass
            ribbon.state=calm_telemetry.apply(raw_state,now,show_fps=bool(cached_telem_prefs.get('show_hud_fps',True)),show_rtt=bool(cached_telem_prefs.get('show_hud_net_rtt',True)))
            feed_status=ribbon.state.get('connection_status')
            if feed_status!=last_feed_status:
                logging.info('Session ribbon feed: %s',feed_status);last_feed_status=feed_status
            history_snapshot=snapshot
            if ribbon.state.get('last_known_identity'):history_snapshot=dict(session_view.last,session_token=None)
            ribbon.shard_tracker.snapshot=history_snapshot
            if history:history.snapshot=history_snapshot
            ribbon.enabled=server_hud_enabled(settings)
            editable=not ribbon.server_bar_locked and not protected
            if ribbon.editing!=editable:ribbon.set_editing(editable)
            try:auto_prefs=read_shared_json(DATA/'contract_share_preferences.json')
            except (OSError,ValueError,TypeError):auto_prefs={}
            hide_hud_alerts=bool(auto_prefs.get('hide_hud_alerts',False)) if isinstance(auto_prefs,dict) else False
            ribbon.hide_hud_alerts=hide_hud_alerts
            try:companion_snapshot=read_shared_json(DATA/'companion_alerts.json',limit=65536)
            except (OSError,ValueError):companion_snapshot={}
            alert_snapshots=[]
            for alert_name in ('career_alerts.json','blueprint_alerts.json'):
                try:alert_snapshots.append(read_shared_json(DATA/alert_name,limit=65536) or {})
                except (OSError,ValueError):alert_snapshots.append({})
            extra_notice_events=[event for alert in alert_snapshots if isinstance(alert,dict) and alert.get('owner_pid')==args.owner
                                 for event in alert.get('events',[]) if isinstance(event,dict)]
            base_notice_events=companion_snapshot.get('events',[]) if isinstance(companion_snapshot,dict) and isinstance(companion_snapshot.get('events'),list) else []
            all_notice_events=[] if hide_hud_alerts else list(base_notice_events)+extra_notice_events
            ribbon.notifications_history=all_notice_events
            if notice_history:
                notice_history.events=all_notice_events
                if hide_hud_alerts:
                    notice_history.open=False
                    try:notice_history.window.withdraw();notice_history.popup.withdraw();notice_history.visible=False
                    except Exception:pass
            companion_enabled=False if hide_hud_alerts else bool((ribbon.enabled or settings.get('show_hud',True)) and (game_window_rect() or ribbon._visible))
            companion_events=companion_gate.consume(companion_snapshot,args.owner,ribbon.state.get('session_token'),companion_enabled,now) if not hide_hud_alerts else []
            for alert_snapshot in alert_snapshots:
                if not hide_hud_alerts:
                    companion_events+=companion_gate.consume(alert_snapshot,args.owner,ribbon.state.get('session_token'),companion_enabled,now)
            ribbon.banner_state=None
            companion_toast.update(companion_events,companion_enabled,now,ribbon.state.get('session_token'),anchor_geometry=_ribbon_anchor_rect())
            ribbon._sync_visibility();ribbon.render_bar()
            try:native=read_shared_json(DATA/'native_status.json')
            except (OSError,ValueError):native={}
            bounds=game_window_rect() or get_monitor_by_id(ribbon.game_monitor)
            menu_overlay.update(ribbon.state,game_window_rect(),enabled=bool(settings.get('menu_friends_hud',False) and ribbon.enabled))
            activity.sync(ribbon,native,bounds)
            collapse.sync(ribbon,native,bounds)
            memory_recovery.sync(ribbon,bounds)
            if history:history.follow(ribbon,bounds)
            if notice_history and not hide_hud_alerts:notice_history.follow(ribbon,bounds)
            enabled=feature_enabled('piracy') and piracy_alerts_enabled(settings,bool(game_window_rect()))
            notices=gate.consume(snapshot,args.owner,time.time(),enabled)
            alert.update(notices,ribbon.state.get('session_token'),enabled)
            # The HUD body stays passive; the region dropdown, notifications dropdown
            # and compact controls accept bounded clicks without activating the app.
            protected=protect_input()
            from telemetry_ipc import publish_json
            publish_json(DATA/'top_hud_status.json',dict(at=time.time(),pid=os.getpid(),owner_pid=args.owner,
                        visible=bool(ribbon._visible),geometry=ribbon._last_geometry,input_protected=protected,
                        session_token=ribbon.state.get('session_token'),callsign=ribbon.state.get('callsign'),layout='ribbon',
                        connection_status=feed_status,last_known_identity=bool(ribbon.state.get('last_known_identity')),feed_age_seconds=ribbon.state.get('feed_age_seconds',0),
                        draggable=ribbon.editing,server_bar_locked=ribbon.server_bar_locked,position=ribbon.position,region_history_available=bool(history),region_history_visible=bool(history and history.visible),region_history_open=bool(history and history.open),region_color=(getattr(ribbon,'region_hit',None) or {}).get('color'),region_text=(getattr(ribbon,'region_hit',None) or {}).get('text'),region_last_input=getattr(history,'last_input',None),region_transition=getattr(history,'last_transition',None),region_canvas_size=[history.canvas.winfo_width(),history.canvas.winfo_height()] if history else [],region_geometry=getattr(history,'geometry',None),region_popup_geometry=getattr(history,'popup_rect',None),notice_history_available=bool(notice_history),notice_history_visible=bool(notice_history and notice_history.visible),notice_history_open=bool(notice_history and notice_history.open),banner_phase=(getattr(ribbon,'banner_state',None) or {}).get('phase','idle'),activity_button_visible=activity.visible,activity_button_geometry=activity.geometry,collapse_button_visible=collapse.visible,collapse_button_geometry=collapse.geometry,activity_expanded=native.get('activity_expanded',True),snare_watch_enabled=enabled,snare_alerts_shown=alert.shown))
        except (OSError,ValueError,TypeError,KeyError):
            try:games=game_process_ids()
            except OSError:games=None
            ribbon.state=session_view.update({},args.owner,time.time(),games)
            ribbon.render_bar();alert.update([],None,False)
            companion_toast.update([],False)
            logging.exception('Top HUD refresh failed')
        root.after(250,poll)
    try:poll();root.mainloop()
    finally:menu_overlay.close();lock.close()

if __name__=='__main__':main()
