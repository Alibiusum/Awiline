"""Read-only identity discovery from local Steam library metadata.

A manifest and its real installed path identify a Steam app, but do not establish
ownership or that a Windows Steam session is available in a Wine prefix.
"""
import os
from pathlib import Path
import re
import stat
from typing import Iterable, Optional


_MAX_METADATA_BYTES = 1_048_576
_MAX_TOTAL_BYTES = 4 * _MAX_METADATA_BYTES
_MAX_TOKENS = 32_768
_MAX_DEPTH = 32
_MAX_LIBRARIES = 64
_MAX_ENTRIES = 4096
_MAX_MANIFESTS = 1024
_MANIFEST_NAME = re.compile(r'appmanifest_([1-9][0-9]{0,9})\.acf\Z')


class _MetadataBudgetExceeded(ValueError):
    """The unread remainder could contain another matching manifest."""


def _read_metadata(path, budget):
    """Read only a bounded regular metadata file, without following its symlink."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_METADATA_BYTES:
            raise ValueError('metadata exceeds limits or is not a regular file')
        if info.st_size > budget[0]:
            raise _MetadataBudgetExceeded('aggregate metadata limit exceeded')
        data = stream.read(min(_MAX_METADATA_BYTES, budget[0]) + 1)
        budget[0] -= len(data)
        if budget[0] < 0:
            raise _MetadataBudgetExceeded('aggregate metadata limit exceeded')
        if len(data) != info.st_size or len(data) > _MAX_METADATA_BYTES:
            raise ValueError('metadata changed or exceeds limits')
    return _parse_vdf(data.decode('utf-8-sig'))


def _parse_vdf(text):
    """Parse Steam's quoted key/value objects; reject malformed or duplicate keys."""
    if '\0' in text:
        raise ValueError('NUL in metadata')
    tokens, position = [], 0
    while position < len(text):
        char = text[position]
        if char.isspace():
            position += 1
            continue
        if text.startswith('//', position):
            end = text.find('\n', position)
            position = len(text) if end == -1 else end + 1
            continue
        if char in '{}':
            tokens.append((char, char))
            position += 1
        elif char == '"':
            position += 1
            value = []
            while position < len(text) and text[position] != '"':
                char = text[position]
                position += 1
                if char == '\\':
                    if position >= len(text):
                        raise ValueError('unterminated escape')
                    escaped = text[position]
                    position += 1
                    value.append({'"': '"', '\\': '\\', 'n': '\n', 'r': '\r',
                                  't': '\t'}.get(escaped, '\\' + escaped))
                else:
                    value.append(char)
            if position >= len(text):
                raise ValueError('unterminated string')
            position += 1
            tokens.append(('string', ''.join(value)))
        else:
            raise ValueError('expected quoted key or value')
        if len(tokens) > _MAX_TOKENS:
            raise ValueError('too many metadata tokens')

    cursor = 0

    def object_at(depth, nested):
        nonlocal cursor
        if depth > _MAX_DEPTH:
            raise ValueError('metadata nesting exceeds limit')
        values = {}
        while cursor < len(tokens):
            kind, key = tokens[cursor]
            cursor += 1
            if kind == '}' and nested:
                return values
            if kind != 'string' or key in values or cursor >= len(tokens):
                raise ValueError('invalid or duplicate metadata key')
            kind, value = tokens[cursor]
            cursor += 1
            if kind == '{':
                value = object_at(depth + 1, True)
            elif kind != 'string':
                raise ValueError('invalid metadata value')
            values[key] = value
        if nested:
            raise ValueError('unclosed metadata object')
        return values

    return object_at(0, False)


def _steamapps(library):
    path = library / 'steamapps'
    if path.is_symlink() or not path.is_dir():
        return None
    return path


