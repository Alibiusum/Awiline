"""The GUI's launch path: ordinary native launch, isolated Doctor, promotion."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from uuid import uuid4

from doctor.engine import run_program
from doctor.evidence import bounded_text
from doctor.incidents import normalize_sources
from doctor.isolation import sanitize
from doctor.legacy import engine
from doctor.models import SUPPORTED_FAILURES, to_dict
from doctor.processes import reap_detached
from doctor.graphics_provider import USER_GRAPHICS_REPORT
from .promotion import accepted_retry, promote


def run_native(cli, arguments, directory, emit):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / 'stdout.log').open('wb') as out, (directory / 'stderr.log').open('wb') as err:
        process = subprocess.Popen([str(cli), *arguments], stdout=out, stderr=err, start_new_session=True)
        try:
            try:
                return process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if arguments[0] == 'launch':
                    emit('running')
                return process.wait()
        finally:
            if process.poll() is None:
                # Native run owns prefix-scoped cancellation and child reaping.
                process.send_signal(signal.SIGINT)
                process.wait(timeout=30)


def compatibility_failure(directory):
    sources = [dict(path=str(directory / name), text=bounded_text(directory / name),
                    ownership='PROCESS_ATTRIBUTED', origin='wine_log')
               for name in ('stdout.log', 'stderr.log')]
    if any('error[' in s['text'] for s in sources):
        return False
    incidents = normalize_sources(sources, failed=True)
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
    server = root / '.awiline-dev/build' / runtime / 'server/wineserver'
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
    bottle = root / '.awiline-dev/state/bottles' / bottle_id
    output.mkdir(parents=True, exist_ok=False)
    locks = root / '.awiline-dev/state/launch-locks'
    locks.mkdir(parents=True, exist_ok=True)
    with (locks / bottle_id).open('a') as lock:
        # Lock lives outside the exchanged bottle and spans the final game run.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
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

        def ordinary_emit(phase):
            nonlocal ordinary_running
            if phase == 'running':
                ordinary_running = True
            emit(phase)

        code = native(cli, args, output / 'ordinary', ordinary_emit)
        if code in (130, 143):
            return {'status': 'cancelled', 'exit_code': code}
        if code == 0:
            return {
                'status': 'launched',
                'exit_code': code,
                'session_reached_running': ordinary_running,
                'bottle_id': bottle_id,
            }
        if not compatibility_failure(output / 'ordinary'):
            if ordinary_running:
                return {
                    'status': 'launched',
                    'exit_code': code,
                    'session_reached_running': True,
                    'bottle_id': bottle_id,
                }
            return {'status': failure_status(code, output / 'ordinary'), 'exit_code': code}
        if external or (bottle / 'repair.json').is_file():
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

        def promoted_emit(phase):
            nonlocal promoted_running
            if phase == 'running':
                promoted_running = True
                emit('repaired_running')
            else:
                emit(phase)

        code = native(cli, args, output / 'promoted', promoted_emit)
        if code in (130, 143):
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
    run_path = root / '.awiline-dev/product/runs' / run_id
    if run_path.is_symlink():
        raise ValueError('Pending repair run must not be a symlink')
    output = run_path.resolve()
    bottle = root / '.awiline-dev/state/bottles' / bottle_id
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
    lock_path = root / '.awiline-dev/state/launch-locks' / bottle_id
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
    parser = argparse.ArgumentParser(prog='awiline launch')
    parser.add_argument('--repository-root', required=True, type=Path)
    parser.add_argument('--cli', required=True, type=Path)
    parser.add_argument('--bottle', required=True)
    repair_mode = parser.add_mutually_exclusive_group()
    repair_mode.add_argument('--report-graphics-output-broken', action='store_true')
    repair_mode.add_argument('--confirm-graphics-run')
    parser.add_argument('--cwd', type=Path)
    parser.add_argument('executable', type=Path)
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    output = args.repository_root / '.awiline-dev/product/runs' / uuid4().hex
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
        if args.cwd and args.cwd.resolve() != args.executable.resolve().parent:
            raise ValueError('Working directory must be the selected application folder')
        arguments = args.arguments[1:] if args.arguments[:1] == ['--'] else args.arguments
        if args.confirm_graphics_run:
            result = confirm_graphics_repair(args.repository_root, args.bottle, args.confirm_graphics_run,
                                             args.executable)
            report_path = (args.repository_root / '.awiline-dev/product/runs' /
                           args.confirm_graphics_run / 'promotion.json')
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
    if output.is_dir() and not args.confirm_graphics_run:
        (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'event': 'finished', **result, 'report': str(report_path)}), flush=True)
    return 0 if result['status'] in ('launched', 'repaired_launched', 'repaired_progressed',
                                      'awaiting_visual_confirmation', 'repair_promoted') else 130 if result['status'] == 'cancelled' else 20 if result['status'] == 'compatibility_problem' else 21
