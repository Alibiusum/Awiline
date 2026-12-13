"""Official Steam session ownership, attested runtime and per-game launch views.

Authentication stays opaque inside Valve's prefix. Game cleanup is scoped to its
launch directory/process group; only explicit Steam shutdown may stop the server.
"""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from launcher.layout import Layout, dev_root, code_root
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import sys
import time
from uuid import uuid4

from doctor.processes import owned_processes, reap_detached
from launcher.graphics_cache import dxvk_cache_path

CAPABILITIES = ('steam_crypto', 'coreaudio', 'mouse_in_pointer', 'vulkan', 'wow64')
GAME_ID = re.compile(r'game-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z')


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def write_metadata(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(data, indent=2) + '\n'); temporary.chmod(0o600)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def runtime_capabilities(receipt):
    missing = []
    for name in CAPABILITIES:
        item = receipt.get(name, {})
        files = item.get('files', [])
        try:
            valid = item.get('verified') is True and bool(files) and all(
                sha256(entry['path']) == entry['sha256'] for entry in files)
        except (OSError, KeyError, TypeError): valid = False
        if not valid: missing.append(name)
    return missing


def clone_small(source, target):
    """Clone a file, never a directory; bound fallback allocation."""
    source = Path(source)
    if not source.is_file() or source.is_symlink(): raise ValueError('Expected a regular local game file')
    if sys.platform == 'darwin':
        result = subprocess.run(['/bin/cp', '-c', str(source), str(target)], capture_output=True)
        if result.returncode == 0: return
    if source.stat().st_size > 64 * 1024 ** 2:
        raise OSError('APFS clone required for a large local executable/library')
    shutil.copyfile(source, target)


