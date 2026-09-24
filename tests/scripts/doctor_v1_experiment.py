#!/usr/bin/env python3
"""Reproducible research harness, deliberately separate from Doctor diagnosis.

Requires reviewed archives in ROOT/downloads and a fresh Wine seed clean-1/prefix.
Does not download anything. Each experiment output must be new.
"""
import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / '.awiline-dev/doctor-v1'
spec = importlib.util.spec_from_file_location('doctor_v1_research', REPO / 'scripts/awiline-doctor-v1.py')
d = importlib.util.module_from_spec(spec); sys.modules[spec.name] = d; spec.loader.exec_module(d)
BUILD = REPO / '.awiline-dev/build/wine-11.0-freetype'
ARCHIVES = {
    'sed-4.2.1-bin': 'ae1651ffb461d69a7c51c76867a859d8addf802b85678834c0ebb402ef79b3cd',
    'libintl-0.14.4-bin': '4e2e5f2e9becb50ee9d828f2400ca4115a8887d99c3c2b8fb59b1b77e504655b',
    'libiconv-1.9.2-1-bin': '66f494fb37d2ac9367ef8398071f19db4b670a3d2ea2361f970d65195c336bd9',
}


def command(args):
    with (ROOT / 'commands.jsonl').open('a') as stream: stream.write(json.dumps(args) + '\n')
    subprocess.run(args, check=True, cwd=REPO)


def make_provider(identity, files, version, source, license_name, architecture='x86', requires=()):
    target = ROOT / 'providers' / identity; target.mkdir(parents=True)
    entries = []
    for original in files:
        payload = target / original.name; shutil.copyfile(original, payload)
        entries.append({'component': original.name.lower(), 'path': original.name, 'sha256': d.sha256_file(payload)})
    d.write_json(target / 'provider.json', {'id': identity, 'architecture': architecture, 'version': version,
                 'source': source, 'license': license_name, 'trusted': True, 'provides': [f['component'] for f in entries],
                 'requires': list(requires), 'files': entries})


