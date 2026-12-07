"""Seal the evaluator, preregister all inputs, then refuse drift between cases.

No program is launched by freeze, verify or register. Only run executes a suite.
The seal must be retained outside the mutable lock file (e.g. in the study record).
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from .engine import code_identity, infer_source, run_program
from .legacy import engine
from .manifests import load_catalog, load_oracle
from .models import to_dict
from .incidents import symbol_tools
from .benchmark_capture import preflight, capture_assessment


def seal(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def verify_seal(data, expected):
    if seal(data) != expected:
        raise ValueError('seal mismatch; do not modify a registered study')


def inventory(roots, follow_symlinks=True):
    """Capture directory membership plus symlink text AND resolved payloads."""
    rows = {}
    visited = set()
    def visit(path, ancestors=()):
        path = Path(os.path.abspath(path))
        if str(path) in visited:
            return
        if path in ancestors:
            raise ValueError('cyclic dependency link: ' + str(path))
        if path.is_symlink():
            rows[str(path)] = {'symlink': os.readlink(path)}
            visited.add(str(path))
            if follow_symlinks:
                target = path.resolve(strict=True)
                rows[str(path)]['resolved'] = str(target)
                visit(target, (*ancestors, path))
        elif path.is_dir():
            children = sorted(path.iterdir())
            rows[str(path)] = {'children': [p.name for p in children]}
            visited.add(str(path))
            for child in children:
                visit(child, ancestors)
        elif path.is_file():
            rows[str(path)] = {'sha256': engine(1).sha256_file(path), 'size': path.stat().st_size,
                               'mode': path.stat().st_mode & 0o777}
            visited.add(str(path))
        else:
            raise ValueError('missing or unsupported frozen input: ' + str(path))
    for root in sorted(set(str(p) for p in roots)):
        visit(Path(root))
    return {'roots': sorted(set(str(p) for p in roots)), 'follow_symlinks': follow_symlinks, 'entries': rows}


def assert_inventory(snapshot):
    actual = inventory(snapshot['roots'], snapshot['follow_symlinks'])
    if actual != snapshot:
        changed = sorted(k for k in set(actual['entries']) | set(snapshot['entries']) if actual['entries'].get(k) != snapshot['entries'].get(k))
        raise ValueError('frozen inputs changed: ' + ', '.join(changed[:5]))


def validate_output(output, *snapshots):
    output = output.resolve()
    for snapshot in snapshots:
        for path, item in snapshot['entries'].items():
            root = Path(path)
            if 'children' in item and (output == root or root in output.parents):
                raise ValueError('output overlaps frozen or registered inputs: ' + str(output))


def host_identity():
    return {'architecture': platform.machine(), 'macos': platform.mac_ver()[0],
            'os_build': subprocess.run(['/usr/bin/sw_vers', '-buildVersion'], capture_output=True, text=True, check=True).stdout.strip(),
            'python': sys.version, 'interpreter': str(Path(sys.executable).resolve()),
            'environment': {k: os.environ.get(k) for k in ('PATH', 'LANG', 'LC_ALL', 'LC_CTYPE', 'LC_MESSAGES', 'DISPLAY')},
            'symbol_tools':symbol_tools()}


def symbol_tool_dependencies():
    pending=[Path(p) for p in symbol_tools().values() if p]
    files=set()
    while pending:
        path=pending.pop().resolve(strict=True)
        if path in files:
            continue
        files.add(path)
        linked=subprocess.run(['/usr/bin/otool','-L',str(path)],capture_output=True,text=True,timeout=10,check=True)
        for line in linked.stdout.splitlines()[1:]:
            value=line.strip().split(' (compatibility')[0]
            if value.startswith('/') and not value.startswith(('/usr/lib/','/System/Library/')):
                pending.append(Path(value))
            elif value.startswith('@'):
                raise ValueError('Unresolved symbol tool library; explicitly resolve before freeze: '+value)
    return list(files)


def runtime_dependencies(builds, *, deadline=None, max_binaries=None, max_entries=None):
    """Include non-system LC_RPATH directories and absolute load dependencies.

    Wine dlopens FreeType/MoltenVK by SONAME; sealing only the wine loader is
    insufficient. The complete non-system rpath directory is sealed as well.
    """
    roots = set()
    pending = []
    entries = 0
    def budget():
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError('runtime dependency observation timed out')
        if max_entries is not None and entries > max_entries:
            raise ValueError('runtime dependency entry budget exceeded')
        return 15 if deadline is None else min(15, deadline - time.monotonic())
    for build in builds:
        for path in Path(build).rglob('*'):
            entries += 1
            budget()
            if path.is_file() and (path.suffix in ('.so', '.dylib') or path.name in ('wine', 'wineserver')):
                pending.append(path.resolve())
    visited = set()
    def system(path):
        return str(path).startswith(('/usr/lib/', '/System/Library/'))
    while pending:
        binary = pending.pop()
        if binary in visited:
            continue
        visited.add(binary)
        if max_binaries is not None and len(visited) > max_binaries:
            raise ValueError('runtime dependency binary budget exceeded')
        result = subprocess.run(['/usr/bin/otool', '-l', str(binary)], capture_output=True, text=True, timeout=budget())
        if result.returncode:
            raise ValueError('cannot inspect runtime load paths: ' + str(binary))
        lines = result.stdout.splitlines()
        for index, line in enumerate(lines):
            if 'cmd LC_RPATH' not in line:
                continue
            value = next((v.strip()[5:].split(' (offset')[0] for v in lines[index+1:index+5] if v.strip().startswith('path ')), '')
            value = value.replace('@loader_path', str(binary.parent))
            if '@' in value:
                raise ValueError('unresolved runtime rpath; declare a supported runtime: ' + value)
            path = Path(value).resolve()
            if path.is_dir() and not system(path):
                roots.add(path)
                for library in path.glob('*.dylib'):
                    entries += 1
                    budget()
                    pending.append(library.resolve())
        result = subprocess.run(['/usr/bin/otool', '-L', str(binary)], capture_output=True, text=True, check=True, timeout=budget())
        for line in result.stdout.splitlines()[1:]:
            if not line.startswith(('\t', ' ')) or ' (compatibility' not in line:
                continue  # Universal Mach-O architecture headers are not load paths.
            value = line.strip().split(' (compatibility')[0]
            if value.startswith('/') and not system(value):
                path = Path(value).resolve(strict=True)
                roots.add(path)
                pending.append(path)
    # Parent roots already seal their children; reduce repeated inventories.
    return [p for p in roots if not any(parent in roots for parent in p.parents)]


def freeze(root, catalog_path, output, preflight_tool=None):
    if output.exists():
        raise ValueError('lock output already exists')
    catalog = load_catalog(catalog_path)
    dependencies = [Path(r['build']) for r in catalog['runtimes']]
    dependencies += runtime_dependencies(dependencies)
    dependencies += [Path(p) for p in catalog['freeze_dependencies']]
    files = [Path(catalog['path']), root / 'doctor', root / 'scripts/awiline-doctor.py',
             root / 'src/cli', root / 'src/process', root / 'src/main.cpp', root / 'CMakeLists.txt']
    files += [root / p for p in code_identity(root)]
    files += [root / '.awiline-dev/build/awiline-mvp/awiline']
    files += symbol_tool_dependencies()
    visual_preflight = None
    if preflight_tool is not None:
        if not catalog.get('capture_tool'):
            raise ValueError('visual preflight requires the existing capture tool')
        visual_preflight = {'control_tool':str(Path(preflight_tool).resolve(strict=True)),
                            'capture_tool':catalog['capture_tool']}
        files += [Path(visual_preflight['control_tool']), root/'scripts/benchmark-control-window.swift']
    for key in ('providers_root', 'graphics_catalog', 'capture_tool'):
        if catalog.get(key):
            files.append(Path(catalog[key]))
    if catalog.get('providers_root'):
        engine(1).load_providers(Path(catalog['providers_root']))
    if catalog.get('graphics_catalog'):
        backends = engine(2).load_catalog(catalog['graphics_catalog'])
        allowed_builds = {Path(r['build']).resolve() for r in catalog['runtimes']}
        for backend in backends:
            if Path(backend['build']).resolve() not in allowed_builds:
                raise ValueError('every graphics build must be in frozen runtime catalog')
            files += [Path(f['path']) for f in backend['required_files'] + backend.get('install_files', [])]
    # Freeze Python stdlib and optional capture dependencies, without installing any.
    files += [Path(sys.executable).resolve(), Path(os.__file__).resolve().parent]
    if catalog.get('graphics_catalog') or catalog.get('capture_tool'):
        for name in ('PIL', 'numpy'):
            spec = importlib.util.find_spec(name)
            if spec is None:
                raise ValueError('missing graphics Python dependency: ' + name)
            files.append(Path(spec.origin).parent)
    # Do not let the lock itself become a changing member of a frozen directory.
    for path in files + dependencies:
        if path.is_dir() and (output == path or path in output.parents):
            raise ValueError('lock output must be outside frozen inputs')
    lock = {'schema_version': 1, 'created_at': datetime.now(timezone.utc).isoformat(),
            'repository_root': str(root), 'catalog': catalog, 'host': host_identity(),
            'git_head': subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip(),
            'code': code_identity(root), 'inventory': inventory(files + dependencies),
            'visual_preflight':visual_preflight, 'held_out_launches':0,
            'limits': ['One fixed host; external network services are not frozen.',
                       'Trusted local executables only; bottle isolation is not a security sandbox.',
                       'Retain the SHA256 seal separately. Changing code, catalogs or thresholds requires a new study.']}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(lock, indent=2, sort_keys=True) + '\n')
    return seal(lock)


def verify(lock, digest):
    verify_seal(lock, digest)
    if lock['host'] != host_identity():
        raise ValueError('host or interpreter changed')
    if lock['code'] != code_identity(Path(lock['repository_root'])):
        raise ValueError('Doctor source set changed')
    assert_inventory(lock['inventory'])


def register(lock, digest, suite_path, output):
    if output.exists():
        raise ValueError('registration already exists')
    verify(lock, digest)
    suite = json.loads(suite_path.read_text())
    if suite.get('schema_version') != 1 or not suite.get('cases') or not suite.get('sampling_protocol'):
        raise ValueError('suite requires schema, sampling_protocol and nonempty cases')
    ids = set()
    inputs = [suite_path.resolve()]
    prefix_inputs = []
    for case in suite['cases']:
        if not re.fullmatch('[A-Za-z0-9_-]+', case['id']) or case['id'] in ids:
            raise ValueError('case ids must be unique safe directory names')
        ids.add(case['id'])
        if set(case) - {'id', 'executable', 'source_prefix', 'app_root', 'baseline_id', 'oracle_path', 'arguments', 'expected_outcome', 'provenance', 'visual'}:
            raise ValueError('unsupported suite case fields')
        if not case.get('provenance'):
            raise ValueError('case provenance and held-out selection must be recorded')
        for key in ('executable', 'source_prefix', 'app_root', 'oracle_path'):
            if case.get(key):
                path = (suite_path.parent / case[key]).resolve(strict=True)
                case[key] = str(path)
                if key != 'source_prefix':
                    inputs.append(path)
        source, runtime_id = infer_source(Path(case['executable']), case.get('source_prefix'), None, Path(lock['repository_root']))
        if source:
            case['source_prefix'] = str(source)
            prefix_inputs.append(source)
            if (source.parent / 'external').is_dir():
                prefix_inputs.append(source.parent / 'external')
            if (source.parent / 'metadata.conf').is_file():
                inputs.append(source.parent / 'metadata.conf')
        oracle = load_oracle(case.get('oracle_path'), lock['catalog']['policy'])
        if 'visual' in case and not isinstance(case['visual'],bool):
            raise ValueError('visual must be a boolean')
        if (case.get('visual') or (oracle and oracle['kind'] in ('graphics','window_image'))) and not lock.get('visual_preflight'):
            raise ValueError('visual case requires a frozen control-window preflight')
        if not case.get('baseline_id'):
            if oracle and oracle['kind'] == 'graphics':
                raise ValueError('graphics cases must preregister their baseline backend')
            case['baseline_id'] = runtime_id or lock['catalog']['default_runtime']
        if oracle and oracle['kind'] in ('graphics','window_image'):
            inputs.append(Path(oracle['reference']))
    registered = {'schema_version': 1, 'lock_seal': digest, 'suite': suite, 'inputs': inventory(inputs), 'prefix_inputs': inventory(prefix_inputs, False),
                  'created_at': datetime.now(timezone.utc).isoformat()}
    validate_output(output, lock['inventory'], registered['inputs'], registered['prefix_inputs'])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(registered, indent=2, sort_keys=True) + '\n')
    return seal(registered)


def run_suite(lock, digest, registration, registration_seal, output):
    verify_seal(registration, registration_seal)
    if registration['lock_seal'] != digest:
        raise ValueError('suite registered against a different evaluator')
    if output.exists():
        raise ValueError('benchmark output exists; a study cannot be silently resumed or overwritten')
    # No case can run before every input and the whole evaluator have been checked.
    verify(lock, digest)
    assert_inventory(registration['inputs'])
    assert_inventory(registration['prefix_inputs'])
    validate_output(output, lock['inventory'], registration['inputs'], registration['prefix_inputs'])
    output.mkdir(parents=True)
    summary = {'schema_version': 1, 'lock_seal': digest, 'registration_seal': registration_seal,
               'completed': False, 'results': [], 'errors': [], 'preflights': [], 'sample_launch_attempts':0}
    try:
        for case in registration['suite']['cases']:
            verify(lock, digest)
            assert_inventory(registration['inputs'])
            assert_inventory(registration['prefix_inputs'])
            params = {k: v for k, v in case.items() if k in {'source_prefix', 'app_root', 'baseline_id', 'oracle_path', 'arguments'}}
            oracle = load_oracle(case.get('oracle_path'), lock['catalog']['policy'])
            if case.get('visual') or (oracle and oracle['kind'] in ('graphics','window_image')):
                if not lock.get('visual_preflight'):
                    raise ValueError('INFRASTRUCTURE_FAILURE: frozen control-window preflight missing')
                control = preflight(lock['visual_preflight'], output/('preflight-'+case['id']))
                summary['preflights'].append({'id':case['id'], **control})
                if control['status'] != 'PASS':
                    raise ValueError('INFRASTRUCTURE_FAILURE: control-window preflight failed; sample not launched')
            summary['sample_launch_attempts'] += 1
            result = run_program(case['executable'], repository_root=lock['repository_root'], output=output / case['id'],
                                 catalog_path=lock['catalog']['path'], **params)
            verify(lock, digest)
            assert_inventory(registration['inputs'])
            assert_inventory(registration['prefix_inputs'])
            summary['results'].append({'id': case['id'], 'outcome': result.outcome.value, 'completed': result.completed,
                                       'report': str(output / case['id'] / 'report.json'), 'errors': result.errors,
                                       'sample_used':True, 'assessment':capture_assessment(result)})
            if any(e.startswith('Cancelled') for e in result.errors):
                raise KeyboardInterrupt()
            if not result.completed:
                raise ValueError('incomplete case; stop study and retain evidence')
        summary['completed'] = True
    except (Exception, KeyboardInterrupt) as error:
        summary['errors'].append(type(error).__name__ + ': ' + str(error))
    finally:
        (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return summary


def main(root, argv):
    parser = argparse.ArgumentParser(prog='awiline doctor benchmark', description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('freeze', help='seal evaluator and all local payloads; no Windows launches')
    p.add_argument('--catalog', type=Path, required=True);p.add_argument('--output', type=Path, required=True)
    p.add_argument('--preflight-tool', type=Path, help='native benchmark control binary to freeze for visual cases')
    for name in ('verify', 'register', 'run'):
        p = sub.add_parser(name)
        p.add_argument('--lock', type=Path, required=True);p.add_argument('--seal', required=True)
        if name == 'register':
            p.add_argument('--suite', type=Path, required=True);p.add_argument('--output', type=Path, required=True)
        if name == 'run':
            p.add_argument('--registration', type=Path, required=True);p.add_argument('--registration-seal', required=True)
            p.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            digest = freeze(root.resolve(), args.catalog.resolve(), args.output.resolve(), args.preflight_tool)
            print(json.dumps({'lock': str(args.output.resolve()), 'seal': digest, 'programs_run': 0}))
        else:
            lock = json.loads(args.lock.read_text())
            if args.command == 'verify':
                verify(lock, args.seal);print(json.dumps({'verified': True, 'programs_run': 0}))
            elif args.command == 'register':
                digest = register(lock, args.seal, args.suite.resolve(), args.output.resolve())
                print(json.dumps({'registration': str(args.output.resolve()), 'seal': digest, 'programs_run': 0}))
            else:
                result = run_suite(lock, args.seal, json.loads(args.registration.read_text()), args.registration_seal, args.output.resolve())
                print(json.dumps(result))
                if any(e.startswith('KeyboardInterrupt') for e in result['errors']):
                    return 130
                return 0 if result['completed'] else 2
    except KeyboardInterrupt:
        print('Doctor benchmark cancelled; retained any completed evidence.', file=sys.stderr)
        return 130
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print('Doctor benchmark: ' + str(error), file=sys.stderr)
        return 2
    return 0
