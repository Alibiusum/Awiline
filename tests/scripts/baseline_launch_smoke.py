"""Explicit real-runtime verification; never runs in unittest discovery.

Builds and runs only the two harmless sources in tests/pe-smoke. All Windows
execution goes through the given checkout's Awiline CLI with owned prefixes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import time
from uuid import uuid4


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repository-root', required=True, type=Path)
    parser.add_argument('--cli', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root, output = args.repository_root.resolve(strict=True), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    results = {'commands': [], 'runs': {}, 'versions': {}, 'completed': False}

    def save():
        (output / 'verification.json').write_text(json.dumps(results, indent=2) + '\n')

    def build(name, source):
        folder = output / name
        folder.mkdir()
        exe = folder / (name + '.exe')
        command = ['x86_64-w64-mingw32-gcc', '-O2', '-o', str(exe), str(root / source)]
        results['commands'].append(command)
        subprocess.run(command, check=True)
        return exe

    def launch(name, exe, game_id, cancel=False):
        command = [str(args.cli.resolve(strict=True)), 'launch', '--bottle', game_id,
                   '--cwd', str(exe.parent), str(exe)]
        results['commands'].append(command)
        stdout, stderr = output / (name + '.stdout'), output / (name + '.stderr')
        with stdout.open('wb') as out, stderr.open('wb') as err:
            process = subprocess.Popen(command, stdout=out, stderr=err)
            try:
                if cancel:
                    deadline = time.monotonic() + 180
                    ready = None
                    while process.poll() is None and time.monotonic() < deadline:
                        # Only this fixture's marker in this new run's own prefix.
                        for run in (root / '.awiline-dev/product/runs').iterdir():
                            if run.name in existing_runs:
                                continue
                            marker = run / 'doctor/baseline/stdout.txt'
                            if marker.is_file() and b'AWILINE_BASELINE_WAIT_READY' in marker.read_bytes():
                                ready = marker
                                break
                        if ready is not None:
                            break
                        time.sleep(.05)
                    if ready is None:
                        raise AssertionError('wait fixture did not reach its own readiness marker')
                    process.send_signal(signal.SIGINT)
                code = process.wait(timeout=240)
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    process.wait(timeout=45)
        events = []
        for line in stdout.read_text().splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get('event') == 'finished':
                events.append(event)
        assert len(events) == 1, (name, stdout.read_text(), stderr.read_text())
        event = events[0]
        report = Path(event['report'])
        doctor = json.loads(report.with_name('doctor').joinpath('report.json').read_text())
        cleanup = json.loads(report.with_name('doctor').joinpath('baseline/cleanup.json').read_text())
        assert cleanup['complete'] and not cleanup['remaining'], cleanup
        assert not doctor['retries'] and not doctor['candidates'] and doctor['selected'] is None, doctor
        assert doctor['registration']['execution_mode'] == 'BASELINE_ONLY'
        assert not (root / '.awiline-dev/state/bottles' / game_id).exists()
        results['runs'][name] = {'exit_code': code, 'event': event,
                                'report_sha256': sha(report), 'cleanup': cleanup}
        save()
        return code, event, doctor

    try:
        results['versions']['compiler'] = subprocess.check_output(['x86_64-w64-mingw32-gcc', '--version'], text=True).splitlines()[0]
        results['versions']['cli_sha256'] = sha(args.cli)
        hello = build('hello', 'tests/pe-smoke/hello.c')
        wait = build('wait', 'tests/pe-smoke/baseline_wait.c')
        inputs = {str(p): sha(p) for p in (hello, wait)}
        results['inputs'] = inputs
        game = 'game-' + str(uuid4())
        code, event, doctor = launch('first', hello, game)
        assert code == 0 and event['status'] == 'launch_unverified', event
        assert doctor['outcome'] == 'UNKNOWN' and doctor['baseline']['exit_code'] == 0
        first_report = Path(event['report'])
        first_hash = sha(first_report)
        code, event, doctor = launch('repeat', hello, game)
        assert code == 0 and event['status'] == 'launch_unverified'
        assert first_report != Path(event['report']) and sha(first_report) == first_hash
        code, event, doctor = launch('timeout', wait, 'game-' + str(uuid4()))
        assert code == 0 and event['status'] == 'launch_unverified'
        assert doctor['baseline']['timed_out'] and doctor['outcome'] == 'UNKNOWN'
        state = Path(event['doctor_report']).parent / 'baseline/prefix/drive_c/doctor-input/baseline-owned-state.txt'
        assert state.read_text() == 'owned diagnostic state\n'
        state_hash = sha(state)
        existing_runs = {p.name for p in (root / '.awiline-dev/product/runs').iterdir()}
        code, event, doctor = launch('cancel', wait, 'game-' + str(uuid4()), cancel=True)
        assert code == 130 and event['status'] == 'cancelled', event
        assert any(e.startswith('Cancelled') for e in doctor['errors'])
        assert sha(state) == state_hash, 'cancellation changed the preceding run state'
        assert {str(p): sha(p) for p in (hello, wait)} == inputs
        assert sorted(p.name for p in hello.parent.iterdir()) == ['hello.exe']
        assert sorted(p.name for p in wait.parent.iterdir()) == ['wait.exe']
        results['completed'] = True
    finally:
        save()
    print(json.dumps({'completed': True, 'verification': str(output / 'verification.json')}))


if __name__ == '__main__':
    main()
