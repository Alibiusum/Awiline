"""Conservative product acceptance and atomic macOS bottle exchange."""
import ctypes
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import signal
from uuid import uuid4

from doctor.isolation import fingerprint
from doctor.legacy import engine


def exchange(left, right):
    # RENAME_SWAP never exposes a missing or partially replaced bottle. No
    # two-rename fallback: a filesystem without exchange must fail safely.
    libc = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)
    swap = libc.renamex_np
    swap.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    swap.restype = ctypes.c_int
    if swap(os.fsencode(left), os.fsencode(right), 0x00000002):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def accepted_retry(result, output):
    if (result.get('schema_version') != 2 or result.get('completed') is not True
            or result.get('errors') or result.get('source_unchanged') is not True
            or not result.get('selected')
            or result.get('outcome') not in ('PROGRESSED', 'VERIFIED_SUCCESS')):
        raise ValueError('Doctor has no safely promotable result')
    selected = result['selected']
    candidates = [c for c in result['candidates'] if c['id'] == selected]
    comparisons = [c for c in result['comparisons'] if c['candidate'] == selected]
    if len(candidates) != 1 or len(comparisons) != 1:
        raise ValueError('Selected repair is ambiguous')
    candidate, comparison = candidates[0], comparisons[0]
    if (candidate['kind'] not in ('managed_provider', 'provider', 'runtime')
            or candidate.get('payload', {}).get('validated') is not True
            or comparison['outcome'] != result['outcome']
            or not re.fullmatch(r'retry-\d+', comparison['run_id'])):
        raise ValueError('Repair cannot be represented by a persistent bottle')
    records = [r for r in result['retries'] if r['id'] == comparison['run_id']]
    if len(records) != 1:
        raise ValueError('Selected retry is missing')
    retry = records[0]
    if (retry.get('signal') is not None or retry.get('exit_code') not in (None, 0)
            or retry['failure']['failure_class'] != 'UNKNOWN' or retry['failure'].get('signatures')
            or any(i.get('disposition') == 'TERMINAL' for i in retry['incidents'])
            or any('INCOMPLETE_EVIDENCE' in note for note in retry['limitations'])
            or retry['verification'].get('status') == 'FAIL'):
        raise ValueError('Retry still has a blocker or incomplete evidence')
    if result['outcome'] == 'PROGRESSED':
        registration = result['registration']
        minimum = registration['catalog']['policy']['minimum_progress_seconds']
        if (not retry['timed_out'] or retry['duration_seconds'] < registration['timeout_seconds']
                or retry['duration_seconds'] < result['baseline']['duration_seconds'] + minimum
                or result['baseline']['failure']['failure_class'] == 'UNKNOWN'):
            raise ValueError('Progress lacks blocker removal and sustained launch evidence')
    elif retry['verification'].get('status') != 'PASS':
        raise ValueError('Verified result lacks a passing oracle')
    directory = output / retry['id']
    if directory.is_symlink() or (directory / 'prefix').is_symlink():
        raise ValueError('Retry must be an owned real directory')
    cleanup = json.loads((directory / 'cleanup.json').read_text())
    if cleanup.get('complete') is not True or cleanup.get('remaining'):
        raise ValueError('Retry cleanup is incomplete')
    runtime = retry['runtime'].get('id', retry['runtime'].get('runtime_id'))
    if runtime not in ('wine-11.0-rosetta', 'wine-11.0-freetype'):
        raise ValueError('Retry runtime is not supported by the native launcher')
    if candidate['kind'] == 'managed_provider':
        # The native rosetta path permits builtin CLR. The legacy FreeType
        # launch policy disables it, so that combination cannot be persisted.
        if runtime != 'wine-11.0-rosetta':
            raise ValueError('Native runtime policy cannot retain this managed repair')
        receipt = json.loads((directory / 'prefix/.doctor-managed.json').read_text())
        if receipt.get('status') != 'PASS':
            raise ValueError('Managed installation receipt is not valid')
        for relative, digest in receipt['installed_files'].items():
            path = directory / 'prefix' / relative
            if not path.resolve().is_relative_to((directory / 'prefix').resolve()):
                raise ValueError('Managed receipt escapes the retry')
            if engine(1).sha256_file(path) != digest:
                raise ValueError('Installed provider changed after validation')
    return retry, runtime


def promote(bottle, result, output):
    bottle, output = Path(bottle), Path(output)
    retry, runtime = accepted_retry(result, output)
    if bottle.is_symlink() or (bottle / 'prefix').is_symlink():
        raise ValueError('Source bottle must be a real directory')
    current = fingerprint(bottle / 'prefix', output / 'promotion-source.json')
    if current.sha256 != result['source_after']['sha256']:
        raise ValueError('Source changed after Doctor finished')
    # Relative internal links survive relocation; outgoing links cannot.
    prefix = output / retry['id'] / 'prefix'
    for directory, dirs, files in os.walk(prefix, followlinks=False):
        for name in dirs + files:
            path = Path(directory) / name
            if path.is_symlink() and (os.path.isabs(os.readlink(path))
                    or not path.resolve().is_relative_to(prefix.resolve())):
                raise ValueError('Retry contains a nonportable symlink')
    staging_root = bottle.parent.parent / 'repair-rollbacks'
    staging_root.mkdir(exist_ok=True)
    staging = staging_root / (bottle.name + '-' + uuid4().hex)
    staging.mkdir()
    swapped = False
    try:
        for name in ('metadata.conf', 'state', 'product.json'):
            shutil.copyfile(bottle / name, staging / name)
        metadata = (staging / 'metadata.conf').read_text()
        metadata, count = re.subn(r'^runtime_id=.*$', 'runtime_id=' + runtime, metadata, flags=re.M)
        if count != 1 or (staging / 'state').read_text().strip() != 'ready':
            raise ValueError('Bottle metadata is invalid')
        (staging / 'metadata.conf').write_text(metadata)
        repair = dict(schema_version=1, selected=result['selected'], outcome=result['outcome'],
                      runtime_id=runtime, timestamp=datetime.now(timezone.utc).isoformat(),
                      report=str(output / 'report.json'), report_version=result['schema_version'],
                      retry_id=retry['id'], rollback_bottle=str(staging),
                      acceptance='candidate working bottle; not functional verification' if result['outcome'] == 'PROGRESSED' else 'oracle verified')
        (staging / 'repair.json').write_text(json.dumps(repair, indent=2) + '\n')
        prefix.rename(staging / 'prefix')
        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
        try:
            exchange(staging, bottle)
            swapped = True
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
        return repair
    finally:
        if not swapped:
            if (staging / 'prefix').exists():
                (staging / 'prefix').rename(prefix)
            shutil.rmtree(staging)
