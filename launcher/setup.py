"""Fresh standalone setup using bundled Wine and Valve's ordinary installer UI."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from uuid import NAMESPACE_URL, uuid5, uuid4

from .layout import Layout
from .steam_environment import SteamEnvironment, CAPABILITIES, sha256, write_metadata

APPID = 5165210
BUILD_ID = '26260645'
NAME = 'Find The Needle Demo'
STEAM_INSTALLER = 'https://cdn.akamai.steamstatic.com/client/installer/SteamSetup.exe'
GAME_ID = 'game-' + str(uuid5(NAMESPACE_URL, 'awiline:verified:5165210'))


def load_manifest(layout):
    path = layout.bundle_path('Resources/runtime-manifest.json')
    if path.stat().st_size > 8*1024*1024: raise ValueError('Runtime manifest exceeds bound')
    manifest = json.loads(path.read_text())
    if not isinstance(manifest,dict):raise ValueError('Runtime manifest must be an object')
    if type(manifest.get('schema_version')) is not int or manifest.get('schema_version') != 1 or manifest.get('runtime_id') != 'wine-11.0-rosetta':
        raise ValueError('Unsupported bundled runtime identity')
    if not isinstance(manifest.get('versions'),dict) or not manifest['versions'] or any(not isinstance(k,str) or not isinstance(v,str) for k,v in manifest['versions'].items()):
        raise ValueError('Runtime versions must be a nonempty string object')
    if not isinstance(manifest.get('capabilities'),dict):raise ValueError('Runtime capabilities must be an object')
    files = manifest.get('files')
    if not isinstance(files,list) or not files or len(files)>30000: raise ValueError('Runtime file identities missing')
    def expand(entry):
        if not isinstance(entry,dict) or not re.fullmatch('[0-9a-f]{64}',str(entry.get('sha256',''))):
            raise ValueError('Invalid runtime file identity')
        if not isinstance(entry.get('path'),str):raise ValueError('Runtime file path must be a string')
        path = layout.bundle_path(entry['path'])
        if not path.is_file() or sha256(path) != entry['sha256']: raise ValueError('Bundled runtime file identity mismatch: '+entry['path'])
        return {**entry,'path':str(path)}
    expanded = [expand(entry) for entry in files]
    identities = {(entry['path'],entry['sha256']) for entry in expanded}
    capabilities = {}
    for name in CAPABILITIES:
        value=manifest.get('capabilities',{}).get(name,{})
        if not isinstance(value,dict) or value.get('verified') is not True or not value.get('provenance') or not isinstance(value.get('files'),list) or not value['files']:
            raise ValueError('Bundled runtime capability missing: '+name)
        checked=[expand(entry) for entry in value['files']]
        if any((entry['path'],entry['sha256']) not in identities for entry in checked):
            raise ValueError('Capability files must appear in runtime manifest')
        capabilities[name]={**value,'files':checked}
    return {**manifest,'files':expanded,'capabilities':capabilities}


def rosetta_available():
    try:
        return subprocess.run(['/usr/bin/arch','-x86_64','/usr/bin/true'],stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5).returncode == 0
    except (OSError,subprocess.SubprocessError): return False


def installed_demo(steam):
    from .steam_discovery import _read_metadata, discover_steam_game
    manifest=steam.steam.parent/f'steamapps/appmanifest_{APPID}.acf'
    try:
        state=_read_metadata(manifest,[4*1024*1024]).get('AppState',{})
        directory=state.get('installdir','')
        if not directory or '/' in directory or '\\' in directory or directory in ('.','..'): return None
        install=steam.steam.parent/'steamapps/common'/directory
        # The validated title uses this entrypoint; unrelated exes never select a profile.
        executable=install/'FindTheNeedle.exe'
        discovery=discover_steam_game(executable,library_roots=[steam.steam.parent])
        if discovery.get('status')!='steam' or discovery.get('appid')!=APPID: return None
        if state.get('StateFlags')!='4': return None
        return {**discovery,'build_id':state.get('buildid')}
    except (OSError,ValueError,UnicodeError): return None


# A working reserve for fresh Wine, Steam updater staging and a small installer.
# Steam itself reports the selected game's full download/storage requirements.
MIN_SETUP_FREE_BYTES = 2 * 1024 ** 3
PENDING_SECONDS = 600


def require_setup_space(path):
    path=Path(path)
    while not path.exists():path=path.parent
    if shutil.disk_usage(path).free < MIN_SETUP_FREE_BYTES:
        raise OSError('Для настройки Awiline требуется не менее 2 ГиБ свободного места. Освободите место и повторите попытку.')


def read_setup_metadata(path):
    from doctor.evidence import open_regular
    try:
        with open_regular(path) as stream:raw=stream.read(65537)
        if len(raw)>65536:return {}
        value=json.loads(raw)
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError,UnicodeError):return {}


def record_progress(steam,status):
    if status not in ('steam_sign_in_required','game_installing','steam_installing'):raise ValueError('Unsupported setup progress')
    write_metadata(steam.state/'setup-progress.json',{'schema_version':1,'status':status,'requested_at':time.time(),'appid':APPID})


def pending_status(steam):
    progress=read_setup_metadata(steam.state/'setup-progress.json')
    age=time.time()-progress.get('requested_at',0) if isinstance(progress.get('requested_at'),(int,float)) else -1
    if progress.get('schema_version')!=1 or progress.get('appid')!=APPID or not 0<=age<PENDING_SECONDS:return None
    status=progress.get('status')
    return status if status in ('steam_sign_in_required','game_installing','steam_installing') else None


def demo_install_in_progress(steam):
    from .steam_discovery import _read_metadata
    try:
        state=_read_metadata(steam.steam.parent/f'steamapps/appmanifest_{APPID}.acf',[1048576]).get('AppState',{})
        return state.get('appid')==str(APPID) and state.get('StateFlags','0').isdecimal() and int(state['StateFlags']) not in (0,4)
    except (OSError,ValueError,UnicodeError,KeyError,AttributeError):return False


def setup_snapshot(root, *, rosetta=None):
    layout=Layout(root)
    result={'mode':'standalone','status':'runtime_missing','runtime_ready':False,
            'rosetta_available':rosetta_available() if rosetta is None else bool(rosetta),
            'game':{'appid':APPID,'name':NAME,'installed':False,'verified_build':False}}
    try: load_manifest(layout)
    except (OSError,ValueError,TypeError,KeyError) as error:
        return {**result,'message':'Не удалось проверить встроенное окружение: '+str(error)}
    result['runtime_ready']=True
    if not result['rosetta_available']:
        return {**result,'status':'rosetta_required','message':'Для запуска Windows-программ требуется Rosetta 2.'}
    try: steam=SteamEnvironment(root)
    except (OSError,ValueError,TypeError) as error:
        return {**result,'status':'error','message':str(error)}
    pending=pending_status(steam)
    if not steam.steam.is_file(): return {**result,'status':'steam_installing' if pending=='steam_installing' else 'steam_not_installed'}
    game=installed_demo(steam)
    if game:
        result['game'].update(installed=True,build_id=game.get('build_id'),verified_build=game.get('build_id')==BUILD_ID)
        # Login is deliberately not probed by read-only snapshots. Launch checks the ordinary client.
        return {**result,'status':'ready','message':'Установленная сборка обнаружена. Steam проверит вход и доступ при запуске.'}
    if pending=='game_installing' or demo_install_in_progress(steam):
        return {**result,'status':'game_installing','message':'Подтвердите или продолжите установку демоверсии в окне Steam.'}
    if pending=='steam_sign_in_required':
        return {**result,'status':'steam_sign_in_required','message':'Завершите вход в окне Steam, затем выберите установку демоверсии.'}
    return {**result,'status':'game_not_installed','message':'Войдите в Steam и установите демоверсию через обычное окно Steam.'}


def sanitize_fresh_prefix(prefix,layout):
    """Disconnect host links while retaining only the signed runtime's module links."""
    prefix=Path(prefix).resolve()
    for directory,dirs,files in os.walk(prefix,followlinks=False):
        for name in dirs+files:
            path=Path(directory)/name
            if not path.is_symlink():continue
            target=path.resolve()
            if target.is_relative_to(prefix) or target.is_relative_to(layout.runtime_root.resolve()):continue
            path.unlink()
            if path.parent.name!='dosdevices':path.mkdir()


