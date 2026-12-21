"""The GUI's launch path: ordinary native launch, isolated Doctor, promotion."""
from launcher.layout import Layout, dev_root, code_root
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from uuid import uuid4

from doctor.engine import run_program
from doctor.evidence import bounded_text, open_regular
from doctor.incidents import normalize_sources
from doctor.isolation import sanitize
from doctor.legacy import engine
from doctor.models import SUPPORTED_FAILURES, to_dict
from doctor.processes import reap_detached
from doctor.graphics_provider import USER_GRAPHICS_REPORT
from .promotion import accepted_retry, promote


def crash_marker_since(path, offset, suffix):
    """Scan appended stderr in fixed-size chunks, including boundary-spanning lines."""
    found = False
    with open_regular(path) as stream:
        if os.fstat(stream.fileno()).st_size < offset:
            offset, suffix = 0, b''
        stream.seek(offset)
        while chunk := stream.read(65_536):
            found = found or bool(re.search(rb'wine:\s*Unhandled\b', suffix + chunk, re.I))
            suffix = (suffix + chunk)[-64:]
            offset += len(chunk)
    return found, offset, suffix


def run_native(cli, arguments, directory, emit, *, crash_probe=None):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / 'stdout.log').open('wb') as out, (directory / 'stderr.log').open('wb') as err:
        process = subprocess.Popen([str(cli), *arguments], stdout=out, stderr=err, start_new_session=True)
        try:
            started = time.monotonic()
            running = False
            stderr_offset, stderr_suffix = 0, b''
            last_probe = started
            while True:
                try:
                    code = process.wait(timeout=.25)
                except subprocess.TimeoutExpired:
                    if arguments[0] != 'launch':
                        continue
                    if not running and time.monotonic() - started >= 5:
                        running = True
                        emit('running')
                else:
                    if arguments[0] != 'launch':
                        return code
                crashed, stderr_offset, stderr_suffix = crash_marker_since(
                    directory / 'stderr.log', stderr_offset, stderr_suffix)
                if crashed:
                    emit('crashed')
                    return 70
                if (crash_probe is not None and process.poll() is None
                        and time.monotonic() - last_probe >= 1):
                    last_probe = time.monotonic()
                    if crash_probe():
                        emit('crashed')
                        return 70
                if process.poll() is not None:
                    return process.returncode
        finally:
            if process.poll() is None:
                # Native run owns prefix-scoped cancellation and child reaping.
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()


def game_log_snapshot(prefix, previous=None):
    """Record only bounded, regular game logs under the bottle's users tree."""
    users = prefix / 'drive_c/users'
    snapshot = {}
    if not users.is_dir() or users.is_symlink():
        return snapshot
    for directory, dirs, files in os.walk(users, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(directory) / name).is_symlink()]
        for name in files:
            path = Path(directory) / name
            if path.suffix.lower() not in ('.log', '.err', '.out', '.txt') or path.is_symlink():
                continue
            try:
                # ctime catches same-size rewrites whose original mtime was restored.
                metadata = path.lstat()
                identity = (metadata.st_dev, metadata.st_ino, metadata.st_mtime_ns,
                            metadata.st_size, metadata.st_ctime_ns)
                cached = (previous or {}).get(path)
                if cached is not None and cached[:5] == identity:
                    snapshot[path] = cached
                    continue
                with open_regular(path) as stream:
                    stat = os.fstat(stream.fileno())
                    identity = (stat.st_dev, stat.st_ino, stat.st_mtime_ns,
                                stat.st_size, stat.st_ctime_ns)
                    length = min(stat.st_size, 2_000_000)
                    stream.seek(stat.st_size - length)
                    data = stream.read(length)
                    current = os.fstat(stream.fileno())
                    if (len(data) == length and
                            (current.st_dev, current.st_ino, current.st_mtime_ns,
                             current.st_size, current.st_ctime_ns) == identity):
                        digest = hashlib.sha256(data).hexdigest()
                        snapshot[path] = (*identity, digest)
            except OSError:
                pass
    return snapshot


