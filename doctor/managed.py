"""Pinned Wine Mono provider. No downloads, app rules or arbitrary install recipes."""
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
from .legacy import engine
from .models import Candidate

MONO_FILES = {'drive_c/windows/mono/mono-2.0/bin/libmono-2.0-x86.dll',
              'drive_c/windows/mono/mono-2.0/lib/mono/4.5/mscorlib.dll'}


def load(path):
    path = Path(path).resolve(strict=True)
    if path.stat().st_size > 65536:
        raise ValueError('managed manifest exceeds bound')
    data = json.loads(path.read_text())
    if (data.get('schema_version') != 1 or data.get('kind') != 'wine_mono'
            or not re.fullmatch(r'[a-zA-Z0-9_.-]+', data.get('id', ''))
            or not all(data.get(k) for k in ('source', 'license', 'license_source', 'version'))
            or data.get('guest_architecture') != 'x86' or data.get('requires_32bit') is not True
            or set(data.get('installed_files', {})) != MONO_FILES
            or set(data.get('runtime', {})) != {'wine_version', 'wine_sha256', 'config_sha256'}):
        raise ValueError('unsupported managed provider manifest')
    hashes = [data.get('sha256', ''), data['runtime']['wine_sha256'],
              data['runtime']['config_sha256'], *data['installed_files'].values()]
    if not all(isinstance(h, str) and re.fullmatch('[0-9a-f]{64}', h) for h in hashes):
        raise ValueError('managed provider hashes required')
    package = (path.parent / data['package']).resolve(strict=True)
    if engine(1).sha256_file(package) != data['sha256']:
        raise ValueError('managed provider payload hash mismatch')
    with package.open('rb') as stream:
        if stream.read(8) != bytes.fromhex('d0cf11e0a1b11ae1'):
            raise ValueError('managed provider is not an MSI compound file')
    return {**data, 'package':str(package), 'manifest_path':str(path),
            'manifest_sha256':engine(1).sha256_file(path)}


def runtime_matches(provider, runtime):
    return (provider['host_architecture'] == platform.machine()
            and all(runtime.get(k) == value for k, value in provider['runtime'].items())
            and runtime.get('features', {}).get('x86') is True)


def conflicting_runtime(prefix):
    windows = Path(prefix) / 'drive_c/windows'
    return ((windows/'mono').exists() or any((windows/'Microsoft.NET').glob('Framework*/v*/clr.dll'))
            or any((windows/'Microsoft.NET').glob('Framework*/v*/mscorwks.dll')))


def candidate_for(baseline, prefix, manifest):
    from .engine import candidate_gate
    if not manifest or not candidate_gate(baseline):
        return [], []
    try:
        provider = load(manifest)
    except (OSError, ValueError, TypeError, KeyError) as error:
        return [], [{'status':'REJECTED', 'reason':'Managed provider unavailable: '+str(error)}]
    pe = baseline.executable
    clr = pe.get('clr_metadata', {})
    state = baseline.effective_capabilities.get('CLR_BOOTSTRAP', {})
    if (pe.get('architecture') != 'x86' or pe.get('clr_header') is not True
            or clr.get('il_only') is not True or clr.get('requires_32bit') is not True
            or not runtime_matches(provider, baseline.runtime)
            or state.get('state') != 'DISABLED' or state.get('file_present') is not True
            or state.get('environment_override') != ''
            or state.get('registry_override') not in (None, 'builtin', 'b')
            or conflicting_runtime(prefix)):
        return [], [{'status':'REJECTED', 'reason':'Managed provider architecture/runtime/state lacks a validated delta.'}]
    return [Candidate('managed:'+provider['id'], 'managed_provider',
                      'Direct CLR bootstrap failure: install verified Wine Mono and enable builtin CLR in retry clone',
                      {'CLR_BOOTSTRAP':{'before':'DISABLED','planned':'AVAILABLE'},
                       'MANAGED_RUNTIME':{'before':'MISSING','planned':'AVAILABLE'}},
                      {**provider,'enable_builtin_clr':True})], []


def install(plan, runtime, prefix, sandbox):
    """Only the orchestrator's new retry clone can receive the pinned MSI."""
    prefix, sandbox = Path(prefix).resolve(), Path(sandbox).resolve()
    seed = sandbox.parent/'seed/prefix'
    if (prefix != sandbox/'prefix' or not re.fullmatch(r'retry-\d+', sandbox.name)
            or not seed.is_dir() or prefix == seed.resolve()):
        raise ValueError('managed installation requires an isolated retry clone')
    for directory, dirs, files in os.walk(prefix, followlinks=False):
        for name in dirs + files:
            p = Path(directory)/name
            if p.is_symlink() and prefix not in p.resolve().parents:
                raise ValueError('managed retry has an outgoing link')
    current = load(plan['manifest_path'])
    if (current['manifest_sha256'] != plan['manifest_sha256']
            or current['sha256'] != plan['sha256'] or not runtime_matches(current, runtime)
            or engine(1).sha256_file(runtime['wine_path']) != current['runtime']['wine_sha256']
            or conflicting_runtime(prefix)):
        raise ValueError('managed installation inputs changed or runtime conflicts')
    stage = prefix/'drive_c/doctor-managed-install'
    stage.mkdir(exist_ok=False)
    shutil.copyfile(current['package'], stage/'mono.msi')
    if engine(1).sha256_file(stage/'mono.msi') != current['sha256']:
        raise ValueError('staged managed payload changed')
    env = engine(1).isolated_env(sandbox)
    env['WINEDLLOVERRIDES'] = 'mscoree=b;mshtml='
    command = [runtime['wine_path'], 'msiexec', '/i', 'C:\\doctor-managed-install\\mono.msi',
               '/qn', '/norestart', '/l*v', 'C:\\doctor-managed-install\\install.log']
    receipt = {'provider':current['id'], 'package_sha256':current['sha256'], 'argv':command,
               'prefix':str(prefix), 'environment':env, 'timeout_seconds':150, 'status':'FAILED'}
    try:
        with (sandbox/'managed-install.stdout').open('wb') as out, (sandbox/'managed-install.stderr').open('wb') as err:
            result = subprocess.run(command, env=env, cwd=prefix, stdout=out, stderr=err, timeout=150)
        receipt['exit_code'] = result.returncode
        result.check_returncode()
        for name, digest in current['installed_files'].items():
            if engine(1).sha256_file(prefix/name) != digest:
                raise ValueError('installed managed runtime verification failed: '+name)
        receipt.update(status='PASS', installed_files=current['installed_files'])
    finally:
        try:
            engine(1).stop_prefix_server(Path(runtime['wine_path']).parent/'server/wineserver', env)
        finally:
            engine(1).write_json(sandbox/'managed-install.json', receipt)
    engine(1).write_json(prefix/'.doctor-managed.json', receipt)
    return receipt
