"""Reversible, hash-receipted installation of the narrow CEF flag wrapper.

The session owner must hold its lock, restore before starting official Steam,
then observe fresh updater verification and a stable helper hash before calling
prepare_wrapper(..., verified=True). No Steam processes are started here.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Optional

BACKUP_NAME = 'steamwebhelper_valve_original.exe'
HASH = re.compile(r'[0-9a-f]{64}\Z')


def _read(path: Path, optional=False):
    """Read only a regular file, refusing links, devices, and concurrent writes."""
    try:
        before = path.lstat()
    except FileNotFoundError:
        if optional:
            return None
        raise ValueError('Required WebHelper file is missing: ' + str(path)) from None
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('WebHelper file must be regular and not a symlink: ' + str(path))
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError('WebHelper file changed during open')
        content = stream.read()
        after = os.fstat(stream.fileno())
    if (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise ValueError('WebHelper file changed during read')
    return content, stat.S_IMODE(opened.st_mode)


def _hash(file):
    return hashlib.sha256(file[0]).hexdigest()


def _receipt(file):
    if file is None:
        return None
    try:
        data = json.loads(file[0])
        if not isinstance(data, dict):
            raise ValueError()
        result = {key: data[key] for key in ('original_sha256', 'wrapper_sha256')}
        if any(not isinstance(value, str) or not HASH.fullmatch(value) for value in result.values()):
            raise ValueError()
        if result['original_sha256'] == result['wrapper_sha256']:
            raise ValueError()
        return result
    except (KeyError, TypeError, ValueError, UnicodeError):
        raise ValueError('Invalid WebHelper hash receipt') from None


def _state(helper, wrapper, receipt):
    helper, wrapper, receipt = map(Path, (helper, wrapper, receipt))
    backup = helper.with_name(BACKUP_NAME)
    paths = (helper, wrapper, receipt, backup)
    if len({os.path.abspath(path) for path in paths}) != len(paths):
        raise ValueError('WebHelper paths must be distinct')
    files = [_read(helper), _read(wrapper), _read(receipt, optional=True), _read(backup, optional=True)]
    metadata = _receipt(files[2])
    if metadata is None:
        if files[3] is not None or _hash(files[0]) == _hash(files[1]):
            raise ValueError('Existing WebHelper wrapper or backup requires a trusted receipt')
    elif files[3] is None or _hash(files[3]) != metadata['original_sha256']:
        raise ValueError('Valve WebHelper backup is missing or its hash changed')
    return paths, files, metadata


def _stage(path, file):
    if path.parent.is_symlink() or not path.parent.is_dir():
        raise ValueError('WebHelper destination parent must be a regular directory')
    descriptor, name = tempfile.mkstemp(prefix='.' + path.name + '-', suffix='.tmp', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(file[0])
            stream.flush()
            os.fchmod(stream.fileno(), file[1])
            os.fsync(stream.fileno())
        if _hash(_read(temporary)) != _hash(file):
            raise ValueError('Staged WebHelper file failed hash verification')
        return temporary
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _apply(changes):
    """Stage every output first; roll back completed replacements on I/O errors."""
    staged, completed = [], []
    try:
        for path, previous, replacement in changes:
            staged.append((path, previous, _stage(path, replacement)))
        for path, previous, temporary in staged:
            if _read(path, optional=True) != previous:
                raise ValueError('WebHelper destination changed before replacement')
            os.replace(temporary, path)
            completed.append((path, previous))
    except BaseException:
        for path, previous in reversed(completed):
            if previous is None:
                path.unlink()
            else:
                temporary = _stage(path, previous)
                try:
                    os.replace(temporary, path)
                finally:
                    temporary.unlink(missing_ok=True)
        raise
    finally:
        for _, _, temporary in staged:
            temporary.unlink(missing_ok=True)


def restore_for_verification(helper: Path, wrapper: Path, receipt: Path) -> Optional[dict]:
    """Restore the receipted official bytes before a controlled Steam startup.

    A target already replaced by Valve's updater is left untouched. Its new
    identity is only adopted by prepare_wrapper after fresh verification.
    """
    paths, files, metadata = _state(helper, wrapper, receipt)
    if metadata is not None and _hash(files[0]) == metadata['wrapper_sha256']:
        _apply([(paths[0], files[0], files[3])])
    elif metadata is not None and _hash(files[0]) == _hash(files[1]) and _hash(files[0]) != metadata['original_sha256']:
        raise ValueError('WebHelper wrapper identity does not match the receipt')
    return metadata


def prepare_wrapper(helper: Path, wrapper: Path, receipt: Path, verified: bool) -> dict:
    """Preserve verified Valve bytes and atomically install the flag wrapper."""
    if verified is not True:
        raise ValueError('Fresh official Steam verification is required before wrapper installation')
    paths, files, metadata = _state(helper, wrapper, receipt)
    helper, wrapper, receipt, backup = paths
    current_hash, wrapper_hash = _hash(files[0]), _hash(files[1])
    if metadata is not None and current_hash == metadata['wrapper_sha256']:
        if wrapper_hash != metadata['wrapper_sha256']:
            raise ValueError('Restore official WebHelper before upgrading its wrapper')
        return metadata
    if current_hash == wrapper_hash:
        raise ValueError('Cannot preserve wrapper bytes as an official Valve helper')
    result = {'original_sha256': current_hash, 'wrapper_sha256': wrapper_hash}
    changes = []
    if metadata is not None and current_hash != metadata['original_sha256']:
        archive = backup.with_name(backup.stem + '.' + metadata['original_sha256'] + '.exe')
        archived = _read(archive, optional=True)
        if archived is not None and _hash(archived) != metadata['original_sha256']:
            raise ValueError('Previous Valve WebHelper archive hash changed')
        if archived is None:
            changes.append((archive, None, files[3]))
    if files[3] is None or _hash(files[3]) != current_hash:
        changes.append((backup, files[3], files[0]))
    if result != metadata:
        content = (json.dumps(result, indent=2) + '\n').encode('utf-8')
        changes.append((receipt, files[2], (content, 0o600)))
    changes.append((helper, files[0], (files[1][0], files[0][1])))
    _apply(changes)
    return result


QUIT_HOOK_NAME = 'awiline-steam-quit-hook.dll'


def prepare_quit_hook(helper: Path, wrapper: Path, receipt: Path) -> bool:
    """Install only the Awiline-owned DLL, with its own upgrade/rollback receipt."""
    helper, wrapper, receipt = map(Path, (helper, wrapper, receipt))
    source_path = wrapper.with_name(QUIT_HOOK_NAME)
    source = _read(source_path, optional=True)
    if source is None: return False  # Compatibility with pre-hook developer builds.
    destination = helper.with_name(QUIT_HOOK_NAME)
    ledger = receipt.with_name('webhelper-hook.json')
    if os.path.abspath(source_path) == os.path.abspath(destination):
        raise ValueError('Quit hook source and destination must be distinct')
    current, saved = _read(destination, optional=True), _read(ledger, optional=True)
    previous = None
    if saved is not None:
        try:
            previous = json.loads(saved[0])
            if (not isinstance(previous, dict) or set(previous) != {'schema_version','sha256'}
                    or previous['schema_version'] != 1 or not isinstance(previous['sha256'],str)
                    or not HASH.fullmatch(previous['sha256'])): raise ValueError()
        except (ValueError,TypeError,UnicodeError):
            raise ValueError('Invalid quit hook ownership receipt') from None
    checksum = _hash(source)
    if current is not None and _hash(current) != checksum:
        if previous is None or _hash(current) != previous['sha256']:
            raise ValueError('Refusing to replace an unowned quit hook DLL')
    metadata = {'schema_version':1, 'sha256':checksum}
    changes = []
    if current != source: changes.append((destination,current,source))
    if metadata != previous:
        changes.append((ledger,saved,((json.dumps(metadata,indent=2)+'\n').encode('utf-8'),0o600)))
    _apply(changes)
    return bool(changes)