def changed_game_logs(prefix, before, *, observed=None):
    # The launch baseline stays immutable for freshness attribution and final reports.
    # A periodic probe additionally remembers only evidence it actually examined.
    after = game_log_snapshot(prefix, before if observed is None else observed)
    if observed is not None:
        for path in observed.keys() - after.keys():
            del observed[path]
    prior_hashes = {identity[-1] for identity in before.values()}
    sources, total = [], 0
    for path, identity in sorted(after.items()):
        previous = before.get(path)
        if observed is not None and observed.get(path) == identity:
            continue
        if (previous == identity or (previous is None and identity[-1] in prior_hashes)
                or (previous is not None and previous[-1] == identity[-1])):
            if observed is not None:
                observed[path] = identity
            continue
        # Deferred evidence must stay pending; otherwise a later log's crash could
        # disappear permanently behind this pass's existing source/byte limits.
        if len(sources) >= 64:
            continue
        try:
            with open_regular(path) as stream:
                stat = os.fstat(stream.fileno())
                if (stat.st_dev, stat.st_ino, stat.st_mtime_ns,
                        stat.st_size, stat.st_ctime_ns) != identity[:5]:
                    continue
                offset, freshness = 0, 'NEW' if previous is None else 'REPLACED_IN_LAUNCH'
                if previous is not None and stat.st_size >= previous[3]:
                    old_length = min(previous[3], 2_000_000)
                    stream.seek(previous[3] - old_length)
                    old_part = stream.read(old_length)
                    if hashlib.sha256(old_part).hexdigest() == previous[-1]:
                        offset, freshness = previous[3], 'APPENDED'
                size = stat.st_size - offset
                if size == 0 or size > 2_000_000 or total + size > 12_000_000:
                    continue
                stream.seek(offset)
                data = stream.read(size)
                current = os.fstat(stream.fileno())
                if (len(data) != size or
                        (current.st_dev, current.st_ino, current.st_mtime_ns,
                         current.st_size, current.st_ctime_ns) != identity[:5]
                        or b'\0' in data):
                    continue
        except OSError:
            continue
        sources.append(dict(path=str(path), text=data.decode('utf-8', errors='replace'),
                            ownership='FRESH_SCOPED_FILE', origin='fresh_artifact',
                            freshness=freshness, byte_offset=offset))
        total += size
        if observed is not None:
            observed[path] = identity
    return sources


def game_log_probe(prefix, before):
    """Check newly changed logs without reopening already examined evidence."""
    observed = dict(before)

    def probe():
        return terminal_failure(changed_game_logs(prefix, before, observed=observed))

    return probe


def compatibility_failure(directory, sources=()):
    streams = [dict(path=str(directory / name), text=bounded_text(directory / name),
                    ownership='PROCESS_ATTRIBUTED', origin='wine_log')
               for name in ('stdout.log', 'stderr.log')]
    if any('error[' in s['text'] for s in streams):
        return False
    return terminal_failure(streams + list(sources))


def terminal_failure(sources):
    incidents = normalize_sources(list(sources), failed=True)
    return any(i.terminal and i.category in SUPPORTED_FAILURES for i in incidents)