def prepare():
    import zipfile
    for name, expected in ARCHIVES.items():
        archive = ROOT / 'downloads' / (name + '.zip')
        if d.sha256_file(archive) != expected: raise ValueError('archive mismatch: ' + name)
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                if Path(info.filename).is_absolute() or '..' in Path(info.filename).parts: raise ValueError('unsafe ZIP')
            z.extractall(ROOT / 'packages' / name)
    build = ROOT / 'fixture-build'; build.mkdir()
    for component in ('arithmetic_core', 'late_plugin'):
        command(['i686-w64-mingw32-gcc', '-shared', '-O2', str(REPO / 'tests/windows/doctor_dependency_library.c'),
                 '-o', str(build / (component + '.dll')), '-Wl,--out-implib,' + str(build / (component + '.a'))])
    command(['x86_64-w64-mingw32-gcc', '-shared', '-O2', str(REPO / 'tests/windows/doctor_dependency_library.c'),
             '-o', str(build / 'x64.dll')])
    (build / 'x64').mkdir(); shutil.copyfile(build / 'x64.dll', build / 'x64/arithmetic_core.dll')
    command(['i686-w64-mingw32-gcc', '-O2', str(REPO / 'tests/windows/doctor_dependency_client.c'),
             str(build / 'arithmetic_core.a'), '-o', str(build / 'opaque.exe')])
    command(['i686-w64-mingw32-gcc', '-O2', '-DDYNAMIC_COMPONENT="late_plugin.dll"',
             str(REPO / 'tests/windows/doctor_dependency_client.c'), '-o', str(build / 'dynamic.exe')])
    for identity, files, arch in [
        ('controlled-core', [build / 'arithmetic_core.dll'], 'x86'),
        ('controlled-plugin', [build / 'late_plugin.dll'], 'x86'),
        ('controlled-bundle', [build / 'arithmetic_core.dll', build / 'late_plugin.dll'], 'x86'),
        ('controlled-wrong-arch', [build / 'x64/arithmetic_core.dll'], 'x64')]:
        make_provider(identity, files, '1', 'local:tests/windows/doctor_dependency_library.c', 'Awiline project test source', arch)
    iconv = ROOT / 'packages/libiconv-1.9.2-1-bin/bin'
    make_provider('gnuwin32-iconv', [iconv / 'libiconv2.dll'], '1.9.2',
                  'https://gnuwin32.sourceforge.net/packages/libiconv.htm', 'LGPL-2.0-or-later')
    make_provider('gnuwin32-charset', [iconv / 'libcharset1.dll'], '1.9.2',
                  'https://gnuwin32.sourceforge.net/packages/libiconv.htm', 'LGPL-2.0-or-later')
    make_provider('gnuwin32-intl', [ROOT / 'packages/libintl-0.14.4-bin/bin/libintl3.dll'], '0.14.4',
                  'https://gnuwin32.sourceforge.net/packages/libintl.htm', 'LGPL-2.0-or-later', requires=['libiconv2.dll'])
    # Providers contain generic components. No app names enter their capabilities.
    d.write_json(ROOT / 'provider-catalog-frozen.json', d.load_providers(ROOT / 'providers'))
    for case, filename in [('static', 'opaque.exe'), ('dynamic', 'dynamic.exe')]:
        prefix = d.clone_prefix(ROOT / 'clean-1/prefix', ROOT / ('seed-' + case))
        folder = prefix / 'drive_c/subject'; folder.mkdir()
        shutil.copyfile(build / filename, folder / filename)
    prefix = d.clone_prefix(ROOT / 'clean-1/prefix', ROOT / 'seed-real')
    folder = prefix / 'drive_c/subject'
    shutil.copytree(ROOT / 'packages/sed-4.2.1-bin', folder)
    (folder / 'bin/input.txt').write_bytes(b'alpha one\nkeep alpha\nomega\n')
    (folder / 'bin/transform.sed').write_text('s/alpha/BETA/g\n')
    d.write_json(ROOT / 'real-before-doctor.json', {
        'created_at': d.datetime.now(d.timezone.utc).isoformat(), 'application': 'GNU sed, GnuWin32 port',
        'version': '4.2.1', 'license': 'GPL-3.0-or-later',
        'source': 'https://gnuwin32.sourceforge.net/packages/sed.htm',
        'archive_sha256': ARCHIVES['sed-4.2.1-bin'], 'executable_sha256': d.sha256_file(folder / 'bin/sed.exe'),
        'seed': str(ROOT / 'clean-1/prefix'), 'runtime': str(BUILD),
        'doctor_code_sha256': d.sha256_file(REPO / 'scripts/awiline-doctor-v1.py'),
        'provider_catalog_sha256': d.sha256_file(ROOT / 'provider-catalog-frozen.json'),
        'researcher_knowledge': 'Official package pages list separate dependencies. Investigator knows identity; '
                              'selection is intentionally dependency-enriched, not random. No workaround or provider selection is sent to Doctor.',
        'engine_input': 'source prefix, executable path, runtime, complete local catalog, arguments',
        'functional_oracle': {'arguments': ['-b', '-f', 'transform.sed', 'input.txt'],
                              'expected_stdout_hex': b'BETA one\nkeep BETA\nomega\n'.hex()}})


def extend_catalog():
    import zipfile
    archive = ROOT / 'downloads/regex-2.7-bin.zip'
    if d.sha256_file(archive) != '64d7c7f2fc9e121d468e676af9fa3b074d552aefb8529221dd4c832baa186767':
        raise ValueError('regex archive mismatch')
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if Path(name).is_absolute() or '..' in Path(name).parts: raise ValueError('unsafe ZIP')
        z.extractall(ROOT / 'packages/regex-2.7-bin')
    make_provider('gnuwin32-regex', [ROOT / 'packages/regex-2.7-bin/bin/regex2.dll'], '2.7',
                  'https://gnuwin32.sourceforge.net/packages/regex.htm', 'LGPL-2.1-or-later')
    d.write_json(ROOT / 'provider-catalog-expanded.json', d.load_providers(ROOT / 'providers'))