def make_launch_view(prefix, game_id, executable, graphics=None):
    if not GAME_ID.fullmatch(game_id): raise ValueError('Invalid game identity')
    executable = Path(executable).resolve(strict=True); source = executable.parent
    parent = Path(prefix) / 'drive_c/awiline-games'
    if source == parent or source in parent.resolve().parents or parent.resolve() in source.parents:
        raise ValueError('Game source and managed launch views must be separate')
    parent.mkdir(parents=True, exist_ok=True)
    if parent.is_symlink(): raise ValueError('Launch view parent must be local')
    view = parent / game_id
    # Reject host links escaping the selected application directory before creating anything.
    entries = list(source.iterdir())
    for entry in entries:
        if entry.is_symlink() and source not in entry.resolve(strict=True).parents:
            raise ValueError('Game source contains an escaping host link')
    local_hashes = {entry.name:sha256(entry) for entry in entries if entry.is_file() and not entry.is_symlink() and entry.suffix.lower() in ('.exe','.dll')}
    for dll in (graphics or {}).get('dlls', []):
        if sha256(dll['path']) != dll['sha256']: raise ValueError('Graphics repair DLL identity mismatch')
        local_hashes[dll['name']] = dll['sha256']
    # Cache metadata must not invalidate launch views created before its addition.
    view_graphics = {key: value for key, value in (graphics or {}).items() if key != 'moltenvk_sha256'}
    identity = {'source_executable': str(executable), 'local_binaries':local_hashes, 'graphics': view_graphics}
    marker = view / '.awiline-view.json'
    if view.exists():
        if view.is_symlink() or not marker.is_file() or json.loads(marker.read_text()) != identity:
            raise ValueError('Launch view identity changed; controlled recreation required')
        if any((view/name).is_symlink() or sha256(view/name) != digest for name,digest in local_hashes.items()):
            raise ValueError('Launch view binary identity changed')
        return view
    # Whole-view preflight bounds the worst-case non-APFS fallback before copying.
    local_bytes = 0; file_count = 0
    for entry in entries:
        if entry.is_dir() and entry.name in (executable.stem + '_Data','MonoBleedingEdge','D3D12'): continue
        candidates = [entry] if entry.is_file() else (Path(directory)/name for directory,dirs,files in os.walk(entry, followlinks=False) for name in files)
        for file in candidates:
            file_count += 1
            if file.is_symlink(): raise ValueError('Mutable game files contain host links')
            size = file.stat().st_size
            if entry.is_file() and size > 64*1024**2 and file.suffix.lower() in ('.pak','.vpk','.assets','.bundle','.resource','.bank','.pck'): continue
            local_bytes += size
            if file_count > 4096 or local_bytes > 256*1024**2:
                raise OSError('Local launch-view allocation exceeds safe aggregate budget')
    local_bytes += sum(Path(dll['path']).stat().st_size for dll in (graphics or {}).get('dlls', []))
    if local_bytes > 256*1024**2 or shutil.disk_usage(parent).free < local_bytes + 128*1024**2:
        raise OSError('Insufficient space for bounded local launch-view files')
    staged = parent / ('.' + game_id + '-' + uuid4().hex); staged.mkdir()
    try:
        for entry in entries:
            target = staged / entry.name
            immutable_directory = entry.name in (executable.stem + '_Data', 'MonoBleedingEdge', 'D3D12')
            if entry.is_dir() and immutable_directory:
                target.symlink_to(entry.resolve(strict=True), target_is_directory=True)
            elif entry.is_dir():
                # Unknown directories can contain saves/configuration: create a local,
                # bounded clone rather than a writable link back into the installation.
                total = 0
                for directory, dirs, files in os.walk(entry, followlinks=False):
                    current = Path(directory); destination = target / current.relative_to(entry)
                    destination.mkdir(parents=True, exist_ok=True)
                    if any((current/name).is_symlink() for name in dirs+files):
                        raise ValueError('Mutable directory contains host links')
                    for name in files:
                        source_file = current/name; total += source_file.stat().st_size
                        if total > 64 * 1024 ** 2: raise OSError('Unknown mutable game directory exceeds safe clone budget')
                        clone_small(source_file, destination/name)
            elif entry.is_file() and not entry.is_symlink():
                if entry.stat().st_size <= 64 * 1024 ** 2 or entry.suffix.lower() in ('.exe','.dll'):
                    clone_small(entry, target)
                elif entry.suffix.lower() in ('.pak','.vpk','.assets','.bundle','.resource','.bank','.pck'):
                    target.symlink_to(entry)
                else: raise OSError('Unknown large mutable file requires an explicit safe arrangement')
            else: raise ValueError('Unsupported game source entry')
        for dll in (graphics or {}).get('dlls', []):
            path = Path(dll['path'])
            if sha256(path) != dll['sha256'] or Path(dll['name']).name != dll['name']:
                raise ValueError('Graphics repair DLL identity mismatch')
            target = staged / dll['name']; target.unlink(missing_ok=True); clone_small(path, target)
        if any(sha256(staged/name) != digest for name,digest in local_hashes.items()):
            raise ValueError('Game binaries changed while creating launch view')
        write_metadata(staged / '.awiline-view.json', identity)
        staged.rename(view)
    except BaseException:
        shutil.rmtree(staged); raise
    return view


def game_environment(base, appid, logs, graphics=None):
    if not isinstance(appid, int) or appid <= 0: raise ValueError('Legitimate AppID discovery required')
    environment = dict(base)
    environment.update(SteamAppId=str(appid), SteamGameId=str(appid),
                       DXVK_LOG_PATH=str(logs), DXVK_STATE_CACHE_PATH=str(logs))
    if graphics:
        environment['WINEDLLOVERRIDES'] += ';' + graphics['dll_overrides']
        environment['DYLD_LIBRARY_PATH'] = graphics['moltenvk_directory']
        if base.get('WINEPREFIX') and 'moltenvk_sha256' in graphics:
            environment['DXVK_STATE_CACHE_PATH'] = dxvk_cache_path(base['WINEPREFIX'], appid, graphics)
    return environment