def prepare(bottle, executable, cli, output, native, emit, quiesce, root):
    product = bottle / 'product.json'
    target = bottle / 'prefix/drive_c/awiline-app' / executable.name
    identity = {'schema_version': 1, 'source_executable': str(executable),
                'relative_executable': str(target.relative_to(bottle / 'prefix'))}
    if product.exists():
        if json.loads(product.read_text()) != identity or not target.is_file():
            raise ValueError('Game identity does not match its persistent bottle')
        return target
    app_root = executable.parent
    if (app_root in (Path('/'), Path.home()) or bottle.is_relative_to(app_root)
            or app_root.is_relative_to(bottle) or output.is_relative_to(app_root)):
        raise ValueError('Executable must have a dedicated application folder')
    if shutil.disk_usage(root).free < 2 * 1024 ** 3:
        raise OSError('At least 2 GiB free space is required to prepare a bottle')
    for directory, dirs, files in os.walk(app_root, followlinks=False):
        if any((Path(directory) / name).is_symlink() for name in dirs + files):
            raise ValueError('Application folder must not contain host symlinks')
    if not bottle.exists():
        emit('preparing')
        try:
            if native(cli, ['bottle', 'create', bottle.name], output / 'create', emit) != 0:
                raise RuntimeError('Native bottle creation failed')
        except BaseException:
            if bottle.is_dir() and not bottle.is_symlink():
                # Only this attempt's new, unregistered bottle may be retired.
                # If cleanup fails, leave it in place rather than move live Wine.
                quiesce(bottle, root)
                retired = bottle.parent.parent / 'failed-initializations'
                retired.mkdir(exist_ok=True)
                bottle.rename(retired / (bottle.name + '-' + uuid4().hex))
            raise
    if bottle.is_symlink() or (bottle / 'prefix').is_symlink() or (bottle / 'state').read_text().strip() != 'ready':
        raise ValueError('Bottle is not ready')
    quiesce(bottle, root)
    if target.parent.exists():
        raise ValueError('Unregistered game data already exists; refusing to overwrite')
    temporary = bottle / 'prefix/drive_c' / ('.import-' + uuid4().hex)
    registration = bottle / ('.product-' + uuid4().hex + '.json')
    try:
        engine(1).v0._clone_tree(app_root, temporary)
        sanitize(bottle / 'prefix')
        registration.write_text(json.dumps(identity, indent=2) + '\n')
        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
        try:
            temporary.rename(target.parent)
            try:
                registration.replace(product)
            except BaseException:
                target.parent.rename(temporary)
                raise
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
        if registration.exists():
            registration.unlink()
    return target


def stop_source(bottle, root):
    metadata = dict(line.split('=', 1) for line in (bottle / 'metadata.conf').read_text().splitlines())
    runtime = metadata['runtime_id']
    if runtime not in ('wine-11.0-rosetta', 'wine-11.0-freetype', 'wine-11.0-ft-vulkan'):
        raise ValueError('Unsupported product runtime')
    server = (Layout(root).runtime_root if Layout(root).packaged else dev_root(root)/'build'/runtime) / 'server/wineserver'
    engine(1).stop_prefix_server(server, {**os.environ, 'WINEPREFIX': str(bottle / 'prefix')})
    reap_detached(bottle / 'prefix')


def discard_trials(output):
    # Only this launch's disposable clones; reports/logs and rollback survive.
    for directory in (output / 'doctor').iterdir():
        if directory.name == 'seed' or re.fullmatch(r'baseline|retry-\d+', directory.name):
            for name in ('prefix', 'external', 'home', 'temp', 'awiline-support'):
                path = directory / name
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)


def failure_status(code, directory):
    if code in (130, 143):
        return 'cancelled'
    return 'internal_failure' if 'error[' in bounded_text(directory / 'stderr.log') else 'compatibility_problem'


