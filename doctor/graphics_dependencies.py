"""Atomic cache acquisition for the graphics provider's pinned public artifacts."""
import fcntl
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile
from urllib.request import urlopen


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_path(value):
    path = PurePosixPath(value)
    if (not value or path.is_absolute() or any(part in ('', '.', '..') for part in path.parts)
            or str(path) != value):
        raise ValueError('invalid graphics archive path')
    return path


def _download(url, destination, expected, limit):
    if not isinstance(url, str) or not url.startswith('https://'):
        raise ValueError('graphics download requires HTTPS')
    if not re.fullmatch(r'[0-9a-f]{64}', str(expected)):
        raise ValueError('graphics download requires SHA-256')
    digest = hashlib.sha256()
    length = 0
    with urlopen(url, timeout=30) as response, destination.open('xb') as output:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            length += len(chunk)
            if length > limit:
                raise ValueError('graphics download exceeds size bound')
            output.write(chunk)
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError('graphics download SHA-256 mismatch')


def _validate(directory, manifest, check_library):
    library = directory / _safe_path(manifest['moltenvk_path'])
    if (library.is_symlink() or not library.is_file()
            or sha256(library) != manifest['moltenvk_sha256']):
        raise ValueError('cached MoltenVK SHA-256 mismatch')
    if not {'x86_64', 'arm64'}.issubset(check_library(library)):
        raise ValueError('MoltenVK artifact must contain x86_64 and arm64 architectures')
    for entry in manifest['dxvk_files']:
        file = directory / _safe_path(entry['path'])
        if file.is_symlink() or not file.is_file() or sha256(file) != entry['sha256']:
            raise ValueError('cached DXVK SHA-256 mismatch')


def acquire(manifest, manifest_path, cache_root, check_library):
    acquisition = manifest['acquisition']
    if (not isinstance(acquisition, dict)
            or set(acquisition) != {'dxvk_url', 'dxvk_archive_sha256', 'moltenvk_url', 'patch_source'}
            or not isinstance(acquisition['patch_source'], str)
            or not acquisition['patch_source'].startswith('https://')):
        raise ValueError('invalid graphics acquisition provenance')
    if not re.fullmatch(r'[0-9a-f]{64}', str(acquisition['dxvk_archive_sha256'])):
        raise ValueError('DXVK archive SHA-256 is required')
    if any(not re.fullmatch(r'[A-Za-z0-9_.-]+', str(manifest[key]))
           for key in ('dxvk_version', 'moltenvk_version')):
        raise ValueError('invalid graphics dependency version')
    for entry in manifest['dxvk_files']:
        _safe_path(entry['path'])
    _safe_path(manifest['moltenvk_path'])
    root = Path(cache_root).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError('graphics cache root must not be a symlink')
    identity = hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()
    target = root / ('graphics-' + manifest['dxvk_version'] + '-moltenvk-'
                     + manifest['moltenvk_version'] + '-' + identity[:16])
    lock_path = root / (target.name + '.lock')
    if lock_path.is_symlink():
        raise ValueError('graphics cache lock must not be a symlink')
    with lock_path.open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if target.is_symlink():
            raise ValueError('graphics cache entry must not be a symlink')
        if target.exists():
            try:
                _validate(target, manifest, check_library)
                return target
            except (OSError, ValueError):
                shutil.rmtree(target)
        stage = Path(tempfile.mkdtemp(prefix='.graphics-stage-', dir=root))
        try:
            archive = stage / 'dxvk.tar.gz'
            _download(acquisition['dxvk_url'], archive,
                      acquisition['dxvk_archive_sha256'], 32 * 1024 * 1024)
            expected = {entry['path'] for entry in manifest['dxvk_files']}
            with tarfile.open(archive, 'r:gz') as package:
                members = [item for item in package if item.name in expected]
                if (len(members) != len(expected) or {item.name for item in members} != expected
                        or any(not item.isfile() or item.size > 16 * 1024 * 1024 for item in members)):
                    raise ValueError('DXVK archive lacks required regular files')
                for item in members:
                    destination = stage / _safe_path(item.name)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with package.extractfile(item) as source, destination.open('xb') as output:
                        shutil.copyfileobj(source, output)
            archive.unlink()
            library = stage / _safe_path(manifest['moltenvk_path'])
            library.parent.mkdir(parents=True, exist_ok=True)
            _download(acquisition['moltenvk_url'], library,
                      manifest['moltenvk_sha256'], 64 * 1024 * 1024)
            _validate(stage, manifest, check_library)
            os.rename(stage, target)
            return target
        finally:
            if stage.exists():
                shutil.rmtree(stage)