def run(case, output):
    if case == 'real': prefix = ROOT / 'seed-real/prefix'; relative = Path('drive_c/subject/bin/sed.exe'); args = ['-b', '-f', 'transform.sed', 'input.txt']
    elif case == 'static': prefix = ROOT / 'seed-static/prefix'; relative = Path('drive_c/subject/opaque.exe'); args = []
    else: prefix = ROOT / 'seed-dynamic/prefix'; relative = Path('drive_c/subject/dynamic.exe'); args = []
    result = d.experiment(prefix, prefix / relative, BUILD, ROOT / 'providers', ROOT / output, args, 20)
    expected = b'BETA one\nkeep BETA\nomega\n' if case == 'real' else b'40\r\n'
    verify(ROOT / output, result, expected)


def verify(output, result, expected):
    retry = result.get('retry_run')
    passed = bool(retry and retry['exit_code'] == 0 and not retry['missing_dependencies'] and not retry['crash_artifacts']
                  and Path(retry['stdout']).read_bytes() == expected)
    d.write_json(output / 'functional-verification.json', {
        'verified_by': 'separate research harness, after Doctor ranking/retry', 'expected_stdout_hex': expected.hex(),
        'actual_stdout_hex': Path(retry['stdout']).read_bytes().hex() if retry else None, 'functional_success': passed})
    if not passed: raise AssertionError('functional output mismatch; inspect evidence')
    print('FUNCTIONAL OUTPUT VERIFIED:', output)


def repeat():
    expected = b'BETA one\nkeep BETA\nomega\n'
    arguments = ['-b', '-f', 'transform.sed', 'input.txt']
    relative = Path('drive_c/subject/bin/sed.exe')
    successful = ROOT / 'phase-b-binary-oracle/retry/prefix'
    # Prefix processes were stopped by execute(); a clone of the repaired state is cold.
    prefix = d.clone_prefix(successful, ROOT / 'phase-b-cold')
    runtime = d.v0.read_manifest(BUILD, ROOT / 'version-probe-prefix').serializable()
    cold = d.execute(runtime, prefix, prefix / relative, prefix.parent, arguments, 20)
    verify(prefix.parent, {'retry_run': cold}, expected)
    run('real', 'phase-b-independent')
    # Change both executable filename and directory in another source seed.
    prefix = d.clone_prefix(ROOT / 'seed-real/prefix', ROOT / 'seed-renamed')
    (prefix / 'drive_c/subject').rename(prefix / 'drive_c/unrelated-location')
    opaque = prefix / 'drive_c/unrelated-location/bin/OpaqueProbe.exe'
    (opaque.parent / 'sed.exe').rename(opaque)
    result = d.experiment(prefix, opaque, BUILD, ROOT / 'providers', ROOT / 'phase-b-renamed', arguments, 20)
    verify(ROOT / 'phase-b-renamed', result, expected)
    # Remove each selected component separately; verify causal necessity, including transitive imports.
    for name in ('libintl3.dll', 'libiconv2.dll', 'regex2.dll'):
        sandbox = ROOT / ('ablation-' + name)
        prefix = d.clone_prefix(successful, sandbox)
        (prefix / relative.parent / name).unlink()
        installed = json.loads((prefix / '.doctor-dependencies.json').read_text())
        d.write_json(prefix / '.doctor-dependencies.json', [p for p in installed if p['component'] != name])
        record = d.execute(runtime, prefix, prefix / relative, sandbox, arguments, 20)
        passed = record['exit_code'] != 0 and name in record['missing_dependencies']
        d.write_json(sandbox / 'ablation-verification.json', {'removed': name, 'failure_returned': passed})
        if not passed: raise AssertionError('ablation did not restore missing component')
        print('ABLATION VERIFIED:', name)