def launch(root, cli, bottle_id, executable, output, *, arguments=(), user_report=None, emit=lambda phase: None,
           native=run_native, diagnose=run_program, quiesce=stop_source):
    if user_report is not None and user_report != USER_GRAPHICS_REPORT:
        raise ValueError('Unsupported user-attributed report')
    root, output = Path(root).resolve(), Path(output).resolve()
    executable = Path(executable).resolve(strict=True)
    if not re.fullmatch(r'game-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', bottle_id):
        raise ValueError('Product launch requires a per-game UUID bottle')
    bottle = dev_root(root) / 'state/bottles' / bottle_id
    output.mkdir(parents=True, exist_ok=False)
    locks = dev_root(root) / 'state/launch-locks'
    locks.mkdir(parents=True, exist_ok=True)
    with (locks / bottle_id).open('a') as lock:
        # Lock lives outside the exchanged bottle and spans the final game run.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        from .steam_environment import registered_game, launch_registered
        if registered_game(root, bottle_id) is not None:
            if user_report:
                return {'status': 'compatibility_problem', 'reason': 'Shared Steam repairs require a game-local validated receipt'}
            return launch_registered(root, bottle_id, executable, output, arguments, emit)
        product_path = bottle / 'product.json'
        external = product_path.is_file() and json.loads(product_path.read_text()).get('external') is True
        target = (bottle / 'prefix' / json.loads(product_path.read_text())['relative_executable']
                  if external else prepare(bottle, executable, cli, output, native, emit, quiesce, root))
        if user_report:
            quiesce(bottle, root)
            if shutil.disk_usage(root).free < 2 * 1024 ** 3:
                raise OSError('At least 2 GiB free space is required for isolated repair')
            emit('diagnosing')
            result = to_dict(diagnose(target, repository_root=root, bottle=bottle_id,
                                      output=output / 'doctor', arguments=arguments,
                                      timeout=90, user_report=user_report))
            if result.get('errors') or not result.get('completed'):
                return {'status': 'internal_failure', 'report': str(output / 'doctor/report.json')}
            try:
                accepted_retry(result, output / 'doctor')
            except (ValueError, KeyError, OSError):
                discard_trials(output)
                return {'status': 'compatibility_problem', 'outcome': result['outcome']}
            return {'status': 'awaiting_visual_confirmation', 'outcome': result['outcome'],
                    'doctor_report': str(output / 'doctor/report.json')}
        args = ['launch', '--bottle', bottle_id, str(executable)]
        if arguments:
            args += ['--', *arguments]
        emit('launching')
        ordinary_running = False
        ordinary_crashed = False
        before_logs = game_log_snapshot(bottle / 'prefix')

        def ordinary_emit(phase):
            nonlocal ordinary_running, ordinary_crashed
            if phase == 'running':
                ordinary_running = True
            elif phase == 'crashed':
                ordinary_crashed = True
                return
            emit(phase)

        ordinary_probe = game_log_probe(bottle / 'prefix', before_logs)
        try:
            code = (native(cli, args, output / 'ordinary', ordinary_emit, crash_probe=ordinary_probe)
                    if native is run_native else native(cli, args, output / 'ordinary', ordinary_emit))
        except KeyboardInterrupt:
            quiesce(bottle, root)
            raise
        fresh_logs = changed_game_logs(bottle / 'prefix', before_logs)
        failure = ordinary_crashed or compatibility_failure(output / 'ordinary', fresh_logs)
        if code in (130, 143) and not ordinary_crashed:
            return {'status': 'cancelled', 'exit_code': code}
        if code == 0 and not failure:
            return {
                'status': 'launched',
                'exit_code': code,
                'session_reached_running': ordinary_running,
                'bottle_id': bottle_id,
            }
        if not failure:
            if ordinary_running:
                return {
                    'status': 'launched',
                    'exit_code': code,
                    'session_reached_running': True,
                    'bottle_id': bottle_id,
                }
            return {'status': failure_status(code, output / 'ordinary'), 'exit_code': code}
        if external or (bottle / 'repair.json').is_file():
            quiesce(bottle, root)
            return {'status': 'compatibility_problem', 'exit_code': code, 'bottle_id': bottle_id}
        quiesce(bottle, root)
        if shutil.disk_usage(root).free < 2 * 1024 ** 3:
            raise OSError('At least 2 GiB free space is required for isolated repair')
        emit('diagnosing')
        # Doctor stays fully isolated and retains its original outcome semantics.
        result = to_dict(diagnose(target, repository_root=root, bottle=bottle_id,
                                  output=output / 'doctor', arguments=arguments))
        if result.get('errors') or not result.get('completed'):
            return {'status': 'internal_failure', 'report': str(output / 'doctor/report.json')}
        try:
            accepted_retry(result, output / 'doctor')
        except (ValueError, KeyError, OSError):
            discard_trials(output)
            return {'status': 'compatibility_problem', 'outcome': result['outcome']}
        emit('promoting')
        repair = promote(bottle, result, output / 'doctor')
        discard_trials(output)
        emit('retrying')
        promoted_running = False
        promoted_crashed = False
        before_promoted_logs = game_log_snapshot(bottle / 'prefix')

        def promoted_emit(phase):
            nonlocal promoted_running, promoted_crashed
            if phase == 'running':
                promoted_running = True
                emit('repaired_running')
            elif phase == 'crashed':
                promoted_crashed = True
            else:
                emit(phase)

        promoted_probe = game_log_probe(bottle / 'prefix', before_promoted_logs)
        try:
            code = (native(cli, args, output / 'promoted', promoted_emit, crash_probe=promoted_probe)
                    if native is run_native else native(cli, args, output / 'promoted', promoted_emit))
        except KeyboardInterrupt:
            quiesce(bottle, root)
            raise
        promoted_failure = promoted_crashed or compatibility_failure(
            output / 'promoted', changed_game_logs(bottle / 'prefix', before_promoted_logs))
        if promoted_failure:
            quiesce(bottle, root)
            status = 'compatibility_problem'
        elif code in (130, 143):
            status = 'cancelled'
        elif code == 0 or promoted_running:
            status = 'repaired_progressed' if result['outcome'] == 'PROGRESSED' else 'repaired_launched'
        else:
            status = failure_status(code, output / 'promoted')
        return {'status': status, 'exit_code': code, 'repair': repair}