def retire_failed_bootstrap(steam):
    receipt=read_setup_metadata(steam.state/'bootstrap-attempt.json')
    attempt=receipt.get('attempt_id','')
    if (receipt.get('schema_version')!=1 or receipt.get('phase')!='creating'
            or receipt.get('runtime_id')!='wine-11.0-rosetta' or receipt.get('prefix')!=str(steam.prefix)
            or not isinstance(attempt,str) or not re.fullmatch('[0-9a-f]{32}',attempt)
            or steam.prefix.is_symlink() or not steam.prefix.is_dir()):
        raise ValueError('Unregistered prefix already exists; refusing adoption')
    environment=steam.environment()
    server=str(steam.runtime/'server/wineserver')
    stopped=subprocess.run([server,'-k'],env=environment,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
    if stopped.returncode not in (0,1):raise RuntimeError('Не удалось остановить неудачную настройку Wine.')
    subprocess.run([server,'-w'],env=environment,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15,check=True)
    retired=steam.state/'failed-initializations';retired.mkdir(exist_ok=True)
    if retired.is_symlink():raise ValueError('Failed prefix destination must be local')
    steam.prefix.rename(retired/attempt)


def bootstrap(root):
    layout=Layout(root)
    if not layout.packaged: raise ValueError('Fresh setup requires the standalone application')
    manifest=load_manifest(layout)
    if not rosetta_available(): raise ValueError('Rosetta 2 is required')
    steam=SteamEnvironment(root)
    if not (steam.state/'environment.json').exists():require_setup_space(layout.dev_root)
    with steam.session_lock():
        if not (steam.state/'environment.json').exists():
            config={'schema_version':1,'prefix':str(steam.state/'prefix'),'runtime':str(layout.runtime_root),
                    'home':str(steam.state/'home'),'temp':str(steam.state/'temp'),
                    'wrapper':str(layout.bundle_path('Resources/support/steamwebhelper-wrapper.exe')),
                    'status_probe':str(layout.bundle_path('Resources/support/steam-status.exe')),
                    'library_path':str(layout.runtime_root/'lib'),'versions':manifest.get('versions',{}),
                    'capabilities':manifest['capabilities']}
            steam=SteamEnvironment(root,config)
            # Never adopt or repair an unreceipted prefix: no external auth, game data or saves enter setup.
            if steam.prefix.exists():retire_failed_bootstrap(steam)
            write_metadata(steam.state/'bootstrap-attempt.json',{'schema_version':1,'attempt_id':uuid4().hex,
                           'prefix':str(steam.prefix),'runtime_id':'wine-11.0-rosetta','phase':'creating'})
            environment=steam.environment()
            result=subprocess.run([str(steam.runtime/'wine'),'wineboot','-u'],env=environment,
                                  cwd=steam.state,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL,timeout=120)
            if result.returncode or not (steam.prefix/'drive_c/windows').is_dir():
                raise RuntimeError('Fresh Wine prefix initialization failed')
            sanitize_fresh_prefix(steam.prefix,layout)
            saved={**config,'runtime':'Frameworks/Wine','library_path':'Frameworks/Wine/lib',
                   'wrapper':'Resources/support/steamwebhelper-wrapper.exe','status_probe':'Resources/support/steam-status.exe'}
            saved['capabilities']={name:{**value,'files':[{**entry,'path':str(Path(entry['path']).relative_to(layout.contents))} for entry in value['files']]} for name,value in manifest['capabilities'].items()}
            write_metadata(steam.state/'environment.json',saved)
            (steam.state/'bootstrap-attempt.json').unlink(missing_ok=True)
        else:
            # Re-attest immutable resources on every explicit setup invocation.
            if steam.runtime.resolve()!=layout.runtime_root.resolve(): raise ValueError('Unexpected Steam runtime')
    return steam


def download_installer(directory):
    directory=Path(directory);require_setup_space(directory);directory.mkdir(parents=True,exist_ok=True)
    target=directory/'SteamSetup.exe';receipt=directory/'SteamSetup.json'
    if target.is_file() and receipt.is_file():
        data=json.loads(receipt.read_text())
        if data.get('source')==STEAM_INSTALLER and data.get('sha256')==sha256(target): return target
    temporary=directory/('.SteamSetup-'+uuid4().hex+'.exe')
    try:
        subprocess.run(['/usr/bin/curl','--fail','--location','--proto','=https','--proto-redir','=https',
                        '--tlsv1.2','--connect-timeout','15','--max-time','120','--max-filesize',str(16*1024*1024),
                        '--output',str(temporary),STEAM_INSTALLER],stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=125,check=True)
        size=temporary.stat().st_size
        with temporary.open('rb') as stream: magic=stream.read(2)
        if not 1024<=size<=16*1024*1024 or magic!=b'MZ': raise ValueError('Invalid official Steam installer')
        digest=sha256(temporary);temporary.replace(target)
        write_metadata(receipt,{'source':STEAM_INSTALLER,'sha256':digest,'size':size})
        return target
    finally: temporary.unlink(missing_ok=True)


def prepare_steam(root,emit):
    steam=bootstrap(root)
    if not steam.steam.is_file():
        emit('steam_installing')
        installer=download_installer(steam.state/'downloads')
        local=steam.prefix/'drive_c/SteamSetup.exe'
        from .steam_environment import clone_small
        if not local.exists(): clone_small(installer,local)
        elif sha256(local)!=sha256(installer): raise ValueError('Installer identity changed')
        record_progress(steam,'steam_installing')
        try:
            result=subprocess.run([str(steam.runtime/'wine'),'C:\\SteamSetup.exe','/D=C:\\Steam'],
                                  env=steam.environment(),cwd=steam.prefix/'drive_c',stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=600)
        finally:
            (steam.state/'setup-progress.json').unlink(missing_ok=True)
        if result.returncode: return {'status':'error','message':'Установщик Steam завершился с ошибкой.'}
        if not steam.steam.is_file(): return {'status':'steam_not_installed','message':'Завершите обычную установку Steam в C:\\Steam.'}
    failure=steam.start_client(emit)
    if failure: return failure
    record_progress(steam,'steam_sign_in_required')
    return {'status':'steam_sign_in_required','message':'Войдите в обычное окно Steam и завершите необходимые соглашения.'}


def install_verified_game(root,emit):
    steam=bootstrap(root)
    if not steam.steam.is_file(): return {'status':'steam_not_installed'}
    failure=steam.start_client(emit)
    if failure:return failure
    if installed_demo(steam): return {'status':'ready'}
    emit('game_installing')
    subprocess.Popen([str(steam.runtime/'wine'),str(steam.steam),'-open',f'steam://install/{APPID}'],
                     env=steam.environment(),cwd=steam.steam.parent,stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    record_progress(steam,'game_installing')
    return {'status':'game_installing','message':'Подтвердите установку демоверсии в Steam. Вход и соглашения выполняются в окне Steam.'}


def write_demo_profile(path,build_id):
    if build_id!=BUILD_ID:return False
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with path.open('x') as stream:
            stream.write('[display]\nquality=0\nfullscreen=false\nvsync=false\nmax_fps=60\nwindow_size=Vector2i(960, 540)\nsmooth_camera=true\nsmooth_camera_amount=0.05\nrenderer="vulkan"\n\n[yard]\nbuild_fx=false\n\n[graphics]\nshadow_quality=0\n')
        return True
    except FileExistsError:return False


def launch_verified_game(root,emit):
    steam=bootstrap(root);game=installed_demo(steam)
    if game is None:return {'status':'game_not_installed'}
    from .steam_environment import register_game,launch_registered
    executable=Path(game['source_executable'])
    register_game(root,GAME_ID,executable)
    output=Layout(root).dev_root/'product/runs'/uuid4().hex;output.mkdir(parents=True)
    # Existing per-user configuration is never rewritten; exact-build defaults only.
    if game.get('build_id')==BUILD_ID:
        users=steam.prefix/'drive_c/users'
        if users.is_dir():
            for user in list(users.iterdir())[:64]:
                if user.is_dir() and not user.is_symlink() and user.name not in ('Public','All Users'):
                    config=user/'AppData/Roaming/Godot/app_userdata/Haystack Incremental/settings.cfg'
                    if config.resolve().is_relative_to(steam.prefix.resolve()):
                        write_demo_profile(config,BUILD_ID)
    # The settings file is read after Godot selects its initial rendering driver.
    arguments=('--rendering-driver','vulkan') if game.get('build_id')==BUILD_ID else ()
    result=launch_registered(root,GAME_ID,executable,output,arguments,emit)
    write_metadata(output/'result.json',result)
    return {**result,'report':str(output/'result.json')}
