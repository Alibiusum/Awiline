"""Recover Awiline's existing game routes without changing prefixes or Steam data.

Only small, bounded local metadata is read. Snapshot never runs Wine, creates a
prefix, probes authentication, imports a game, or silently substitutes a copy.
"""
from datetime import datetime, timezone
from launcher.layout import Layout, dev_root, code_root
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from uuid import NAMESPACE_URL, UUID, uuid5

from .steam_discovery import _parse_vdf
from .steam_environment import SteamEnvironment

MAX_FILE = 1024 * 1024
MAX_ENTRIES = 4096
MAX_TOTAL = 16 * MAX_FILE
GAME_ID = re.compile(r'game-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z')
BOTTLE_ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}\Z')
LOCAL_GAME = 'game-844a51f6-e428-4d52-b3f7-2eac980fb975'
LOCAL_APPID = 5208630


class Metadata:
    def __init__(self):
        self.remaining = MAX_TOTAL
        self.entries_remaining = 4 * MAX_ENTRIES
        self.warnings = []

    def warn(self, path, reason):
        if len(self.warnings) < 128:
            self.warnings.append(f'{path}: {reason}')

    def text(self, path):
        path = Path(path)
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(descriptor, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
                    raise ValueError('metadata is not a bounded regular file')
                if info.st_size > self.remaining:
                    raise ValueError('aggregate metadata limit reached')
                raw = stream.read(min(MAX_FILE, self.remaining) + 1)
                self.remaining -= len(raw)
                if len(raw) != info.st_size or self.remaining < 0:
                    raise ValueError('metadata changed or exceeded size limit')
                return raw.decode('utf-8-sig')
        except FileNotFoundError:
            return None
        except (OSError, ValueError, UnicodeError) as error:
            self.warn(path, str(error))
            return None

    def json(self, path):
        raw = self.text(path)
        if raw is None:
            return {}
        try:
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError('metadata must be an object')
            return value
        except (ValueError, RecursionError) as error:
            self.warn(path, f'invalid JSON: {error}')
            return {}

    def children(self, directory):
        try:
            result = []
            with os.scandir(directory) as entries:
                for entry in entries:
                    if len(result) >= MAX_ENTRIES or self.entries_remaining <= 0:
                        self.warn(directory, 'directory scan limit reached')
                        break
                    result.append(Path(entry.path))
                    self.entries_remaining -= 1
            return sorted(result)
        except FileNotFoundError:
            return []
        except OSError as error:
            self.warn(directory, str(error))
            return []


def canonical(path):
    try:
        return str(Path(path).resolve())
    except (OSError, RuntimeError):
        return os.path.abspath(path)


def source_path(value):
    return isinstance(value, str) and '\0' not in value and Path(value).is_absolute() and Path(value).suffix.lower() == '.exe'


def within(path, parent):
    try:
        Path(path).resolve().relative_to(Path(parent).resolve())
        return True
    except (OSError, ValueError):
        return False


def date_for(path):
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return None


def components_for(repair):
    selected = repair.get('selected', '')
    components = {}
    if isinstance(selected, str) and selected.startswith('managed:wine-mono-'):
        components['Wine Mono'] = selected.removeprefix('managed:wine-mono-')
    graphics = repair.get('graphics_provider', {})
    if isinstance(graphics, dict):
        for key, label in [('dxvk_version', 'DXVK'), ('moltenvk_version', 'MoltenVK')]:
            if isinstance(graphics.get(key), str):
                components[label] = graphics[key]
    return components


def _manifests(metadata, libraries):
    manifests = []
    seen = set()
    for library in libraries:
        key = canonical(library)
        if key in seen:
            continue
        seen.add(key)
        for path in metadata.children(library / 'steamapps'):
            match = re.fullmatch(r'appmanifest_([1-9][0-9]{0,9})\.acf', path.name)
            if not match:
                continue
            raw = metadata.text(path)
            if raw is None:
                continue
            try:
                app = _parse_vdf(raw).get('AppState', {})
                if not isinstance(app, dict) or str(app.get('appid')) != match[1]:
                    raise ValueError('manifest AppID mismatch')
                install = app.get('installdir')
                if not isinstance(install, str) or Path(install).name != install or install in ('.', '..') or '\\' in install:
                    raise ValueError('invalid installation directory')
                manifests.append({'appID': int(match[1]), 'name': app.get('name'),
                                  'install': library / 'steamapps/common' / install, 'library':library})
            except (ValueError, TypeError) as error:
                metadata.warn(path, str(error))
    return manifests


def _cover(metadata, appid, libraries):
    if not appid:
        return None
    locations = []
    for library in libraries:
        cache = library / 'appcache/librarycache'
        locations.append((cache / str(appid), ''))
        locations.append((cache, str(appid) + '_'))
        # Recent Steam caches put each artwork variant in its own hash directory.
        for child in metadata.children(cache / str(appid))[:64]:
            if child.is_dir() and not child.is_symlink():
                locations.append((child, ''))
    # Cards are landscape. Check all libraries and hash directories before using
    # a portrait fallback so older direct cache entries do not hide newer art.
    for name in ('library_header.jpg','header.jpg','library_600x900.jpg','library_capsule.jpg'):
        for directory, prefix in locations:
            path = directory / (prefix + name)
            if path.is_file():
                return str(path)
    return None


def _report_history(metadata, report_path, root):
    """Use actual process evidence, never a repair metadata creation timestamp."""
    if not isinstance(report_path,str) or not Path(report_path).is_absolute() or not within(report_path,root):
        return {}
    path = Path(report_path)
    report = metadata.json(path)
    if report.get('completed') is not True:
        return {}
    runs = [report.get('baseline',{})]
    if isinstance(report.get('retries'),list):
        runs.extend(report['retries'][:16])
    dates = []
    for run in runs:
        if not isinstance(run,dict):
            continue
        duration = run.get('duration_seconds')
        process = run.get('process_result',{})
        artifacts = run.get('artifacts',{})
        if not isinstance(duration,(int,float)) or isinstance(duration,bool) or duration <= 0 or not isinstance(process,dict):
            continue
        if process.get('status') not in ('EXITED_ZERO','EXITED_NONZERO','TIMEOUT','SIGNALLED'):
            continue
        raw_path = artifacts.get('raw_record') if isinstance(artifacts,dict) else None
        record = metadata.json(raw_path) if isinstance(raw_path,str) and within(raw_path,path.parent) else {}
        started = record.get('started_at')
        if isinstance(started,str):
            try:
                date = datetime.fromisoformat(started.replace('Z','+00:00'))
                if date.tzinfo is not None:
                    dates.append(date.astimezone(timezone.utc).isoformat())
            except ValueError:
                pass
        elif date_for(path):
            dates.append(date_for(path))
    if not dates:
        return {}
    result = metadata.json(path.parent.parent / 'result.json')
    outcome = result.get('status')
    return {'lastPlayed':max(dates), 'lastOutcome':outcome if isinstance(outcome,str) else None}


def _steam(metadata, root):
    state = dev_root(root) / 'state/steam'
    config = metadata.json(state / 'environment.json')
    # Construct from bounded metadata rather than letting __init__ reread it.
    try:
        for key in ('prefix','runtime','home','temp','library_path','wrapper','status_probe'):
            relative_resource = Layout(root).packaged and key in ('runtime','library_path','wrapper','status_probe')
            if key in config and (not isinstance(config[key],str) or (not relative_resource and not Path(config[key]).is_absolute()) or '\0' in config[key]):
                raise ValueError(f'invalid {key} path')
        steam = SteamEnvironment(root, config)
    except (TypeError, ValueError) as error:
        metadata.warn(state / 'environment.json', f'invalid Steam configuration: {error}')
        steam = SteamEnvironment(root, {})
    if not within(steam.prefix, state) or not Layout(root).accepts_runtime(steam.runtime):
        metadata.warn(state / 'environment.json', 'Steam paths escape the managed environment; using local defaults')
        steam = SteamEnvironment(root, {})
    versions = steam.config.get('versions', {})
    components = {k:v for k,v in versions.items() if isinstance(k,str) and isinstance(v,str)} if isinstance(versions,dict) else {}
    running = False
    try:
        running = any(Path(identity.get('command','').replace('\\','/')).name.lower() == 'steam.exe'
                      for identity in steam.processes().values() if isinstance(identity,dict))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        metadata.warn(state, f'cannot read Steam process state: {error}')
    version = None
    package = steam.steam.parent / 'package/steam_client_win64.manifest'
    raw = metadata.text(package)
    if raw:
        try:
            value = _parse_vdf(raw)
            for item in value.values():
                if isinstance(item,dict) and isinstance(item.get('version'),str):
                    version = item['version']
                    break
        except ValueError:
            metadata.warn(package, 'invalid Steam package metadata')
    summary = {'installed':steam.steam.is_file(), 'running':running, 'prefixPath':str(steam.prefix),
               'version':version, 'components':components}
    return steam, summary


def snapshot(root, *, native_steam_root=None):
    root = Path(root).resolve()
    state = dev_root(root) / 'state'
    metadata = Metadata()
    steam, steam_summary = _steam(metadata, root)
    native = Path(native_steam_root) if native_steam_root is not None else Path.home() / 'Library/Application Support/Steam'
    libraries = [native, steam.steam.parent]
    candidates = []
    environments = []
    source_aliases = {}
    for bottle in metadata.children(state / 'bottles'):
        if not bottle.is_dir() or bottle.is_symlink() or not BOTTLE_ID.fullmatch(bottle.name):
            continue
        repair = metadata.json(bottle / 'repair.json')
        for field in ('runtime_id','selected','timestamp','report'):
            if field in repair and not isinstance(repair[field],str):
                metadata.warn(bottle / 'repair.json', f'invalid optional {field} field')
                repair.pop(field)
        config = metadata.text(bottle / 'metadata.conf') or ''
        fields = dict(line.split('=',1) for line in config.splitlines() if '=' in line)
        runtime = fields.get('runtime_id', repair.get('runtime_id'))
        components = components_for(repair)
        raw_state = metadata.text(bottle / 'state')
        stored_state = raw_state[:-1] if raw_state in ('ready\n','creating\n','broken\n') else 'unknown'
        if raw_state is not None and stored_state == 'unknown':
            metadata.warn(bottle / 'state', 'unknown or noncanonical persisted bottle state')
        prefix = bottle / 'prefix'
        if runtime and prefix.is_dir() and not prefix.is_symlink():
            environments.append({'id':bottle.name, 'name':bottle.name, 'runtime':runtime,
                                 'state':stored_state, 'prefixPath':str(prefix), 'components':components})
        product_path = bottle / 'product.json'
        product = metadata.json(product_path)
        if not product:
            continue
        source = product.get('source_executable')
        relative = product.get('relative_executable')
        if not source_path(source) or not isinstance(relative,str) or not relative.startswith('drive_c/') or not within(prefix / relative, prefix):
            metadata.warn(product_path, 'invalid game source or managed executable path')
            continue
        launch = prefix / relative
        source_aliases[canonical(launch)] = source
        repaired = repair.get('outcome') == 'PROGRESSED'
        external = product.get('external') is True
        history = _report_history(metadata,repair.get('report'),root)
        candidates.append({'source':source, 'bottleID':bottle.name, 'launchKind':'product',
                           'launchPath':str(launch) if external else None, 'rank':(3 if external else 2 if repaired else 1),
                           'environmentName':bottle.name, 'diagnosticPath':repair.get('report'),
                           'repairDate':repair.get('timestamp'), **history})

    registrations = {}
    for path in metadata.children(state / 'steam/games'):
        if path.suffix != '.json' or not GAME_ID.fullmatch(path.stem):
            continue
        item = metadata.json(path)
        source = item.get('source_executable')
        if not source_path(source):
            metadata.warn(path, 'invalid registered game source')
            continue
        registrations[path.stem] = item
        candidates.append({'source':source, 'bottleID':path.stem, 'launchKind':'product', 'rank':2.5,
                           'environmentName':'Windows Steam', 'diagnosticPath':None, 'appID':item.get('appid')})
        if isinstance(item.get('library_root'),str) and Path(item['library_root']).is_absolute():
            libraries.append(Path(item['library_root']))

    receipts = {}
    for directory in metadata.children(dev_root(root) / 'product/runs'):
        if not directory.is_dir() or directory.is_symlink():
            continue
        path = directory / 'launch.json'
        item = metadata.json(path)
        gameid = item.get('game_id')
        if not isinstance(gameid,str) or not GAME_ID.fullmatch(gameid):
            continue
        expected_view = steam.prefix / 'drive_c/awiline-games' / gameid
        if item.get('prefix') != str(steam.prefix) or item.get('view') != str(expected_view):
            metadata.warn(path, 'launch receipt does not match managed game view')
            continue
        timestamp = date_for(path)
        if timestamp and timestamp > receipts.get(gameid,{}).get('lastPlayed',''):
            result = metadata.json(directory / 'result.json')
            receipts[gameid] = {'appID':item.get('appid'), 'lastPlayed':timestamp,
                                'diagnosticPath':str(directory), 'lastOutcome':result.get('status') if isinstance(result.get('status'),str) else None}

    for view in metadata.children(steam.prefix / 'drive_c/awiline-games'):
        if not view.is_dir() or view.is_symlink() or not GAME_ID.fullmatch(view.name):
            continue
        marker = metadata.json(view / '.awiline-view.json')
        source = marker.get('source_executable')
        if not source_path(source):
            metadata.warn(view, 'invalid launch view source')
            continue
        source = source_aliases.get(canonical(source), source)
        registration = registrations.get(view.name, {})
        if registration:
            source = registration['source_executable']
        custom_source = steam.steam.parent / 'steamapps/common/Fart Together Demo/Fart Together.exe'
        custom_script = dev_root(root) / 'run_fart_together.py'
        receipt = receipts.get(view.name,{})
        custom = (view.name == LOCAL_GAME and canonical(source) == canonical(custom_source)
                  and receipt.get('appID') == LOCAL_APPID and custom_script.is_file() and not custom_script.is_symlink()
                  and within(custom_script,root))
        candidates.append({'source':source, 'bottleID':view.name,
                           'launchKind':'local' if custom else 'product' if registration else 'unavailable',
                           'rank':4 if custom else 0, 'environmentName':'Windows Steam',
                           'diagnosticPath':None, **receipt})

    # Include only manifests of observed source libraries; no library-import side effects.
    for item in candidates:
        source = Path(item['source'])
        for ancestor in source.parents:
            if ancestor.name == 'common' and ancestor.parent.name == 'steamapps':
                libraries.append(ancestor.parent.parent)
                break
    libraries = list(dict.fromkeys(libraries))[:64]
    manifests = _manifests(metadata, libraries)
    groups = {}
    for item in candidates:
        source = item['source']
        matches = [m for m in manifests if within(source,m['install'])]
        manifest = matches[0] if len(matches) == 1 else None
        if manifest:
            item['appID'] = manifest['appID']
            item['name'] = manifest.get('name')
        # Source identity is authoritative. AppID alone cannot merge unrelated local exes.
        groups.setdefault(canonical(source), []).append(item)
    games = []
    for key, entries in groups.items():
        entries.sort(key=lambda e:(e['rank'],e.get('repairDate') or '',e['bottleID']), reverse=True)
        chosen = entries[0]
        merged = dict(chosen)
        for entry in entries:
            for name in ('appID','name','lastPlayed','lastOutcome','diagnosticPath'):
                if not merged.get(name) and entry.get(name):
                    merged[name] = entry[name]
        histories = [entry for entry in entries if entry.get('lastPlayed')]
        if histories:
            latest = max(histories,key=lambda entry:entry['lastPlayed'])
            merged['lastPlayed'] = latest['lastPlayed']
            merged['lastOutcome'] = latest.get('lastOutcome')
        appid = merged.get('appID')
        if not isinstance(appid,int) or isinstance(appid,bool) or not 0 < appid < 10**10:
            appid = None
        source = Path(chosen['source'])
        name = merged.get('name')
        if not isinstance(name,str) or not name.strip():
            name = source.parent.name if source.parent.name not in ('awiline-app','Win64','Binaries') else source.stem
        game = {'id':str(uuid5(NAMESPACE_URL,'awiline:source:' + key)), 'name':name,
                'executablePath':str(source), 'bottleID':chosen['bottleID'], 'launchKind':chosen['launchKind'],
                'launchPath':chosen.get('launchPath'), 'coverPath':_cover(metadata,appid,libraries),
                'lastPlayed':merged.get('lastPlayed'), 'lastOutcome':merged.get('lastOutcome'),
                'available':source.is_file() and chosen['launchKind'] != 'unavailable',
                'environmentName':chosen['environmentName'], 'diagnosticPath':merged.get('diagnosticPath'), 'appID':appid}
        games.append(game)
    environments.append({'id':'steam', 'name':'Windows Steam', 'runtime':steam.runtime.name,
                         'state':'running' if steam_summary['running'] else 'available' if steam_summary['installed'] else 'missing',
                         'prefixPath':str(steam.prefix), 'components':steam_summary['components']})
    result = {'repositoryRoot':str(root), 'games':sorted(games,key=lambda g:g['name'].casefold()),
            'environments':environments, 'steam':steam_summary, 'warnings':metadata.warnings}
    if Layout(root).packaged:
        from .setup import setup_snapshot
        result['setup'] = setup_snapshot(root)
    return result


def find_steam_api(prefix):
    """Find one real installed game's 64-bit API; never traverse host links."""
    parent = Path(prefix) / 'drive_c/Steam/steamapps/common'
    metadata = Metadata()
    pending = [(parent,0)]
    visited = 0
    while pending and visited < MAX_ENTRIES:
        directory, depth = pending.pop(0)
        for path in metadata.children(directory):
            visited += 1
            if visited > MAX_ENTRIES:
                break
            if path.is_symlink():
                continue
            if path.name.lower() == 'steam_api64.dll' and path.is_file() and within(path,parent):
                return path
            if depth < 6 and path.is_dir():
                pending.append((path,depth+1))
    return None


def steam_action(root, action, emit):
    metadata = Metadata()
    root = Path(root).resolve()
    steam, _ = _steam(metadata, root)
    if not within(steam.state,root) or not within(steam.prefix,root) or not Layout(root).accepts_runtime(steam.runtime):
        raise ValueError('Steam actions require a repository-local managed environment')
    if action == 'steam-stop':
        return steam.stop()
    if Layout(root).packaged:
        failure = steam.start_client(emit)
        return failure or {'status':'steam_ready'}
    api = find_steam_api(steam.prefix)
    if api is None:
        return {'status':'steam_setup_required', 'reason':'No installed game steam_api64.dll was found in the managed Steam prefix'}
    failure = steam.ensure_ready(api,emit)
    if failure:
        return failure
    # A ready client can have a hidden window. Explicit Open Steam requests must
    # also ask that same official client to display its main UI, in its own prefix.
    subprocess.Popen([str(steam.runtime / 'wine'),str(steam.steam),'-open','steam://open/main'],
                     env=steam.environment(),cwd=steam.steam.parent,stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    return {'status':'steam_ready'}


def launch_local(root, game_id, emit):
    """Run the existing, corroborated Fart launcher, preserving its configuration.

    Only phase names are exposed to the GUI. Raw child output stays in bounded
    memory and is discarded. SIGTERM from the GUI becomes SIGINT so the existing
    launcher's finally block can clean its game processes without stopping Steam.
    """
    import selectors
    import signal
    import sys
    import time

    root = Path(root).resolve()
    game_id = str(UUID(game_id))
    catalog = snapshot(root)
    game = next((g for g in catalog['games'] if g['id'] == game_id), None)
    if not game or game['launchKind'] != 'local' or game['bottleID'] != LOCAL_GAME or not game['available']:
        raise ValueError('The selected game has no available validated local launch route')
    script = dev_root(root) / 'run_fart_together.py'
    if script.is_symlink() or not within(script,root):
        raise ValueError('Local launcher must be a repository-local regular file')
    metadata = Metadata()
    steam, _ = _steam(metadata, root)
    view = steam.prefix / 'drive_c/awiline-games' / LOCAL_GAME
    cancelled = False
    reached_running = False
    child = None
    old_signals = {}
    cancellation_time = None

    def cancel(signum, frame):
        nonlocal cancelled, cancellation_time
        if not cancelled:
            cancelled = True
            cancellation_time = time.monotonic()
            if child and child.poll() is None:
                try:
                    child.send_signal(signal.SIGINT)
                except ProcessLookupError:
                    pass

    allowed = {'running','preparing','steam_starting','steam_ready','steam_sign_in_required',
               'steam_setup_required','steam_startup_failed','launching'}
    with steam.reserve_game(LOCAL_GAME):
        for number in (signal.SIGINT,signal.SIGTERM):
            old_signals[number] = signal.signal(number,cancel)
        reader = selectors.DefaultSelector()
        try:
            emit('preparing')
            child = subprocess.Popen([sys.executable,'-u',str(script)],cwd=root,stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True,
                                     env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
            reader.register(child.stdout,selectors.EVENT_READ)
            pending = b''
            while reader.get_map() or child.poll() is None:
                for key,_ in reader.select(timeout=.2):
                    chunk = os.read(key.fileobj.fileno(),65536)
                    if not chunk:
                        reader.unregister(key.fileobj)
                        continue
                    lines = (pending + chunk).split(b'\n')
                    pending = lines.pop()[-8192:]
                    for line in lines:
                        if len(line) <= 128 and line.startswith(b'Awiline: '):
                            phase = line[9:].decode('ascii','ignore').strip()
                            if phase in allowed:
                                emit(phase)
                                reached_running = reached_running or phase == 'running'
                if cancelled and cancellation_time and time.monotonic()-cancellation_time > 30:
                    # This is only the direct Python launcher, never a process-name kill.
                    if child.poll() is None:
                        child.kill()
                    from doctor.processes import reap_detached
                    if view.is_dir():
                        reap_detached(view)
                    break
            code = child.wait(timeout=5)
        finally:
            reader.close()
            for number,handler in old_signals.items():
                signal.signal(number,handler)
            if child:
                child.stdout.close()
                if child.poll() is None:
                    child.send_signal(signal.SIGINT)
                    try:
                        child.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
                        from doctor.processes import reap_detached
                        if view.is_dir():
                            reap_detached(view)
    refreshed = snapshot(root)
    latest = next((g for g in refreshed['games'] if g['id'] == game_id),game)
    status = 'cancelled' if cancelled else latest.get('lastOutcome') if code == 0 else 'compatibility_problem'
    if status is None:
        status = 'launched' if code == 0 and reached_running else 'compatibility_problem'
    return {'status':status,'exit_code':code,'session_reached_running':reached_running,
            'report':latest.get('diagnosticPath')}


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository-root',type=Path,required=True)
    commands = parser.add_subparsers(dest='action',required=True)
    for command in ('snapshot','runtime-check','steam-start','steam-stop','prepare-steam','install-verified-game','launch-verified-game'):
        commands.add_parser(command)
    local = commands.add_parser('launch-local')
    local.add_argument('--game-id',required=True)
    args = parser.parse_args(argv)

    def output(value):
        print(json.dumps(value,ensure_ascii=False),flush=True)

    def emit(phase):
        output({'event':phase})

    try:
        if args.action == 'runtime-check':
            from .setup import load_manifest
            manifest=load_manifest(Layout(args.repository_root))
            output({'status':'runtime_ready','runtime_id':manifest['runtime_id'],'versions':manifest.get('versions',{})})
            return 0
        if args.action == 'snapshot':
            output(snapshot(args.repository_root))
            return 0
        if args.action in ('prepare-steam','install-verified-game','launch-verified-game'):
            from . import setup
            action = getattr(setup,args.action.replace('-','_'))
            result = action(args.repository_root,emit)
            result['snapshot'] = snapshot(args.repository_root)
        elif args.action == 'launch-local':
            result = launch_local(args.repository_root,args.game_id,emit)
        else:
            result = steam_action(args.repository_root,args.action,emit)
            result['snapshot'] = snapshot(args.repository_root)
        output({'event':'finished',**result})
        return {'ready':0,'game_installing':0,'steam_installing':0,'steam_ready':0,'steam_stopped':0,'launched':0,'repaired_launched':0,
                'cancelled':130,'compatibility_problem':20,'steam_setup_required':22,
                'steam_sign_in_required':22,'steam_startup_failed':22}.get(result.get('status'),21)
    except KeyboardInterrupt:
        output({'event':'finished','status':'cancelled','message':'Действие отменено.'})
        return 130
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as error:
        output({'event':'finished','status':'internal_failure','reason':str(error)})
        return 21