def repair_composition(bottle, executable):
    """Reuse validated Doctor graphics receipts without changing the bottle."""
    bottle = Path(bottle)
    repair_path = bottle / 'repair.json'
    if not repair_path.is_file(): return None
    repair = json.loads(repair_path.read_text())
    if repair.get('selected') != 'graphics:dxvk-macos-moltenvk': return None
    provider = json.loads((bottle / 'awiline-support/graphics/provider.json').read_text())
    if repair.get('graphics_provider', {}).get('moltenvk_sha256') != provider.get('moltenvk_sha256'):
        raise ValueError('Repair/provider identity mismatch')
    moltenvk = bottle / 'awiline-support/graphics/moltenvk/libMoltenVK.dylib'
    if sha256(moltenvk) != provider['moltenvk_sha256']: raise ValueError('MoltenVK repair identity mismatch')
    with Path(executable).open('rb') as stream: data = stream.read(4096)
    try:
        offset = int.from_bytes(data[60:64], 'little'); machine = int.from_bytes(data[offset + 4:offset + 6], 'little')
    except (ValueError, IndexError): machine = 0
    directory = 'system32' if machine == 0x8664 else 'syswow64' if machine == 0x14c else None
    if directory is None: raise ValueError('Unknown PE architecture for graphics composition')
    dlls = [{'name': item['name'], 'path': str(bottle / 'prefix' / item['path']), 'sha256': item['sha256']}
            for item in provider['dxvk_files'] if Path(item['path']).parent.name == directory]
    if not dlls: raise ValueError('No graphics DLLs for game architecture')
    return {'dll_overrides': provider['dll_overrides'], 'moltenvk_directory': str(moltenvk.parent),
            'moltenvk_sha256': provider['moltenvk_sha256'], 'dlls': dlls}


