"""Player-facing setup state; all files belong to this Windows profile."""
import json
import time
from installation import ROOT,PROFILE,game_directory,reference_paths,output_root
from telemetry_ipc import read_shared_json
from reference_catalogs import catalogue_path

def read(path,limit=16384):
    try:return read_shared_json(path,limit=limit) or {}
    except (OSError,ValueError,TypeError):return {}

def version():
    try:return json.loads((ROOT/'release.json').read_text(encoding='utf-8'))['version']
    except (OSError,ValueError,KeyError):return 'development'

def ready():
    try:
        p=reference_paths();result=read_shared_json(PROFILE/'setup_result.json')
        runtime=read_shared_json(ROOT/'dist/native/native_runtime.json')
        return (result.get('app_version')==version() and result.get('build_id')==p['root'].name
                and result.get('complete') is True and runtime.get('workspace')==str(ROOT)
                and read(output_root()/'active_build.json').get('build_id')==p['root'].name
                and (p['root']/'ready.json').exists() and (ROOT/'dist/native/workspace_library.json').exists()
                and catalogue_path(output_root(),'local_game_library.json').exists()
                and json.loads(catalogue_path(output_root(),'local_game_catalog.json').read_text(encoding='utf-8'))['native_provenance'].get('export_schema')==2)
    except (OSError,ValueError,KeyError,TypeError):return False

def reputation_view(directory=PROFILE,now=None,session=None):
    now=time.time() if now is None else now
    if read(directory/'setup_result.json').get('strings_enabled') is False:
        return dict(state='disabled',title='HUD and library ready — SynthStrings is off',detail='Enable SynthStrings for blueprint labels. Reputation numbers require a fresh verified account reading.')
    status=read(directory/'reputation_labels_status.json')
    if session is None:session=read(directory/'session_state.json',limit=8*1024*1024)
    running=bool(session.get('game_pids')) and 0<=now-session.get('written_at',0)<10
    if status.get('source_status')=='stale-cleanup':
        return dict(state='unavailable',title='Current reputation unavailable',
                    detail='The last verified reading is stale. SynthScan removed its old number labels and kept historical records; exact rank and point values stay hidden until a fresh account reading succeeds.')
    if not running:
        return dict(state='waiting',title='Current reputation needs a fresh account reading',
                    detail='Historical reputation records remain saved. SynthScan shows current points only after a fresh verified account response.')
    if not status.get('ok'):
        return dict(state='unavailable',title='Current reputation unavailable',
                    detail=status.get('help','The authenticated reputation service did not provide a fresh verified reading. Historical records remain saved.'))
    if not 0<=now-status.get('at',0)<120:
        return dict(state='unavailable',title='Current reputation unavailable',detail='The last account response is stale. SynthScan will not present it as current; historical records remain saved.')
    if status.get('verified') is not True:
        return dict(state='unavailable',title='Current reputation unavailable',detail='Only a fresh verified account response can be shown as current. Historical records remain saved.')
    if not status.get('names'):
        return dict(state='unavailable',title='No verified corporation balances available',detail='The current response contains no organization balance to display.')
    at_write=set(status.get('written_game_pids',[]))
    current=set(session.get('game_pids',[]))
    pending=not at_write or bool(at_write & current)
    return dict(state='restart' if pending else 'ready',
                title='Your reputation is ready — restart Star Citizen' if pending else 'Your reputation labels are up to date',
                detail=(f"Numbers are prepared for {status['names']} corporation names. Fully exit the game and reopen it when convenient. Logging out alone will not reload the text."
                        if pending else 'The game was started after these labels were written. New reputation changes may require another restart.'),
                written_at=status.get('labels_written_at',0))

def error_message(error):
    if isinstance(error,ValueError) and 'English' in str(error):return str(error)
    if isinstance(error,PermissionError):
        return 'Windows blocked access to the game text folder. Choose Allow game-text access, approve the Windows prompt, then retry.'
    if isinstance(error,FileNotFoundError):
        return 'Star Citizen or a required file could not be found. Use Choose game folder, or finish updating the game in RSI Launcher, then retry.'
    if isinstance(error,OSError) and getattr(error,'winerror',None)==112:
        return 'There is not enough free disk space. Free at least 3 GB, then retry.'
    return 'Setup could not finish. Close SynthScan’s other windows, finish any RSI Launcher update, and retry. Your player records have been preserved.'