def confirm_graphics_repair(root, bottle_id, run_id, executable, *, quiesce=stop_source):
    if not re.fullmatch(r'game-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', bottle_id):
        raise ValueError('Invalid bottle ID')
    if not re.fullmatch(r'[0-9a-f]{32}', run_id):
        raise ValueError('Invalid pending repair run ID')
    root = Path(root).resolve(strict=True)
    run_path = dev_root(root) / 'product/runs' / run_id
    if run_path.is_symlink():
        raise ValueError('Pending repair run must not be a symlink')
    output = run_path.resolve()
    bottle = dev_root(root) / 'state/bottles' / bottle_id
    pending = output / 'result.json'
    report = output / 'doctor/report.json'
    if (output.is_symlink() or not output.is_dir() or pending.is_symlink() or not pending.is_file()
            or report.is_symlink() or not report.is_file() or (output / 'doctor').is_symlink()):
        raise ValueError('No pending graphics repair exists for this run')
    launch_result = json.loads(pending.read_text())
    if (launch_result.get('status') != 'awaiting_visual_confirmation'
            or Path(launch_result.get('doctor_report', '')).resolve() != report):
        raise ValueError('Run is not awaiting visual confirmation')
    if (bottle.is_symlink() or not bottle.is_dir()
            or Path(json.loads((bottle / 'product.json').read_text())['source_executable']).resolve()
            != Path(executable).resolve(strict=True)):
        raise ValueError('Pending graphics repair belongs to another game')
    result = json.loads(report.read_text())
    selected = next((item for item in result.get('candidates', []) if item.get('id') == result.get('selected')), None)
    if (result.get('registration', {}).get('user_report') != USER_GRAPHICS_REPORT
            or result['registration'].get('source_bottle_id') != bottle_id
            or not selected or selected.get('kind') != 'graphics_provider'):
        raise ValueError('Pending report is not a user-attributed graphics repair')
    lock_path = dev_root(root) / 'state/launch-locks' / bottle_id
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        quiesce(bottle, root)
        confirmation = {'attribution': 'USER', 'graphics_output': 'PLAYABLE_3D'}
        repair = promote(bottle, result, output / 'doctor', visual_confirmation=confirmation)
        discard_trials(output)
        outcome = {'status': 'repair_promoted', 'repair': repair}
        (output / 'promotion.json').write_text(json.dumps(outcome, indent=2) + '\n')
        return outcome