class SteamEnvironment:
    def __init__(self, root, config=None):
        self.root = Path(root).resolve(); self.state = dev_root(self.root) / 'state/steam'
        if config is None:
            path = self.state / 'environment.json'
            if path.is_symlink(): raise ValueError('Steam environment metadata must be a regular file')
            if path.exists():
                from doctor.evidence import open_regular
                with open_regular(path) as stream: raw=stream.read(1048577)
                if len(raw)>1048576: raise ValueError('Steam environment metadata exceeds size bound')
                config=json.loads(raw)
            else: config={}
        if not isinstance(config,dict): raise ValueError('Steam environment metadata must be an object')
        config=dict(config)
        self.layout = Layout(root)
        if self.layout.packaged:
            relative = {'runtime':'Frameworks/Wine','library_path':'Frameworks/Wine/lib',
                        'wrapper':'Resources/support/steamwebhelper-wrapper.exe',
                        'status_probe':'Resources/support/steam-status.exe'}
            for key,value in relative.items():
                if config.get(key)==value: config[key]=str(self.layout.bundle_path(value))
        allowed = {'schema_version', 'prefix', 'runtime', 'home', 'temp', 'library_path', 'capabilities', 'wrapper', 'status_probe', 'versions'}
        if set(config) - allowed: raise ValueError('Unexpected Steam configuration fields')
        self.config = config
        self.prefix = Path(config.get('prefix', self.state / 'prefix')).absolute()
        self.runtime = Path(config.get('runtime', self.layout.runtime_root if self.layout.packaged else self.state / 'runtime/wine-11.0-steam')).absolute()
        if self.layout.packaged:
            for key, default in [('prefix', self.state/'prefix'), ('home', self.state/'home'), ('temp', self.state/'temp')]:
                if not self.layout.managed(config.get(key,default)): raise ValueError('Steam '+key+' escapes managed user state')
            if not self.layout.accepts_runtime(self.runtime): raise ValueError('Steam runtime is outside the bundled Wine')
            if 'library_path' in config and Path(config['library_path']).resolve()!=(self.layout.runtime_root/'lib').resolve():
                raise ValueError('Steam library path escapes bundled Wine')
            for key, name in [('wrapper','steamwebhelper-wrapper.exe'),('status_probe','steam-status.exe')]:
                expected = self.layout.bundle_path('Resources/support/'+name)
                if key in config and Path(config[key]).resolve()!=expected: raise ValueError('Unexpected bundled support path')
        self.steam = self.prefix / 'drive_c/Steam/steam.exe'

    @contextmanager
    def session_lock(self):
        self.state.mkdir(parents=True, exist_ok=True)
        with (self.state / 'session.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    @contextmanager
    def reserve_game(self, game_id):
        if not GAME_ID.fullmatch(game_id): raise ValueError('Invalid game identity')
        with self.session_lock():
            active = self.state / 'active-games'; active.mkdir(exist_ok=True)
            reservation = (active / game_id).open('a')
            try: fcntl.flock(reservation, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BaseException: reservation.close(); raise
        try: yield
        finally: reservation.close()

    def has_reservations(self):
        active = self.state / 'active-games'
        if not active.is_dir(): return False
        for path in active.iterdir():
            with path.open('a') as reservation:
                try: fcntl.flock(reservation, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError: return True
        return False

    def environment(self):
        home = Path(self.config.get('home', self.state / 'home')); temp = Path(self.config.get('temp', self.state / 'temp'))
        home.mkdir(parents=True, exist_ok=True); temp.mkdir(parents=True, exist_ok=True)
        env = {'PATH':'/usr/bin:/bin:/usr/sbin:/sbin', 'HOME':str(home), 'TMPDIR':str(temp),
               'LANG':'en_US.UTF-8', 'WINEPREFIX':str(self.prefix), 'WINEDEBUG':'-all', 'WINEDLLOVERRIDES':'mscoree,mshtml='}
        if self.config.get('library_path'): env['DYLD_FALLBACK_LIBRARY_PATH'] = self.config['library_path']
        return env

    def setup_missing(self):
        if self.layout.packaged:
            from .setup import load_manifest
            try: capabilities = load_manifest(self.layout)['capabilities']
            except (OSError,ValueError,TypeError,KeyError): return ['bundled_runtime_identity']
        else: capabilities = self.config.get('capabilities', {})
        missing = runtime_capabilities(capabilities)
        if not self.steam.is_file(): missing.append('official_steam_installation')
        if not (self.runtime / 'wine').is_file(): missing.append('wine')
        if not Path(self.config.get('status_probe', self.state / 'support/steam-status.exe')).is_file(): missing.append('status_probe')
        if not Path(self.config.get('wrapper', self.state / 'support/steamwebhelper-wrapper.exe')).is_file(): missing.append('webhelper_wrapper')
        return missing

    def status(self, api):
        probe = Path(self.config.get('status_probe', self.state / 'support/steam-status.exe'))
        if not probe.is_file() or not Path(api).is_file(): return {}
        try:
            # This prefix deliberately exposes only C:, with no host-wide Z: mapping.
            support = self.prefix / 'drive_c/awiline-support'
            if support.is_symlink(): return {}
            support.mkdir(parents=True, exist_ok=True)
            local = support / 'steam-status.exe'
            if local.is_symlink(): return {}
            if not local.is_file() or sha256(local) != sha256(probe):
                temporary = support / ('.steam-status-' + uuid4().hex + '.exe')
                try:
                    clone_small(probe, temporary)
                    temporary.replace(local)
                finally: temporary.unlink(missing_ok=True)
            result = subprocess.run([str(self.runtime / 'wine'), 'C:\\awiline-support\\steam-status.exe', 'C:\\' + str(Path(api).absolute().relative_to(self.prefix / 'drive_c')).replace('/', '\\')], env=self.environment(),
                                    cwd=self.steam.parent, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12)
            # Arbitrary library/Wine diagnostics remain in memory and are never persisted.
            for line in reversed(result.stdout[-32768:].splitlines()):
                try: value = json.loads(line)
                except (ValueError, UnicodeError): continue
                if isinstance(value, dict) and value.get('awiline_steam_status') == 1:
                    return {key: value.get(key) is True for key in ('client_module_loaded', 'SteamUser_available', 'logged_on', 'CreateSteamPipe_success')}
        except (OSError, ValueError, subprocess.TimeoutExpired): pass
        return {}

    def ready(self, api):
        state = self.status(api)
        return all(state.get(key) is True for key in ('client_module_loaded', 'SteamUser_available', 'logged_on', 'CreateSteamPipe_success'))

    def processes(self):
        if not self.steam.parent.exists(): return {}
        return owned_processes(self.steam.parent)

    def start_client(self, emit):
        """Start and verify the official client without requiring any game SDK DLL."""
        if not self.steam.is_file(): return {'status':'steam_not_installed'}
        if self.layout.packaged:
            from .setup import load_manifest
            load_manifest(self.layout)
        with self.session_lock():
            if self.layout.packaged and self.processes() and not (self.state/"webhelper.json").exists():
                return self._verify_client_update(0)
            return self._start_client_unlocked(emit)

    def _start_client_unlocked(self, emit):
        if not self.processes():
            from .steam_webhelper import restore_for_verification, prepare_wrapper
            wrapper = Path(self.config.get('wrapper', self.state / 'support/steamwebhelper-wrapper.exe'))
            helper = self.steam.parent / 'bin/cef/cef.win64/steamwebhelper.exe'
            receipt = self.state / 'webhelper.json'
            if helper.exists() or receipt.exists():
                restore_for_verification(helper, wrapper, receipt)
            log = self.steam.parent / 'logs/bootstrap_log.txt'; offset = log.stat().st_size if log.exists() else 0
            emit('steam_starting')
            subprocess.Popen([str(self.runtime / 'wine'), str(self.steam)], env=self.environment(), cwd=self.steam.parent,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return self._verify_client_update(offset)
        return None

    def _verify_client_update(self, offset):
        from .steam_webhelper import prepare_wrapper, prepare_quit_hook
        wrapper = Path(self.config.get('wrapper', self.state/'support/steamwebhelper-wrapper.exe'))
        helper = self.steam.parent/'bin/cef/cef.win64/steamwebhelper.exe'
        receipt = self.state/'webhelper.json'
        log = self.steam.parent/'logs/bootstrap_log.txt'
        deadline = time.monotonic() + 90; stable = None; last_hash = None
        while time.monotonic() < deadline:
            fresh = ''
            if log.is_file():
                with log.open('rb') as stream:
                    stream.seek(offset if log.stat().st_size >= offset else 0); fresh = stream.read(1024*1024).decode('utf-8', 'replace')
            block = fresh[fresh.rfind('Startup - updater built'):] if 'Startup - updater built' in fresh else fresh
            verified = block.rfind('Verification complete') > max(block.rfind('Downloading update...'), -1)
            current = sha256(helper) if verified and helper.is_file() else None
            if current and current == last_hash and stable is not None and time.monotonic() - stable >= .5:
                changed = sha256(helper) != sha256(wrapper)
                prepare_wrapper(helper, wrapper, receipt, verified=True)
                hook_changed = prepare_quit_hook(helper, wrapper, receipt)
                if self.layout.packaged and (changed or hook_changed): self._restart_webhelpers()
                break
            if current != last_hash: stable = time.monotonic(); last_hash = current
            time.sleep(.1)
        else: return {'status':'steam_startup_failed', 'reason':'Official update/verification did not settle'}
        return None

    def _restart_webhelpers(self):
        # Valve may already have loaded CEF before its verified file is wrapped.
        # Restart only helpers whose identity and managed-directory ownership persist.
        observed = {pid:value for pid,value in self.processes().items()
                    if 'steamwebhelper' in value.get('command','').lower()}
        current = self.processes() if observed else {}
        for pid, identity in observed.items():
            if current.get(pid) == identity:
                try: os.kill(pid, signal.SIGTERM)
                except ProcessLookupError: pass

    def ensure_ready(self, api, emit, timeout=120):
        missing = self.setup_missing()
        if missing: emit('steam_setup_required'); return {'status':'steam_setup_required', 'missing_capabilities':missing}
        with self.session_lock():
            if self.ready(api): emit('steam_ready'); return None
            failure = self._start_client_unlocked(emit)
            if failure: return failure
            emit('steam_sign_in_required'); deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self.ready(api): emit('steam_ready'); return None
                time.sleep(2)
            return {'status':'steam_sign_in_required'}

    def stop(self):
        with self.session_lock():
            if self.has_reservations(): raise RuntimeError('A managed Steam game launch is active')
            games = self.prefix / 'drive_c/awiline-games'
            if games.is_dir() and any(owned_processes(path) for path in games.iterdir() if path.is_dir()):
                raise RuntimeError('Close managed Steam games before stopping Steam')
            if self.steam.is_file() and self.processes():
                try:
                    subprocess.run([str(self.runtime / 'wine'), str(self.steam), '-shutdown'], env=self.environment(),
                                   cwd=self.steam.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                except subprocess.TimeoutExpired:
                    pass  # Explicit shutdown still proceeds with prefix-scoped cleanup.
                deadline = time.monotonic()+10
                while self.processes() and time.monotonic()<deadline: time.sleep(.2)
            # Explicit action only: WINEPREFIX selects exactly this Windows server, never native Steam.
            stopped = subprocess.run([str(self.runtime / 'server/wineserver'), '-k'], env=self.environment(),
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            if stopped.returncode:
                # Wine 11 returns 1 when no server holds its prefix lock. Confirm
                # that lock is released rather than treating an absent server as failure.
                subprocess.run([str(self.runtime / 'server/wineserver'), '-w'], env=self.environment(),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=True)
            if self.steam.parent.is_dir(): reap_detached(self.steam.parent)
            return {'status':'steam_stopped'}


def run_game(command, environment, view, emit, health=None):
    """Consume game output only in RAM; persist counters, never tickets/identities."""
    process = subprocess.Popen(command, env=environment, cwd=view, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    start = time.monotonic(); running = False; pending = b''; next_health = start + 15
    counters = {'steam_init_failure':0, 'steam_uninitialized':0, 'auth_ticket_failure':0, 'unhandled_exception':0}
    patterns = {'steam_init_failure':rb'SteamAPI_Init\(\).*failed',
                'auth_ticket_failure':rb'(?:failed to (?:get|generate)|error.*)\s*(?:steam )?auth.?ticket', 'unhandled_exception':rb'wine:\s*Unhandled'}
    patterns = {name: re.compile(pattern, re.I) for name, pattern in patterns.items()}
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    health_worker = None
    health_task = None
    lifecycle_worker = None
    lifecycle_task = None

    def consume(data):
        # Ordinary physics/network log lines need no regex scans. Lowercase once
        # and use literal gates; retain the exact diagnostics on the rare path.
        lower = data.lower()
        counters['steam_uninitialized'] += lower.count(b'steamworks is not initialized')
        if b'steamapi_init()' in lower and b'failed' in lower:
            counters['steam_init_failure'] += sum(1 for _ in patterns['steam_init_failure'].finditer(data))
        if b'auth' in lower and b'ticket' in lower:
            counters['auth_ticket_failure'] += sum(1 for _ in patterns['auth_ticket_failure'].finditer(data))
        if b'wine:' in lower and b'unhandled' in lower:
            counters['unhandled_exception'] += sum(1 for _ in patterns['unhandled_exception'].finditer(data))

    def collect_health(observations, running_seconds):
        # Process discovery and publication may block. Keep them off the pipe
        # reader so synchronous game logging cannot stall its simulation thread.
        identities = owned_processes(view)
        pids = [process.pid, *identities]
        usage = subprocess.run(['/bin/ps','-p',','.join(map(str,set(pids))),'-o','rss='],
                               capture_output=True,text=True,timeout=5)
        rss = sum(int(row) for row in usage.stdout.split() if row.isdecimal()) * 1024
        if health:
            health({'running_seconds':running_seconds, 'game_rss_bytes':rss,
                    'observations':observations})
        return rss

    try:
        while True:
            events = selector.select(timeout=.25)
            for key, _ in events:
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk: selector.unregister(key.fileobj); continue
                data = pending + chunk
                lines = data.split(b'\n'); pending = lines.pop()
                for line in lines: consume(line)
                if len(pending) > 8192:
                    consume(pending[:-128]); pending = pending[-128:]
            if health_task is not None and health_task.done():
                rss = health_task.result()
                health_task = None
                if rss > 3 * 1024 ** 3:
                    return {'status':'compatibility_problem','reason':'Game memory safety limit exceeded','observations':counters}
            # Drain immediately exiting games before reporting their outcome.
            if process.poll() is not None and not events:
                # A launcher may exit while its real game keeps this output pipe.
                # Ownership discovery can invoke slow ps/lsof: never run it on
                # the reader, even after the initial parent has exited.
                if lifecycle_task is not None and lifecycle_task.done():
                    children = lifecycle_task.result()
                    lifecycle_task = None
                    active = [identity for identity in children.values()
                              if not re.search(r'crash(?:handler|reporter)', Path(identity['command']).name, re.I)]
                    if not active:
                        if health_task is not None and health_task.result() > 3 * 1024 ** 3:
                            return {'status':'compatibility_problem','reason':'Game memory safety limit exceeded','observations':counters}
                        break
                if lifecycle_task is None:
                    if lifecycle_worker is None:
                        lifecycle_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='awiline-game-lifecycle')
                    lifecycle_task = lifecycle_worker.submit(owned_processes, view)
                if not selector.get_map():
                    time.sleep(.01)
            if not running and time.monotonic()-start >= 5:
                running = True; emit('running')
            if time.monotonic() >= next_health and health_task is None:
                if health_worker is None:
                    health_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='awiline-game-health')
                health_task = health_worker.submit(collect_health, dict(counters), int(time.monotonic()-start))
                next_health = time.monotonic()+15
            if counters['unhandled_exception']:
                return {'status':'compatibility_problem', 'exit_code':70, 'observations':counters}
        consume(pending); pending = b''
        code = process.wait()
        return {'status':'launched' if code == 0 and not any(counters.values()) else 'compatibility_problem',
                'exit_code':code, 'session_reached_running':running, 'observations':counters}
    finally:
        try:
            selector.close(); process.stdout.close()
            cleanup = process.poll() is None
            if cleanup:
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try: os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError: pass
                    process.wait(timeout=5)
            else: cleanup = bool(owned_processes(view))
            if cleanup:
                # Unity may create a fresh crash handler while terminating its parent.
                # Each bounded pass establishes fresh cwd + birth ownership, game-local.
                for attempt in range(3):
                    try:
                        reap_detached(view)
                        break
                    except RuntimeError:
                        if attempt == 2: raise
        finally:
            # Wait only after the game has stopped; no health worker outlives a run.
            if health_worker is not None:
                health_worker.shutdown(wait=True)
            if lifecycle_worker is not None:
                lifecycle_worker.shutdown(wait=True)


def registered_game(root, game_id):
    if not GAME_ID.fullmatch(game_id): raise ValueError('Invalid game identity')
    path = dev_root(Path(root)) / 'state/steam/games' / (game_id + '.json')
    return json.loads(path.read_text()) if path.is_file() else None


def discovery_roots(root):
    from .steam_discovery import _library_roots
    roots, complete = _library_roots(None, [4*1024*1024])
    if not complete: raise ValueError('Steam library discovery exceeded bounds')
    managed = SteamEnvironment(root).steam.parent
    return list(dict.fromkeys([*roots, managed]))


def register_game(root, game_id, executable, *, migrate=False):
    from .steam_discovery import discover_steam_game
    if not GAME_ID.fullmatch(game_id): raise ValueError('Invalid game identity')
    executable = Path(executable).resolve(strict=True)
    discovery = discover_steam_game(executable, library_roots=discovery_roots(root))
    path = dev_root(Path(root)) / 'state/steam/games' / (game_id + '.json')
    if discovery['status'] == 'non_steam':
        path.unlink(missing_ok=True); return {'status':'non_steam'}
    # Deliberate allowlist: no SDK/client auth data can enter Awiline metadata.
    metadata = {'schema_version':1, 'game_id':game_id, 'source_executable':str(executable),
                **{key: discovery[key] for key in ('status','appid','install_dir','library_root','manifest') if key in discovery}}
    bottles = dev_root(Path(root)) / 'state/bottles'
    if bottles.is_dir():
        for bottle in sorted(bottles.iterdir(), key=lambda p: ((p / 'repair.json').is_file(), p.name == game_id), reverse=True):
            product = bottle / 'product.json'
            if not GAME_ID.fullmatch(bottle.name) or bottle.is_symlink() or not product.is_file(): continue
            try: identity = json.loads(product.read_text())
            except (OSError, ValueError): continue
            if Path(identity.get('source_executable','')).resolve() == executable:
                metadata['repair_bottle_id'] = bottle.name; break
    # Re-adding an already registered ordinary title preserves its known-good route.
    # A deliberate migration (or a source already registered as shared Steam) opts in.
    shared = False
    if path.parent.is_dir():
        for index, entry in enumerate(path.parent.glob('game-*.json')):
            if index >= 1024: raise ValueError('Steam registration limit exceeded')
            if entry.is_symlink(): continue
            previous = json.loads(entry.read_text())
            if previous.get('status') == 'steam' and previous.get('source_executable') == str(executable):
                shared = True; break
    if metadata.get('repair_bottle_id') and not migrate and not shared:
        path.unlink(missing_ok=True)
        return {'status':'isolated', 'repair_bottle_id':metadata['repair_bottle_id']}
    write_metadata(path, metadata); return metadata


def launch_registered(root, game_id, executable, output, arguments, emit):
    from .steam_discovery import discover_steam_game
    metadata = registered_game(root, game_id)
    if metadata is None: raise ValueError('Steam registration missing')
    if metadata['status'] != 'steam':
        return {'status':'compatibility_problem', 'reason':'Steam dependency detected; legitimate AppID could not be resolved'}
    executable = Path(executable).resolve(strict=True)
    current = discover_steam_game(executable, library_roots=discovery_roots(root))
    if (str(executable) != metadata['source_executable'] or any(current.get(key) != metadata.get(key)
            for key in ('status','appid','install_dir','manifest','library_root'))):
        return {'status':'compatibility_problem', 'reason':'Official Steam installation metadata changed; add the game again'}
    steam = SteamEnvironment(root)
    source = executable; graphics = None
    if metadata.get('repair_bottle_id'):
        bottle = dev_root(Path(root)) / 'state/bottles' / metadata['repair_bottle_id']
        identity = json.loads((bottle / 'product.json').read_text())
        if Path(identity['source_executable']).resolve() != executable: raise ValueError('Repair belongs to another source')
        candidate = (bottle / 'prefix' / identity['relative_executable']).resolve(strict=True)
        if (bottle / 'prefix').resolve() not in candidate.parents: raise ValueError('Repair executable escapes its bottle')
        source = candidate; graphics = repair_composition(bottle, source)
    api = next((path for path in source.parent.rglob('steam_api64.dll') if path.is_file()), None)
    if api is None:
        return {'status':'compatibility_problem', 'reason':'This DEV Steam status bridge requires the game’s official x64 Steamworks library'}
    with steam.reserve_game(game_id):
        missing = steam.setup_missing()
        if missing:
            emit('steam_setup_required'); return {'status':'steam_setup_required', 'missing_capabilities':missing}
        view = make_launch_view(steam.prefix, game_id, source, graphics)
        failure = steam.ensure_ready(view / api.relative_to(source.parent), emit)
        if failure: return failure
        logs = Path(output) / 'graphics'; logs.mkdir(parents=True, exist_ok=True)
        environment = game_environment(steam.environment(), metadata['appid'], logs, graphics)
        args = list(arguments)
        if (view / 'UnityPlayer.dll').is_file():
            # Unity's supported switches keep game diagnostics in RAM and avoid a full-screen focus transition.
            args += ['-logFile','-', '-screen-fullscreen','0', '-screen-width','1280','-screen-height','720']
            if graphics: args += ['-force-d3d11']
        relative = view.relative_to(steam.prefix / 'drive_c') / source.name
        command = [str(steam.runtime / 'wine'), 'C:\\' + str(relative).replace('/', '\\'), *args]
        write_metadata(Path(output) / 'launch.json', {'game_id':game_id, 'appid':metadata['appid'],
            'prefix':str(steam.prefix), 'view':str(view), 'command':command, 'graphics':graphics,
            'ownership_verified_by_appid_environment':False, 'auth_state_copied':False})
        emit('launching')
        result = run_game(command, environment, view, emit, health=lambda data: write_metadata(Path(output) / 'health.json', data))
        result['steam_alive_after_game'] = bool(steam.processes())
        return result
