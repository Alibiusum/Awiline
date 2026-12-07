"""Explicit real CLI check using only the retained repository hello fixture.

No arbitrary EXE input is accepted. The fixture folder must match the built-in
profile before any execution. The fake bundle is only a resource-routing test;
it is neither installed nor represented as a signed shipping app.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher.profiles import load_builtin, tree_identity


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repository-root', required=True, type=Path)
    parser.add_argument('--cli', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root, output = args.repository_root.resolve(strict=True), args.output.resolve()
    fixture = root / '.awiline-dev/doctor/auto-launch-baseline-runtime-final-20261106/hello'
    catalog = load_builtin()
    profile = next(p for p in catalog['profiles'] if p['id'] == 'awiline-hello-x64-20261106')
    assert tree_identity(fixture) == profile['input_sha256'], 'retained harmless fixture changed; refusing execution'
    output.mkdir(parents=True, exist_ok=False)
    summary = {'completed': False, 'catalog_revision': catalog['revision'], 'cases': {}}

    def save():
        (output / 'verification.json').write_text(json.dumps(summary, indent=2) + '\n')

    def run(name, cli, folder, extra=(), cancel=False):
        command = [str(cli), 'launch', '--bottle', 'game-' + str(uuid4()),
                   '--cwd', str(folder), str(folder / 'hello.exe')]
        if extra:
            command += ['--', *extra]
        stdout, stderr = output / (name + '.stdout'), output / (name + '.stderr')
        start = time.monotonic()
        with stdout.open('wb') as out, stderr.open('wb') as err:
            process = subprocess.Popen(command, stdout=out, stderr=err)
            try:
                if cancel:
                    deadline = time.monotonic() + 10
                    while b'diagnosing' not in stdout.read_bytes() and process.poll() is None and time.monotonic() < deadline:
                        time.sleep(.02)
                    assert b'diagnosing' in stdout.read_bytes(), 'profile lookup never began'
                    process.send_signal(signal.SIGINT)
                code = process.wait(timeout=240)
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    process.wait(timeout=45)
        event = json.loads(stdout.read_text().splitlines()[-1])
        assert Path(event['report']).is_file()
        summary['cases'][name] = {'command': command, 'exit_code': code,
                                  'seconds': round(time.monotonic() - start, 3), 'event': event}
        if not cancel:
            report = json.loads(Path(event['doctor_report']).read_text())
            cleanup = json.loads(Path(event['doctor_report']).parent.joinpath('baseline/cleanup.json').read_text())
            assert cleanup['complete'] and not cleanup['remaining']
            assert not report['candidates'] and not report['retries'] and report['selected'] is None
        save()
        return code, event

    try:
        code, event = run('matched', args.cli.resolve(strict=True), fixture)
        assert code == 0 and event['status'] == 'verified_launch', event
        record = Path(event['report'])
        original = hashlib.sha256(record.read_bytes()).hexdigest()
        changed = output / 'changed-input'
        shutil.copytree(fixture, changed)
        (changed / 'extra.dat').write_bytes(b'known harmless extra input')
        code, event = run('input-mismatch', args.cli, changed)
        assert code == 0 and event['status'] == 'launch_unverified'
        assert event['profile_resolution']['status'] == 'NO_EXACT_MATCH'
        code, event = run('argument-mismatch', args.cli, fixture, ['--unprofiled-argument'])
        assert code == 0 and event['status'] == 'launch_unverified'
        bundle_cli = output / 'ResourceTest.app/Contents/Resources/awiline'
        bundle_cli.parent.mkdir(parents=True)
        shutil.copy2(args.cli, bundle_cli)
        code, event = run('missing-catalog', bundle_cli, fixture)
        assert code == 0 and event['status'] == 'launch_unverified'
        assert event['profile_resolution']['status'] == 'UNAVAILABLE'
        (bundle_cli.parent / 'builtin-profiles.json').write_text('{"command":"never executed"}')
        code, event = run('tampered-catalog', bundle_cli, fixture)
        assert code == 0 and event['status'] == 'launch_unverified'
        assert event['profile_resolution']['status'] == 'UNAVAILABLE'
        code, event = run('cancel-lookup', args.cli, fixture, cancel=True)
        assert code == 130 and event['status'] == 'cancelled'
        assert tree_identity(fixture) == profile['input_sha256']
        assert hashlib.sha256(record.read_bytes()).hexdigest() == original
        summary['completed'] = True
    finally:
        save()
    print(json.dumps({'completed': True, 'verification': str(output / 'verification.json')}))


if __name__ == '__main__':
    main()
