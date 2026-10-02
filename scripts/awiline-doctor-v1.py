#!/usr/bin/env python3
"""Deterministic, local-only dependency experiments. Never promotes a working bottle."""
import argparse
import hashlib
import importlib.util
import itertools
import json
import os
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location('awiline_doctor_v0', Path(__file__).with_name('awiline-doctor-v0.py'))
v0 = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = v0
_spec.loader.exec_module(v0)
FAILURE_CLASSES = {'TEXT_FONT', 'MISSING_DEPENDENCY', 'ARCH_EXECUTION', 'GRAPHICS', 'DOTNET', 'AUDIO', 'UNKNOWN'}
OVERRIDES = {'WINEDLLOVERRIDES': 'mscoree,mshtml=', 'WINEDEBUG': '+seh,+loaddll'}


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''): h.update(chunk)
    return h.hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def analyze_pe(path):
    """Bounded read-only PE headers, import/delay-import names and CLR directory."""
    data = Path(path).read_bytes()
    def unpack(fmt, offset):
        if offset < 0 or offset + struct.calcsize(fmt) > len(data): raise ValueError('truncated PE')
        return struct.unpack_from(fmt, data, offset)
    if data[:2] != b'MZ': raise ValueError('not a PE executable')
    pe, = unpack('<I', 0x3c)
    if data[pe:pe + 4] != b'PE\0\0': raise ValueError('invalid PE signature')
    machine, count, _, _, _, opt_size, _ = unpack('<HHIIIHH', pe + 4)
    opt = pe + 24
    magic, = unpack('<H', opt)
    if magic not in (0x10b, 0x20b) or count > 96: raise ValueError('unsupported PE headers')
    directory_offset = 96 if magic == 0x10b else 112
    base, = unpack('<I' if magic == 0x10b else '<Q', opt + (28 if magic == 0x10b else 24))
    header_size, = unpack('<I', opt + 60)
    directories, = unpack('<I', opt + directory_offset - 4)
    sections = [unpack('<IIII', opt + opt_size + i * 40 + 8) for i in range(count)]
    def offset(rva):
        if 0 <= rva < min(header_size, len(data)): return rva
        for virtual_size, start, raw_size, raw in sections:
            if start <= rva < start + min(max(virtual_size, raw_size), raw_size):
                result = raw + rva - start
                if result < len(data): return result
        raise ValueError('PE RVA outside file-backed sections')
    def directory(index):
        if index >= directories or directory_offset + (index + 1) * 8 > opt_size: return (0, 0)
        return unpack('<II', opt + directory_offset + index * 8)
    def dll_name(rva):
        start = offset(rva)
        end = data.find(b'\0', start, min(start + 512, len(data)))
        if end < 0: raise ValueError('unterminated PE import name')
        return data[start:end].decode('ascii', errors='strict').lower()
    def imports(index, stride):
        rva, size = directory(index)
        result = []
        if rva:
            for i in range(min(size // stride, 4096)):
                entry = unpack('<' + 'I' * (stride // 4), offset(rva + i * stride))
                if not any(entry): break
                name = entry[3] if index == 1 else entry[1] - (0 if entry[0] & 1 else base)
                result.append(dll_name(name))
        return sorted(set(result))
    return {'sha256': sha256_file(path), 'size': len(data),
            'architecture': {0x14c: 'x86', 0x8664: 'x64', 0xaa64: 'arm64'}.get(machine, f'unknown:{machine:x}'),
            'imports': imports(1, 20), 'delay_imports': imports(13, 32),
            'clr_header': bool(directory(14)[0]), 'imports_are_exhaustive': False}


IMPORT_ERROR = re.compile(r'(?:(?P<pid>[0-9a-f]+):)?err:module:import_dll Library (?P<dll>[^\s]+\.dll) \(which is needed by L?"(?P<importer>[^"]+)"\) not found', re.I)
DYNAMIC_ERROR = re.compile(r'LoadLibrary(?:A|W)?\([L]?"(?P<dll>[^"\\/]+\.dll)"\) failed(?::| with)?\s*(?:126|0x7e)\b', re.I)


def diagnose(text, pe, crashes=()):
    evidence = []
    static = set(pe.get('imports', [])) | set(pe.get('delay_imports', []))
    for line in text.splitlines():
        match = IMPORT_ERROR.search(line) or DYNAMIC_ERROR.search(line)
        if match:
            item = match.groupdict()
            component = item['dll'].lower()
            evidence.append({'component': component, 'source': 'loader_or_stderr', 'line': line,
                             'process_id': item.get('pid'), 'importing_module': item.get('importer'),
                             'static_import': component in static})
    if evidence:
        return {'failure_class': 'MISSING_DEPENDENCY',
                'missing_components': sorted({e['component'] for e in evidence}), 'evidence': evidence}
    unnamed = re.search(r'LoadLibrary(?:A|W)? failed(?: with|:)\s*(?:126|0x7e)\b|'
                        r'err:module:.*failed, status c0000135', text, re.I)
    if unnamed:
        return {'failure_class': 'MISSING_DEPENDENCY', 'missing_components': [],
                'evidence': [{'source': 'loader_or_stderr', 'line': unnamed.group(0),
                              'component': None, 'limitation': 'component name not observed; no provider can be selected'}]}
    subsystem = crashes[0].get('subsystem', 'UNKNOWN') if crashes else 'UNKNOWN'
    return {'failure_class': subsystem if subsystem in FAILURE_CLASSES else 'UNKNOWN',
            'missing_components': [], 'evidence': list(crashes)}


def load_providers(root):
    """Local, reviewed manifest catalog. No fetching or installer execution."""
    providers = []
    for path in sorted(Path(root).rglob('*.json')):
        item = json.loads(path.read_text())
        for key in ('id', 'architecture', 'version', 'source', 'license', 'trusted', 'files', 'provides'):
            if key not in item: raise ValueError(f'{path}: missing {key}')
        if item['trusted'] is not True or not item['license'] or not item['source']:
            raise ValueError(f'{path}: unreviewed source/license')
        if item['architecture'] not in {'x86', 'x64', 'arm64'}: raise ValueError('invalid provider architecture')
        provided = []
        for file in item['files']:
            component = file['component'].lower()
            if not re.fullmatch(r'[a-z0-9_.+-]+\.dll', component): raise ValueError('invalid DLL component name')
            relative = Path(file['path'])
            payload = (path.parent / relative).resolve()
            if relative.is_absolute() or '..' in relative.parts or path.parent.resolve() not in payload.parents:
                raise ValueError('provider path escapes catalog entry')
            if sha256_file(payload) != file['sha256']: raise ValueError('provider hash mismatch')
            if analyze_pe(payload)['architecture'] != item['architecture']: raise ValueError('provider architecture mismatch')
            provided.append(component)
            file['component'] = component
            file['resolved_path'] = str(payload)
        if len(provided) != len(set(provided)) or sorted(provided) != sorted(c.lower() for c in item['provides']):
            raise ValueError('provides must exactly describe payload files')
        item['provides'] = sorted(provided)
        item['requires'] = sorted(c.lower() for c in item.get('requires', []))
        item['availability'] = 'local'  # Do not trust claimed installation state.
        item['manifest_sha256'] = sha256_file(path)
        providers.append(item)
    if len({p['id'] for p in providers}) != len(providers): raise ValueError('duplicate provider id')
    if len(providers) > 16: raise ValueError('research catalog limited to 16 providers')
    return providers


def rank_provider_plans(failure, architecture, providers):
    """Only technical evidence enters this API; no application identity or path."""
    if failure.get('failure_class') != 'MISSING_DEPENDENCY': return []
    missing = set(c.lower() for c in failure.get('missing_components', []))
    if not missing: return []
    required_versions = failure.get('required_versions', {})
    eligible = [p for p in providers if p['architecture'] == architecture and p.get('trusted') is True
                and p.get('availability') in {'installed', 'local'}
                and all(required_versions.get(c, p['version']) == p['version'] for c in p['provides'])]
    plans = []
    # Small, explicit research bound; enumerates closures, not recipes for programs.
    for count in range(1, min(4, len(eligible)) + 1):
        for group in itertools.combinations(eligible, count):
            provided = [c.lower() for p in group for c in p['provides']]
            if len(provided) != len(set(provided)): continue  # Never overwrite competing providers.
            needed = missing | {c.lower() for p in group for c in p.get('requires', [])}
            if not needed.issubset(provided): continue
            # Discard providers not connected to the missing-component dependency closure.
            connected = set(missing)
            used = set()
            for _ in group:
                for p in group:
                    if connected.intersection(c.lower() for c in p['provides']):
                        used.add(p['id']); connected.update(c.lower() for c in p.get('requires', []))
            if len(used) != count: continue
            ids = sorted(p['id'] for p in group)
            score = [len(provided), sum(p['availability'] != 'installed' for p in group), count]
            plans.append({'provider_ids': ids, 'components': sorted(provided), 'mutation_files': len(provided),
                          'score': score, 'reason': 'exact components and architecture; dependency closure satisfied; '
                          'fewest app-local DLLs, then already installed sources; known version constraints enforced'})
    return sorted(plans, key=lambda p: (p['score'], p['provider_ids']))


def provider_target_eligibility(failure, prefix, executable):
    """This research runner only supports app-local, same-architecture importers.

    Refuse child configurations that need another install destination instead
    of applying the launcher's architecture to an observed different child.
    Unattributed dynamic stderr retains the launched-process assumption.
    """
    architecture = analyze_pe(executable)['architecture']
    checked = []
    for item in failure.get('evidence', []):
        importer = item.get('importing_module')
        if not importer: continue
        windows_path = PureWindowsPath(importer)
        if windows_path.drive.lower() != 'c:' or not windows_path.root:
            return {'supported': False, 'reason': 'importer path cannot be mapped safely', 'importer': importer}
        path = (prefix / 'drive_c').joinpath(*windows_path.parts[1:]).resolve()
        if prefix.resolve() not in path.parents or path.parent != executable.resolve().parent or not path.is_file():
            return {'supported': False, 'reason': 'importer is outside supported app directory or unavailable', 'importer': importer}
        if analyze_pe(path)['architecture'] != architecture:
            return {'supported': False, 'reason': 'mixed-architecture importer requires a separate target', 'importer': importer}
        checked.append(importer)
    return {'supported': True, 'architecture': architecture, 'checked_importers': sorted(set(checked)),
            'dynamic_stderr_attribution': 'assumed launched process when no importer is named'}


def tree_inventory(root, prefix=None):
    """Content hashes, not mtimes. Does not traverse symlinks."""
    result = {}
    root = Path(root)
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in sorted(dirs + files):
            path = Path(directory) / name
            key = str(path.relative_to(root))
            if path.is_symlink():
                target = os.readlink(path)
                if prefix: target = target.replace(str(prefix), '<PREFIX>')
                result[key] = {'symlink': target}
            elif path.is_file():
                result[key] = {'size': path.stat().st_size, 'sha256': sha256_file(path)}
    return result


def environment_fingerprint(prefix, runtime, overrides):
    prefix = Path(prefix).resolve()
    registry = {p.name: {'sha256': sha256_file(p), 'size': p.stat().st_size} for p in sorted(prefix.glob('*.reg'))}
    # Registry exact hashes intentionally retain volatile changes; equal EXEs do not imply equal state.
    files = tree_inventory(prefix / 'drive_c', prefix)
    metadata = {p.name: sha256_file(p) for p in sorted(prefix.iterdir())
                if p.is_file() and not p.is_symlink() and p.suffix != '.reg'}
    installed = prefix / '.doctor-dependencies.json'
    body = {'runtime': runtime, 'registry': registry, 'drive_c_inventory': files,
            'prefix_metadata': metadata, 'drive_mappings': tree_inventory(prefix / 'dosdevices', prefix),
            'installed_dependencies': json.loads(installed.read_text()) if installed.exists() else [],
            'overrides': overrides}
    return {'sha256': digest(body), **body}


def compare_records(old, new):
    old_missing = set(old['failure'].get('missing_components', []))
    new_missing = set(new['failure'].get('missing_components', []))
    old_crashes = {c['signature'] for c in old['crash_artifacts']}
    new_crashes = {c['signature'] for c in new['crash_artifacts']}
    failed = lambda r: bool(r['failure']['failure_class'] == 'MISSING_DEPENDENCY' or r['crash_artifacts'] or r['exit_code'] not in (0, None))
    blocker = 'PRESENT' if old_missing & new_missing or old_crashes & new_crashes else 'ABSENT'
    if blocker == 'PRESENT': progress = 'SAME_FAILURE'
    elif not failed(old) and failed(new): progress = 'REGRESSED'
    elif new_crashes: progress = 'DIFFERENT_FAILURE'
    elif new['exit_code'] not in (0, None) and not new_missing: progress = 'DIFFERENT_FAILURE'
    elif old_missing and (new_missing or new['exit_code'] == 0 or new.get('window_visible')
                         or new['duration_seconds'] >= old['duration_seconds'] + 5): progress = 'PROGRESSED'
    elif old_crashes and not failed(new) and new['duration_seconds'] >= old['duration_seconds'] + 5: progress = 'PROGRESSED'
    else: progress = 'SUCCESS_UNKNOWN'
    # Application-specific output verification is deliberately outside diagnosis/ranking.
    return {'compatibility': progress, 'original_blocker': blocker if old_missing or old_crashes else 'UNKNOWN',
            'functional': 'UNVERIFIED', 'new_failure_class': new['failure']['failure_class'] if failed(new) else None}


def isolated_env(sandbox):
    # Do not inherit WINEPATH, DLL overrides, DYLD injection, or host HOME from the parent shell.
    result = {key: os.environ[key] for key in ('PATH', 'LANG', 'LC_ALL', 'DISPLAY') if key in os.environ}
    for name in ('home', 'temp'): (sandbox / name).mkdir(exist_ok=True)
    return {**result, **OVERRIDES, 'WINEPREFIX': str(sandbox / 'prefix'),
            'HOME': str(sandbox / 'home'), 'TMPDIR': str(sandbox / 'temp')}


def clone_prefix(source, sandbox):
    sandbox.mkdir(parents=True, exist_ok=False)
    prefix = v0.clone_isolated_prefix(Path(source), sandbox / 'prefix')
    for directory, dirs, files in os.walk(sandbox, followlinks=False):
        for name in dirs + files:
            path = Path(directory) / name
            if path.is_symlink() and sandbox.resolve() not in path.resolve().parents:
                raise ValueError(f'outgoing symlink remains after clone: {path}')
    return prefix


def apply_plan(prefix, executable, plan, providers):
    if prefix.resolve() not in executable.resolve().parents: raise ValueError('target executable outside clone')
    applied = []
    for provider in providers:
        if provider['id'] not in plan['provider_ids']: continue
        for file in provider['files']:
            source = Path(file['resolved_path'])
            if sha256_file(source) != file['sha256']: raise ValueError('payload changed since catalog freeze')
            target = executable.parent / file['component']
            if target.exists() or target.is_symlink(): raise ValueError(f'refusing to overwrite {target}')
            shutil.copyfile(source, target)
            applied.append({'provider_id': provider['id'], 'component': file['component'],
                            'sha256': sha256_file(target), 'path': str(target.relative_to(prefix))})
    write_json(prefix / '.doctor-dependencies.json', applied)
    return applied


def process_observation(root_pid, known):
    result = subprocess.run(['/bin/ps', '-axo', 'pid=,ppid=,comm='], text=True, capture_output=True, timeout=5)
    rows = []
    for line in result.stdout.splitlines():
        columns = line.strip().split(None, 2)
        if len(columns) == 3:
            rows.append((int(columns[0]), int(columns[1]), columns[2]))
    ids = {root_pid} | set(known)
    for _ in range(8):
        new = ids | {pid for pid, parent, _ in rows if parent in ids}
        if new == ids: break
        ids = new
    for pid, parent, command in rows:
        if pid in ids: known[pid] = {'pid': pid, 'parent_pid': parent, 'command': command}


def stop_prefix_server(server, env):
    for flag in ('-k', '-w'):
        result = subprocess.run([str(server), flag], env=env, capture_output=True, timeout=15)
        # Same rule as v2: -k returns 1 when the prefix server has already stopped.
        # A successful -w remains mandatory to establish that cleanup completed.
        if result.returncode not in ((0, 1) if flag == '-k' else (0,)):
            result.check_returncode()


def execute(runtime, prefix, executable, sandbox, arguments, timeout, *, observer=None, diagnostics=False,
            enable_builtin_clr=False, environment_overrides=None):
    env = isolated_env(sandbox)
    overrides = dict(OVERRIDES)
    if enable_builtin_clr:
        overrides['WINEDLLOVERRIDES'] = 'mscoree=b;mshtml='
        env.update(overrides)
    if environment_overrides:
        if set(environment_overrides) != {'DYLD_LIBRARY_PATH', 'WINEDLLOVERRIDES'}:
            raise ValueError('graphics retry environment contains unsupported variables')
        expected_library = (Path(sandbox) / 'awiline-support/graphics/moltenvk').resolve()
        if (Path(environment_overrides['DYLD_LIBRARY_PATH']).resolve() != expected_library
                or not (expected_library / 'libMoltenVK.dylib').is_file()):
            raise ValueError('MoltenVK injection must resolve inside this retry')
        if environment_overrides['WINEDLLOVERRIDES'] != 'd3d11=n;d3d10core=n':
            raise ValueError('graphics retry DLL override policy is unsupported')
        existing = overrides.get('WINEDLLOVERRIDES', '')
        overrides['WINEDLLOVERRIDES'] = ';'.join(x for x in (existing, environment_overrides['WINEDLLOVERRIDES']) if x)
        env.update(overrides)
        env['DYLD_LIBRARY_PATH'] = str(expected_library)
    if diagnostics:
        overrides['WINEDEBUG'] += ',+pid,+mmdevapi,+xaudio2'
        env.update(overrides)
    before = environment_fingerprint(prefix, runtime, overrides)
    write_json(sandbox / 'environment-before.json', before)
    before_files = tree_inventory(prefix / 'drive_c', prefix)
    from doctor.evidence import diagnostic_snapshot, bounded_text
    diagnostic_files_before = diagnostic_snapshot(prefix, before_files) if diagnostics else {}
    diagnostic_scopes = [str(executable.parent.relative_to(prefix/'drive_c')), 'users', 'windows/temp', '.doctor-external']
    roots = [prefix / 'drive_c', sandbox / 'external']
    before_artifacts = v0.artifact_snapshot(roots)
    pe = analyze_pe(executable)
    started_at = datetime.now(timezone.utc).isoformat()
    start = time.monotonic(); timed_out = False; observed = None; processes = {}
    stdout = sandbox / 'stdout.txt'; stderr = sandbox / 'wine.log'
    wine = Path(runtime['wine_path'])
    with stdout.open('wb') as out, stderr.open('wb') as err:
        process = subprocess.Popen([str(wine), str(executable), *arguments], cwd=executable.parent,
                                   env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
        try:
            process_observation(process.pid, processes)
            next_window = start + 4
            while process.poll() is None and time.monotonic() - start < timeout:
                if observer:
                    observer(process.pid, time.monotonic() - start)
                try: process.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    process_observation(process.pid, processes)
                    if time.monotonic() >= next_window:
                        observed = v0.probe_windows(process.pid) or observed
                        next_window = time.monotonic() + 8
            timed_out = process.poll() is None
        finally:
            if process.poll() is None:
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
                try: process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL); process.wait()
            # Kill only the explicitly isolated prefix, including Wine's detached children.
            server = wine.parent / 'server/wineserver'
            stop_prefix_server(server, env)
    exit_code = None if timed_out else process.returncode
    duration = round(time.monotonic() - start, 3)
    changed = v0.changed_artifacts(before_artifacts, v0.artifact_snapshot(roots))
    crashes = []
    from doctor.incidents import collect_sources
    after_files = tree_inventory(prefix / 'drive_c', prefix)
    fresh = [p for p in sorted(after_files) if before_files.get(p) != after_files[p]]
    diagnostic_sources, diagnostic_notes = collect_sources({
        'prefix':str(prefix), 'wine_log':str(stderr), 'stdout':str(stdout),
        'new_artifacts':fresh, 'diagnostic_files_before':diagnostic_files_before, 'diagnostic_scopes':diagnostic_scopes,
        'isolated_run':True})
    for source in diagnostic_sources:
        if source['ownership'] == 'UNATTRIBUTED':
            continue
        path = Path(source['path']); content = source['text']
        pattern = v0.UNHANDLED_WINE_TEXT if path == stderr else v0.FATAL_TEXT
        if pattern.search(content):
            crash = v0.parse_crash_artifact(path, wine.parent, text=content)
            crash['byte_offset'] = source['byte_offset']
            crashes.append(crash)
    failure = diagnose(bounded_text(stderr) + '\n' + bounded_text(stdout), pe, crashes)
    after = environment_fingerprint(prefix, runtime, overrides)
    write_json(sandbox / 'environment-after.json', after)
    after_files = tree_inventory(prefix / 'drive_c', prefix)
    record = {'schema_version': 1, 'executable_fingerprint': pe, 'runtime_capabilities': runtime,
              'environment_before': before['sha256'], 'environment_after': after['sha256'],
              'prefix': str(prefix), 'started_at': started_at, 'arguments': arguments,
              'exit_code': exit_code, 'signal': -exit_code if exit_code is not None and exit_code < 0 else None,
              'duration_seconds': duration, 'timed_out': timed_out, 'crash_artifacts': crashes,
              'new_artifacts': [p for p in sorted(after_files) if before_files.get(p) != after_files[p]],
              'failure': failure, 'missing_dependencies': failure['missing_components'],
              'window_visible': observed['visible'] if observed else None,
              'window_titles': observed['titles'] if observed else None,
              'subprocesses': list(processes.values()), 'subprocess_observation': 'sampled; short-lived children may be missed',
              'stdout': str(stdout), 'wine_log': str(stderr), 'effective_environment': overrides,
              'diagnostic_files_before': diagnostic_files_before, 'diagnostic_notes': diagnostic_notes,
              'diagnostic_scopes':diagnostic_scopes, 'isolated_run':True}
    record['outcome'] = 'FAILED' if crashes or failure['failure_class'] == 'MISSING_DEPENDENCY' or exit_code not in (0, None) else (
        'EXITED_ZERO_UNVERIFIED' if exit_code == 0 else 'RUNNING_UNVERIFIED')
    write_json(sandbox / 'run.json', record)
    return record


def experiment(source, executable, build, catalog, output, arguments=(), timeout=20, runtime_catalog=None):
    source = Path(source).resolve(strict=True); executable = Path(executable).resolve(strict=True)
    output = Path(output).resolve()
    relative = executable.relative_to(source)
    if source == output or source in output.parents: raise ValueError('output must be outside source prefix')
    output.mkdir(parents=True, exist_ok=False)
    manifest = v0.read_manifest(Path(build), output / 'version-probe-prefix')
    runtime = manifest.serializable()
    runtime['wine_sha256'] = sha256_file(manifest.wine_path)
    runtime['config_sha256'] = sha256_file(Path(build) / 'config.log')
    providers = load_providers(catalog)
    for p in providers:
        if all(source in Path(f['resolved_path']).parents for f in p['files']): p['availability'] = 'installed'
    source_before = environment_fingerprint(source, runtime, OVERRIDES)
    code = {p.name: sha256_file(p) for p in (Path(__file__), Path(v0.__file__))}
    preregistration = {'created_at': datetime.now(timezone.utc).isoformat(), 'executable': analyze_pe(executable),
                      'doctor_code_sha256': code, 'git_head': subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip(),
                      'runtime': runtime, 'source_environment': source_before, 'providers': providers,
                      'arguments': list(arguments), 'host': {'architecture': platform.machine(), 'macos': platform.mac_ver()[0]},
                      'diagnosis_inputs': 'loader evidence, PE architecture/imports, provider capabilities only'}
    write_json(output / 'before-diagnosis.json', preregistration)
    prefix = clone_prefix(source, output / 'baseline')
    old = execute(runtime, prefix, prefix / relative, output / 'baseline', list(arguments), timeout)
    provider_target = provider_target_eligibility(old['failure'], prefix, prefix / relative)
    plans = rank_provider_plans(old['failure'], old['executable_fingerprint']['architecture'], providers) if provider_target['supported'] else []
    retry = None; applied = []; runtime_ranking = []
    if plans:
        target = clone_prefix(source, output / 'retry')
        applied = apply_plan(target, target / relative, plans[0], providers)
        retry = execute(runtime, target, target / relative, output / 'retry', list(arguments), timeout)
    elif runtime_catalog and old['failure']['failure_class'] != 'MISSING_DEPENDENCY':
        runtimes = [v0.read_manifest(p, output / 'version-probe-prefix') for p in sorted(Path(runtime_catalog).iterdir())
                    if (p / 'config.log').is_file() and (p / 'wine').is_file()]
        runtime_ranking = v0.rank_candidates(manifest, runtimes, old['failure']['failure_class'])
        if runtime_ranking:
            candidate = next(p for p in runtimes if p.runtime_id == runtime_ranking[0]['runtime_id'])
            target = clone_prefix(source, output / 'retry')
            retry = execute(candidate.serializable(), target, target / relative, output / 'retry', list(arguments), timeout)
    source_after = environment_fingerprint(source, runtime, OVERRIDES)
    report = {'schema_version': 1, 'baseline_run': old, 'ranked_plans': plans, 'runtime_ranking': runtime_ranking,
              'provider_target': provider_target,
              'applied': applied, 'retry_run': retry, 'comparison': compare_records(old, retry) if retry else None,
              'source_environment_unchanged': source_before['sha256'] == source_after['sha256'],
              'source_environment_before': source_before['sha256'], 'source_environment_after': source_after['sha256']}
    write_json(output / 'report.json', report)
    print(json.dumps({'report': str(output / 'report.json'), 'failure': old['failure']['failure_class'],
                      'missing': old['failure']['missing_components'], 'selected': plans[0]['provider_ids'] if plans else [],
                      'comparison': report['comparison'], 'source_unchanged': report['source_environment_unchanged']}))
    if not report['source_environment_unchanged']: raise RuntimeError('source environment changed')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source-prefix', 'executable', 'baseline-build', 'providers', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=20)
    parser.add_argument('--runtime-catalog', type=Path)
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    arguments = args.arguments[1:] if args.arguments[:1] == ['--'] else args.arguments
    experiment(args.source_prefix, args.executable, args.baseline_build, args.providers, args.output,
               arguments, args.timeout, args.runtime_catalog)


if __name__ == '__main__': main()
