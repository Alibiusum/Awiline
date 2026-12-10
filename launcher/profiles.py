"""Code-owned, data-only profiles. A match is permission to check, not success."""
from launcher.layout import Layout, dev_root, code_root
import base64
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import subprocess
import time

from doctor.evidence import open_regular

RESOURCE = Path(__file__).with_name('builtin-profiles.json')
CATALOG_SHA256 = '22bb794f77bfbe9a92edbb168bab5dc1237430d5bf42bbccb06f40c8c3d48f06'
RUNTIME_ID = 'wine-11.0-rosetta'


def utc_now():
    return datetime.now(timezone.utc)


def _fields(value, expected):
    if not isinstance(value, dict) or set(value) != set(expected.split()):
        raise ValueError('unsupported built-in profile fields')


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('profile requires SHA256')


def _date(value):
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError('verification timestamp needs timezone')
    return date


def validate_catalog(data):
    _fields(data, 'schema_version revision profiles')
    if (type(data['schema_version']) is not int or data['schema_version'] != 1
            or not isinstance(data['revision'], str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', data['revision'])
            or not isinstance(data['profiles'], list) or len(data['profiles']) > 128):
        raise ValueError('unsupported built-in catalog')
    ids = set()
    for p in data['profiles']:
        _fields(p, 'id kind entrypoint arguments input_sha256 runtime host timeout_seconds oracle verification')
        if not isinstance(p['id'], str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,96}', p['id']) or p['id'] in ids:
            raise ValueError('invalid or duplicate profile ID')
        ids.add(p['id'])
        entry = p['entrypoint']
        if (p['kind'] != 'baseline_stdout' or not isinstance(entry, str) or not entry
                or '\\' in entry or '\0' in entry or PurePosixPath(entry).is_absolute()
                or any(part in ('', '.', '..') for part in entry.split('/')) or not entry.lower().endswith('.exe')):
            raise ValueError('unsupported profile entrypoint/kind')
        if (not isinstance(p['arguments'], list) or len(p['arguments']) > 32
                or any(not isinstance(a, str) or '\0' in a or len(a) > 4096 for a in p['arguments'])):
            raise ValueError('profile arguments must be literal bounded strings')
        _digest(p['input_sha256'])
        _fields(p['runtime'], 'id version tree_sha256')
        if p['runtime']['id'] != RUNTIME_ID or p['runtime']['version'] != 'wine-11.0':
            raise ValueError('unsupported profile runtime')
        _digest(p['runtime']['tree_sha256'])
        _fields(p['host'], 'architecture macos os_build hardware_model')
        if any(not isinstance(v, str) or not v or len(v) > 64 for v in p['host'].values()):
            raise ValueError('profile host scope must be exact')
        bound = p['timeout_seconds']
        if isinstance(bound, bool) or not isinstance(bound, (int, float)) or not math.isfinite(bound) or not 0 < bound <= 24:
            raise ValueError('profile execution bound exceeds baseline policy')
        _fields(p['oracle'], 'schema_version kind expected_base64')
        if type(p['oracle']['schema_version']) is not int or p['oracle']['schema_version'] != 1 or p['oracle']['kind'] != 'stdout_bytes':
            raise ValueError('only data-only stdout oracle is allowed')
        if not 0 < len(base64.b64decode(p['oracle']['expected_base64'], validate=True)) <= 65536:
            raise ValueError('profile oracle must contain 1..65536 expected bytes')
        evidence = p['verification']
        _fields(evidence, 'verified_at evidence_sha256 source source_sha256 scope limitations license')
        _date(evidence['verified_at'])
        _digest(evidence['evidence_sha256'])
        _digest(evidence['source_sha256'])
        if (any(not isinstance(evidence[k], str) or not evidence[k] for k in ('source', 'scope', 'license'))
                or not isinstance(evidence['limitations'], list)
                or not evidence['limitations'] or any(not isinstance(v, str) or not v for v in evidence['limitations'])):
            raise ValueError('profile provenance, scope and limitations required')
    return data


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate catalog key')
        value[key] = item
    return value


def load_builtin(cli=None):
    resource = RESOURCE
    if cli is not None:
        parent = Path(cli).resolve().parent
        if parent.name == 'Resources' and parent.parent.name == 'Contents':
            resource = parent / 'builtin-profiles.json'
    with open_regular(resource) as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024 or hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
        raise ValueError('built-in catalog integrity check failed')
    return validate_catalog(json.loads(raw, object_pairs_hook=_object))


def tree_identity(folder, *, runtime=False, max_bytes=None, deadline=None):
    """Full membership/bytes; bounded reads, stable file observations, no dir links.

    Runtime file links include resolved payloads, without publishing host paths.
    This is an observation of bytes, not a filesystem transaction/sandbox.
    """
    folder = Path(folder).resolve(strict=True)
    maximum = max_bytes if max_bytes is not None else (4 * 1024 ** 3 if runtime else 512 * 1024 ** 2)
    limit = 30000 if runtime else 4096
    deadline = deadline if deadline is not None else time.monotonic() + (60 if runtime else 5)
    rows, directories = [], []
    count, total = 0, 0
    pending = [folder]
    while pending:
        directory = pending.pop()
        before_dir = directory.stat()
        directories.append((directory, before_dir.st_mtime_ns, before_dir.st_ctime_ns))
        with os.scandir(directory) as children:
            for item in children:
                count += 1
                if count > limit or time.monotonic() > deadline:
                    raise ValueError('identity observation budget exceeded')
                path = Path(item.path)
                relative = path.relative_to(folder).as_posix()
                info = item.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    rows.append([relative, 'directory'])
                    pending.append(path)
                    continue
                kind = 'file'
                if stat.S_ISLNK(info.st_mode) and runtime:
                    path = path.resolve(strict=True)
                    kind = 'file-link'
                elif not stat.S_ISREG(info.st_mode):
                    raise ValueError('identity requires regular files without application links')
                with open_regular(path) as stream:
                    before = os.fstat(stream.fileno())
                    total += before.st_size
                    if total > maximum:
                        raise ValueError('identity byte budget exceeded')
                    digest, size = hashlib.sha256(), 0
                    while True:
                        if time.monotonic() > deadline:
                            raise ValueError('identity observation timed out')
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > before.st_size:
                            raise ValueError('file changed during identity observation')
                        digest.update(chunk)
                    after = os.fstat(stream.fileno())
                signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
                if size != before.st_size or signature(before) != signature(after):
                    raise ValueError('file changed during identity observation')
                rows.append([relative, kind, size, stat.S_IMODE(before.st_mode), digest.hexdigest()])
    for directory, modified, changed in directories:
        current = directory.stat()
        if (current.st_mtime_ns, current.st_ctime_ns) != (modified, changed):
            raise ValueError('directory changed during identity observation')
    raw = json.dumps(sorted(rows), separators=(',', ':'), ensure_ascii=True).encode()
    return hashlib.sha256(raw).hexdigest()


def runtime_identity(root, identifier):
    if identifier != RUNTIME_ID:
        raise ValueError('unsupported profile runtime ID')
    layout = Layout(root)
    if layout.packaged:
        from .setup import load_manifest
        load_manifest(layout)
        return {'id': identifier, 'tree_sha256': hashlib.sha256((layout.contents/'Resources/runtime-manifest.json').read_bytes()).hexdigest()}
    build = dev_root(Path(root).resolve()) / 'build' / identifier
    from doctor.benchmark import runtime_dependencies
    deadline = time.monotonic() + 60
    digest = tree_identity(build, runtime=True, deadline=deadline)
    dependencies = runtime_dependencies([build], deadline=deadline, max_binaries=128, max_entries=30000)
    if any(not p.is_relative_to(build) for p in dependencies):
        raise ValueError('external native runtime dependencies are outside the initial profile scope')
    return {'id': identifier, 'tree_sha256': digest}


def host_identity():
    build = subprocess.run(['/usr/bin/sw_vers', '-buildVersion'], capture_output=True, text=True, check=True, timeout=5)
    model = subprocess.run(['/usr/sbin/sysctl', '-n', 'hw.model'], capture_output=True, text=True, check=True, timeout=5)
    return {'architecture': platform.machine(), 'macos': platform.mac_ver()[0],
            'os_build': build.stdout.strip(), 'hardware_model': model.stdout.strip()}


def resolve(catalog, root, folder, executable, arguments):
    validate_catalog(catalog)
    receipt = {'catalog_revision': catalog['revision'], 'status': 'NO_EXACT_MATCH'}
    entry = Path(executable).relative_to(folder).as_posix()
    candidates = [p for p in catalog['profiles'] if p['entrypoint'] == entry and p['arguments'] == list(arguments)]
    if not candidates:
        return None, receipt
    inputs, host = tree_identity(folder), host_identity()
    candidates = [p for p in candidates if p['input_sha256'] == inputs and p['host'] == host]
    if not candidates:
        return None, receipt
    runtime = runtime_identity(root, RUNTIME_ID)
    candidates = [p for p in candidates if p['runtime']['tree_sha256'] == runtime['tree_sha256']]
    if len(candidates) != 1:
        return None, {**receipt, 'status': 'AMBIGUOUS' if len(candidates) > 1 else 'NO_EXACT_MATCH'}
    profile = candidates[0]
    age = (utc_now() - _date(profile['verification']['verified_at'])).total_seconds()
    if age < 0:
        return None, {**receipt, 'status': 'CLOCK_UNCERTAIN'}
    return copy_profile(profile), {**receipt, 'status': 'EXACT_MATCH', 'profile_id': profile['id'],
                                   'evidence_age_seconds': age, 'verification': profile['verification']}


def copy_profile(profile):
    # Prevent a caller from mutating the code-owned in-memory catalog entry.
    return json.loads(json.dumps(profile))


def matches_run(profile, root, folder, executable, arguments, runtime):
    expected = Layout(root).runtime_root / 'wine'
    if Path(runtime.get('wine_path', '')).resolve() != expected.resolve():
        return False
    catalog = {'schema_version': 1, 'revision': 'guard', 'profiles': [profile]}
    selected, _ = resolve(catalog, root, folder, executable, arguments)
    return (selected is not None and runtime.get('runtime_id') == profile['runtime']['id']
            and runtime.get('wine_version') == profile['runtime']['version'])