def main(argv=None):
    """Keep cancellation handlers scoped to this invocation, including errors."""
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        return _main(argv)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _main(argv=None):
    parser = argparse.ArgumentParser(prog='awiline launch')
    parser.add_argument('--repository-root', required=True, type=Path)
    parser.add_argument('--cli', required=True, type=Path)
    parser.add_argument('--bottle', required=True)
    repair_mode = parser.add_mutually_exclusive_group()
    repair_mode.add_argument('--report-graphics-output-broken', action='store_true')
    repair_mode.add_argument('--confirm-graphics-run')
    parser.add_argument('--register', action='store_true')
    parser.add_argument('--migrate-steam', action='store_true')
    parser.add_argument('--stop-steam', action='store_true')
    parser.add_argument('--cwd', type=Path)
    parser.add_argument('executable', type=Path, nargs='?')
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    output = dev_root(args.repository_root) / 'product/runs' / uuid4().hex
    report_path = output / 'result.json'
    def emit(phase):
        print(json.dumps({'event': phase}), flush=True)
    def cancel(signum, frame):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise KeyboardInterrupt()
    signal.signal(signal.SIGINT, cancel)
    signal.signal(signal.SIGTERM, cancel)
    try:
        if not args.stop_steam and args.executable is None:
            raise ValueError('Selected executable is required')
        if args.cwd and args.cwd.resolve() != args.executable.resolve().parent:
            raise ValueError('Working directory must be the selected application folder')
        arguments = args.arguments[1:] if args.arguments[:1] in (['--'], ['--args']) else args.arguments
        if args.stop_steam:
            from .steam_environment import SteamEnvironment
            result = SteamEnvironment(args.repository_root).stop()
        elif args.register:
            from .steam_environment import register_game
            result = {'status':'registered', 'game':register_game(args.repository_root, args.bottle, args.executable, migrate=args.migrate_steam)}
        elif args.confirm_graphics_run:
            result = confirm_graphics_repair(args.repository_root, args.bottle, args.confirm_graphics_run,
                                             args.executable)
            report_path = (dev_root(args.repository_root) / 'product/runs' /
                           args.confirm_graphics_run / 'promotion.json')
        else:
            from .steam_environment import registered_game
            bottle = dev_root(args.repository_root) / 'state/bottles' / args.bottle
            if not (bottle / 'product.json').is_file() and registered_game(args.repository_root, args.bottle) is None:
                if args.report_graphics_output_broken:
                    result = {'status': 'needs_user', 'outcome': 'UNKNOWN',
                              'reason': 'Сначала требуется зарегистрированное окружение для отдельного исправления.'}
                else:
                    from .baseline import launch_baseline
                    result = launch_baseline(args.repository_root, args.bottle, args.executable, output,
                                             arguments=arguments, emit=emit, cli=args.cli)
            else:
                result = launch(args.repository_root, args.cli, args.bottle, args.executable, output,
                                arguments=arguments,
                                user_report=USER_GRAPHICS_REPORT if args.report_graphics_output_broken else None,
                                emit=emit)
            report_path = output / 'result.json'
    except KeyboardInterrupt:
        result = {'status': 'cancelled', 'exit_code': 130}
    except Exception as error:
        result = {'status': 'internal_failure', 'error': type(error).__name__ + ': ' + str(error)}
    if (output.is_dir() or args.stop_steam or args.register) and not args.confirm_graphics_run:
        output.mkdir(parents=True, exist_ok=True)
        (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'event': 'finished', **result, 'report': str(report_path) if report_path.is_file() else None}), flush=True)
    return 0 if result['status'] in ('verified_launch', 'launch_unverified', 'launched', 'repaired_launched', 'repaired_progressed',
                                      'awaiting_visual_confirmation', 'repair_promoted', 'registered', 'steam_stopped') else 130 if result['status'] == 'cancelled' else 20 if result['status'] == 'compatibility_problem' else 23 if result['status'] == 'needs_user' else 22 if result['status'] in ('steam_setup_required', 'steam_startup_failed', 'steam_sign_in_required') else 21