def _library_roots(explicit, budget):
    if explicit is None:
        try:
            native = (Path.home() / 'Library/Application Support/Steam').resolve()
            apps = _steamapps(native)
        except (OSError, RuntimeError, ValueError):
            return [], False
        roots = [native]
        if apps is not None:
            try:
                metadata = _read_metadata(apps / 'libraryfolders.vdf', budget)
                folders = metadata.get('libraryfolders', metadata.get('LibraryFolders', {}))
                if isinstance(folders, dict):
                    for key, value in folders.items():
                        if not key.isdecimal():
                            continue
                        path = value.get('path') if isinstance(value, dict) else value
                        if isinstance(path, str) and Path(path).is_absolute():
                            roots.append(Path(path))
            except (OSError, ValueError, UnicodeError):
                pass
    else:
        roots = explicit
    found = []
    for index, root in enumerate(roots):
        if index >= _MAX_LIBRARIES:
            return found, False
        try:
            canonical = Path(root).resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if canonical not in found:
            found.append(canonical)
    return found, True


def _has_steam_api(directory):
    """Return True, False, or None for a bounded, incomplete filename search."""
    pending, visited, complete = [(directory, 0)], 0, True
    while pending:
        path, depth = pending.pop()
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    visited += 1
                    if visited > _MAX_ENTRIES:
                        return None
                    if entry.is_symlink():
                        continue
                    if (entry.name.lower() in ('steam_api.dll', 'steam_api64.dll')
                            and entry.is_file(follow_symlinks=False)):
                        return True
                    if entry.is_dir(follow_symlinks=False):
                        if depth < 8:
                            pending.append((Path(entry.path), depth + 1))
                        else:
                            complete = False
        except OSError:
            complete = False
    return False if complete else None


def discover_steam_game(executable: Path,
                        library_roots: Optional[Iterable[Path]] = None) -> dict:
    """Resolve an AppID only from a matching local manifest and installed game.

    Default roots come from native Steam's libraryfolders.vdf. Explicit roots
    replace those defaults, including when empty. DLL evidence alone, ambiguous
    metadata, or a game path missing valid metadata returns ``unresolved``.
    """
    try:
        source = Path(executable).resolve()
    except (OSError, RuntimeError, ValueError):
        return {'status': 'unresolved', 'source_executable': str(executable)}
    result = {'status': 'non_steam', 'source_executable': str(source)}
    if not source.is_file():
        return result
    budget = [_MAX_TOTAL_BYTES]
    roots, complete = _library_roots(library_roots, budget)
    matches, in_library = [], False
    scan_root = source.parent
    for library in roots:
        apps = _steamapps(library)
        if apps is None:
            continue
        common = apps / 'common'
        if common.is_symlink() or not common.is_dir():
            continue
        try:
            relative = source.relative_to(common)
        except ValueError:
            continue
        if len(relative.parts) < 2:
            continue
        in_library = True
        scan_root = common / relative.parts[0]
        try:
            manifest_count = 0
            with os.scandir(apps) as entries:
                for index, entry in enumerate(entries):
                    if index >= _MAX_ENTRIES:
                        complete = False
                        break
                    name = _MANIFEST_NAME.fullmatch(entry.name)
                    if name is None or entry.is_symlink():
                        continue
                    manifest_count += 1
                    if manifest_count > _MAX_MANIFESTS:
                        complete = False
                        break
                    try:
                        manifest = Path(entry.path)
                        state = _read_metadata(manifest, budget).get('AppState')
                        if not isinstance(state, dict):
                            continue
                        appid = state.get('appid')
                        install_name = state.get('installdir')
                        if (not isinstance(appid, str) or appid != name.group(1)
                                or int(appid) > 4_294_967_295
                                or not isinstance(install_name, str)
                                or install_name in ('', '.', '..')
                                or any(char in install_name for char in ('/', '\\', '\0'))):
                            continue
                        installed = common / install_name
                        if (not installed.is_dir() or installed.resolve() != installed
                                or not source.is_relative_to(installed)):
                            continue
                        matches.append({'status': 'steam', 'appid': int(appid),
                                        'install_dir': str(installed),
                                        'library_root': str(library),
                                        'manifest': str(manifest),
                                        'source_executable': str(source)})
                    except _MetadataBudgetExceeded:
                        complete = False
                        break
                    except (OSError, ValueError, UnicodeError, RuntimeError):
                        continue
        except OSError:
            complete = False
    if complete and len(matches) == 1:
        return matches[0]
    if in_library or matches or not complete or _has_steam_api(scan_root) is not False:
        result['status'] = 'unresolved'
    return result
