"""Bounded diagnostic reads; metadata inventory is independent of hash budget."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat

MAX_SOURCE_BYTES = 2_000_000
MAX_TOTAL_BYTES = 12_000_000
MAX_SOURCES = 64
EXTENSIONS = {'.txt', '.log', '.json', '.xml', '.err', '.out'}


@contextmanager
def open_regular(path):
    # Walk every component through pinned directory descriptors. Neither a final
    # symlink nor a swapped ancestor can redirect the open outside the clone.
    path = Path(os.path.abspath(path))
    # macOS system aliases are fixed roots; all task-controlled components below
    # them still use no-follow opens.
    if os.uname().sysname == 'Darwin' and path.parts[1:2] in (('var',), ('tmp',), ('etc',)):
        path = Path('/private') / path.relative_to('/')
    descriptors = []
    try:
        fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
        descriptors.append(fd)
        for component in path.parts[1:-1]:
            fd = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            descriptors.append(fd)
        before = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
        opened = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(opened, 'rb') as stream:
            actual = os.fstat(stream.fileno())
            if not stat.S_ISREG(actual.st_mode) or (actual.st_dev, actual.st_ino) != (before.st_dev, before.st_ino):
                raise OSError('Evidence descriptor identity/type changed')
            yield stream
    finally:
        for fd in reversed(descriptors):
            os.close(fd)


def bounded_text(path, limit=MAX_SOURCE_BYTES):
    with open_regular(path) as stream:
        data = stream.read(limit)
    return '' if b'\0' in data else data.decode('utf-8', errors='replace')


def diagnostic_snapshot(prefix, relative_paths):
    result, count, total = {}, 0, 0
    for relative in sorted(relative_paths):
        path = Path(prefix) / 'drive_c' / relative
        if path.suffix.lower() not in EXTENSIONS:
            continue
        item = {'existed_before_run': True, 'sha256': None}
        result[str(relative)] = item
        try:
            with open_regular(path) as stream:
                meta = os.fstat(stream.fileno())
                item.update(size=meta.st_size, mtime_ns=meta.st_mtime_ns, device=meta.st_dev, inode=meta.st_ino)
                if count < MAX_SOURCES and meta.st_size <= MAX_SOURCE_BYTES and total + meta.st_size <= MAX_TOTAL_BYTES:
                    data = stream.read(meta.st_size + 1)
                    after = os.fstat(stream.fileno())
                    if len(data) == meta.st_size and after.st_mtime_ns == meta.st_mtime_ns:
                        item['sha256'] = hashlib.sha256(data).hexdigest()
                    count += 1
                    total += len(data)
        except OSError:
            item['unavailable'] = True
    return result