def init_seed(name):
    import os
    seed = ROOT / name; seed.mkdir()
    env = d.isolated_env(seed); (seed / 'prefix').mkdir()
    env['WINEDEBUG'] = '-all'
    with (seed / 'wineboot.log').open('wb') as log:
        result = subprocess.run([str(BUILD / 'wine'), 'wineboot', '--init'], env=env, stdout=log, stderr=log, timeout=60)
    subprocess.run([str(BUILD / 'server/wineserver'), '-k'], env=env, check=True)
    subprocess.run([str(BUILD / 'server/wineserver'), '-w'], env=env, check=True, timeout=15)
    redirected = []
    for directory, dirs, files in os.walk(seed / 'prefix', followlinks=False):
        for name in dirs + files:
            path = Path(directory) / name
            if path.is_symlink() and seed not in path.resolve().parents:
                target = os.readlink(path); path.unlink()
                if target != '/':
                    replacement = seed / 'prefix/drive_c/isolated-user-data' / str(len(redirected))
                    replacement.mkdir(parents=True); path.symlink_to(replacement)
                redirected.append({'link': str(path), 'old_target': target})
    d.write_json(seed / 'seed-creation.json', {'wineboot_exit': result.returncode, 'runtime': str(BUILD), 'redirected_links': redirected})
    if result.returncode: raise RuntimeError('wineboot failed')
    return seed / 'prefix'


def clean_reproduction():
    clean = init_seed('clean-2')
    prefix = d.clone_prefix(clean, ROOT / 'seed-real-clean-2')
    shutil.copytree(ROOT / 'seed-real/prefix/drive_c/subject', prefix / 'drive_c/subject')
    result = d.experiment(prefix, prefix / 'drive_c/subject/bin/sed.exe', BUILD, ROOT / 'providers',
                          ROOT / 'phase-b-clean-2', ['-b', '-f', 'transform.sed', 'input.txt'], 20)
    verify(ROOT / 'phase-b-clean-2', result, b'BETA one\nkeep BETA\nomega\n')


def adversarial():
    prefix = d.clone_prefix(ROOT / 'seed-static/prefix', ROOT / 'seed-static-renamed')
    (prefix / 'drive_c/subject').rename(prefix / 'drive_c/moved')
    executable = prefix / 'drive_c/moved/Anything.exe'
    (executable.parent / 'opaque.exe').rename(executable)
    result = d.experiment(prefix, executable, BUILD, ROOT / 'providers', ROOT / 'phase-a-renamed', [], 20)
    verify(ROOT / 'phase-a-renamed', result, b'40\r\n')
    # Original v0 negative control: error 126 proves a missing module, but stderr names none.
    prefix = d.clone_prefix(ROOT / 'clean-1/prefix', ROOT / 'seed-unnamed')
    target = prefix / 'drive_c/subject'; target.mkdir()
    command(['i686-w64-mingw32-gcc', '-O2', str(REPO / 'tests/windows/missing_dll_probe.c'), '-o', str(target / 'Opaque.exe')])
    result = d.experiment(prefix, target / 'Opaque.exe', BUILD, ROOT / 'providers', ROOT / 'phase-a-unnamed', [], 20)
    assert result['baseline_run']['failure']['failure_class'] == 'MISSING_DEPENDENCY'
    assert not result['ranked_plans'] and not result['retry_run']
    # A parent exits 0 even though its child cannot resolve an imported DLL.
    prefix = d.clone_prefix(ROOT / 'seed-static/prefix', ROOT / 'seed-child')
    target = prefix / 'drive_c/subject'
    command(['i686-w64-mingw32-gcc', '-O2', str(REPO / 'tests/windows/doctor_dependency_parent.c'), '-o', str(target / 'parent.exe')])
    result = d.experiment(prefix, target / 'parent.exe', BUILD, ROOT / 'providers', ROOT / 'phase-a-child', [], 20)
    assert result['baseline_run']['exit_code'] == 0
    assert result['baseline_run']['outcome'] == 'FAILED'
    verify(ROOT / 'phase-a-child', result, b'40\r\nchild_status=0\r\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['init', 'prepare', 'extend-catalog', 'static', 'dynamic', 'real', 'repeat', 'clean', 'adversarial'])
    parser.add_argument('--output')
    parser.add_argument('--root', type=Path, default=ROOT, help='Fresh research directory; archives must already be in downloads/')
    args = parser.parse_args()
    ROOT = args.root.resolve()
    ROOT.mkdir(parents=True, exist_ok=True)
    if args.action == 'init': init_seed('clean-1')
    elif args.action == 'prepare': prepare()
    elif args.action == 'extend-catalog': extend_catalog()
    elif args.action == 'repeat': repeat()
    elif args.action == 'clean': clean_reproduction()
    elif args.action == 'adversarial': adversarial()
    else: run(args.action, args.output or ('phase-' + args.action))
