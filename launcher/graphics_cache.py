"""Prefix-local DXVK state caches partitioned by validated graphics receipts."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re


def _stack_key(graphics):
    def digest(value):
        if not isinstance(value, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', value):
            raise ValueError('Invalid graphics cache SHA-256 receipt')
        return value.lower()

    moltenvk = digest(graphics.get('moltenvk_sha256'))
    receipts = graphics.get('dlls')
    if not isinstance(receipts, list) or not receipts:
        raise ValueError('Graphics cache requires validated DLL receipts')
    dlls = {}
    for item in receipts:
        name = item.get('name') if isinstance(item, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*\.dll', name, re.IGNORECASE):
            raise ValueError('Invalid graphics cache DLL name')
        name = name.lower()
        if name in dlls:
            raise ValueError('Duplicate graphics cache DLL receipt')
        dlls[name] = digest(item.get('sha256'))
    identity = {'schema': 1, 'moltenvk_sha256': moltenvk, 'dlls': dlls}
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _owned_directory(path, parent=None):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        if os.fstat(descriptor).st_uid != os.getuid():
            raise ValueError('Graphics cache directories must belong to the current user')
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def dxvk_cache_path(prefix, appid, graphics):
    """Return a Windows cache path without touching existing cache contents.

    The caller supplies receipts already verified by repair_composition and
    make_launch_view. Directory descriptors prevent symlink substitution while
    walking from the explicit existing Wine prefix; no host-global cache exists.
    """
    if type(appid) is not int or appid <= 0:
        raise ValueError('Legitimate AppID discovery required')
    prefix = Path(prefix)
    if not prefix.is_absolute() or '..' in prefix.parts:
        raise ValueError('An explicit absolute Wine prefix is required')
    components = ('awiline-cache', 'dxvk', str(appid), _stack_key(graphics))
    descriptors = []
    try:
        descriptors.append(_owned_directory(str(prefix)))
        descriptors.append(_owned_directory('drive_c', descriptors[-1]))
        for component in components:
            try:
                os.mkdir(component, mode=0o700, dir_fd=descriptors[-1])
            except FileExistsError:
                pass
            descriptors.append(_owned_directory(component, descriptors[-1]))
    except OSError as error:
        raise ValueError('Graphics cache requires local owned directories inside the Wine prefix') from error
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)
    return str(PureWindowsPath('C:/', *components))
