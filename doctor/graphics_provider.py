"""Verified, local DXVK and MoltenVK provider for generic D3D11 initialization failures."""
import hashlib
import json
import platform
from pathlib import Path
import re
import shutil
import subprocess

from .models import Candidate, Outcome
from . import graphics_dependencies
from launcher.layout import Layout

PROVIDER_ID = 'graphics:dxvk-macos-moltenvk'
REQUIRED_OVERRIDES = 'd3d11=n;d3d10core=n'
REQUIRED_DLLS = {'x64': {'d3d11.dll', 'd3d10core.dll'}, 'x86': {'d3d11.dll', 'd3d10core.dll'}}
USER_GRAPHICS_REPORT = {'attribution': 'USER', 'kind': 'graphics_output_broken'}


def user_attributed(report):
    return report == USER_GRAPHICS_REPORT


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _payload(path, expected, description):
    path = Path(path)
    if path.is_symlink():
        raise ValueError(description + ' must be a regular non-symlink file')
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError(description + ' must be a regular non-symlink file')
    if not re.fullmatch(r'[0-9a-f]{64}', str(expected)) or sha256_file(path) != expected:
        raise ValueError(description + ' SHA-256 mismatch')
    return str(path)


def binary_architectures(path):
    result = subprocess.run(['lipo', '-archs', str(path)], check=True, capture_output=True,
                            text=True, timeout=15)
    return set(result.stdout.strip().split())


def load(path, *, cache_root=None):
    layout=Layout()
    attested=None
    if layout.packaged:
        from launcher.setup import load_manifest
        manifest=load_manifest(layout)
        attested={(entry['path'],entry['sha256']) for entry in manifest['files']}
        path=layout.bundle_path('Resources/graphics/graphics-provider.json')
        if (str(path),sha256_file(path)) not in attested:
            raise ValueError('Bundled graphics receipt is absent from final runtime attestation')
    path = Path(path)
    if path.is_symlink():
        raise ValueError('graphics provider manifest must not be a symlink')
    path = path.resolve(strict=True)
    if path.stat().st_size > 65536:
        raise ValueError('graphics provider manifest exceeds bound')
    data = json.loads(path.read_text())
    required = {'schema_version', 'provider_id', 'dxvk_version', 'dxvk_source', 'dxvk_license',
                'dxvk_license_source', 'moltenvk_version', 'moltenvk_source', 'moltenvk_license',
                'moltenvk_license_source', 'moltenvk_path',
                'moltenvk_sha256', 'host_architectures', 'dxvk_files', 'dll_overrides'}
    if not isinstance(data,dict):raise ValueError('Graphics provider manifest must be an object')
    acquired = 'acquisition' in data
    if layout.packaged and acquired:raise ValueError('Bundled graphics provider must not request acquisition')
    if (set(data) != (required | {'acquisition'} if acquired else required)
            or data.get('schema_version') != 1 or data.get('provider_id') != PROVIDER_ID
            or not all(isinstance(data.get(k), str) and data[k] for k in
                       ('dxvk_version', 'dxvk_source', 'dxvk_license', 'dxvk_license_source', 'moltenvk_version',
                        'moltenvk_source', 'moltenvk_license', 'moltenvk_license_source'))):
        raise ValueError('unsupported graphics provider manifest or missing provenance')
    if data['moltenvk_version'] != '1.4.2' or data['dll_overrides'] != REQUIRED_OVERRIDES:
        raise ValueError('unsupported MoltenVK version or DXVK DLL override policy')
    if not isinstance(data['host_architectures'], list) or not set(data['host_architectures']).issubset({'x86_64', 'arm64'}):
        raise ValueError('unsupported MoltenVK host architectures')
    if not {'x86_64', 'arm64'}.issubset(data['host_architectures']):
        raise ValueError('MoltenVK artifact must include x86_64 and arm64')
    if not isinstance(data['dxvk_files'], list) or len(data['dxvk_files']) != 4:
        raise ValueError('graphics provider must register the required DXVK DLLs for both guest architectures')
    base = path.parent
    if acquired:
        if cache_root is None:
            cache_root = Path.home() / 'Library/Application Support/Awiline/dependencies'
        base = graphics_dependencies.acquire(data, path, cache_root, binary_architectures)
    def payload_path(value,digest):
        if not layout.packaged:return base/value
        if not isinstance(value,str):raise ValueError('Bundled graphics payload path must be relative')
        payload=layout.bundle_path('Resources/graphics/'+value) if not Path(value).is_absolute() else None
        if payload is None or not payload.is_relative_to(base):raise ValueError('Graphics payload escapes bundled resources')
        if (str(payload),digest) not in attested:raise ValueError('Graphics payload is absent from final runtime attestation')
        return payload
    files = {'x64': {}, 'x86': {}}
    for item in data['dxvk_files']:
        if (not isinstance(item, dict) or set(item) != {'path', 'name', 'architecture', 'sha256'}
                or item['architecture'] not in files or item['name'] not in REQUIRED_DLLS['x64']
                or item['name'] in files[item['architecture']]):
            raise ValueError('invalid DXVK payload entry')
        files[item['architecture']][item['name']] = _payload(payload_path(item['path'],item['sha256']), item['sha256'], 'DXVK payload')
    if any(set(files[arch]) != REQUIRED_DLLS[arch] for arch in files):
        raise ValueError('DXVK payload is incomplete')
    library_path = payload_path(data['moltenvk_path'],data['moltenvk_sha256']) if layout.packaged else Path(data['moltenvk_path'])
    if not library_path.is_absolute():
        library_path = base / library_path
    library = _payload(library_path, data['moltenvk_sha256'], 'MoltenVK artifact')
    try:
        # Builder records architectures before the signed-final receipt is hashed.
        architectures = set(data['host_architectures']) if layout.packaged else binary_architectures(library)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError('cannot verify MoltenVK artifact architectures: ' + str(error)) from error
    if not {'x86_64', 'arm64'}.issubset(architectures):
        raise ValueError('MoltenVK artifact must contain x86_64 and arm64 architectures')
    return {**data, 'manifest_path': str(path), 'manifest_sha256': sha256_file(path),
            'cache_root': str(cache_root) if acquired else None,
            'moltenvk_path': library, 'dxvk_files_resolved': files, 'validated': True}


def candidate_for(baseline, provider, runtimes, user_report=None):
    if not provider or provider.get('validated') is not True or platform.system() != 'Darwin':
        return None
    incident = next((item for item in baseline.incidents if item.id == baseline.primary_incident), None)
    direct_failure = (baseline.failure.failure_class == 'GRAPHICS_INIT' and incident is not None
                      and incident.causal_role == 'PRIMARY' and incident.terminal
                      and incident.category == 'GRAPHICS_INIT'
                      and incident.required_capability == 'D3D11_FEATURE_LEVEL_11_0'
                      and incident.capability_inference == 'KNOWN_REQUIRED'
                      and not incident.contradictions
                      and (incident.ownership in ('PROCESS_ATTRIBUTED', 'CAPTURED_STREAM')
                           or (incident.ownership == 'FRESH_SCOPED_FILE'
                               and incident.evidence.get('freshness') in
                               ('NEW', 'APPENDED', 'REPLACED_IN_ISOLATED_RUN'))))
    reported_output = (user_attributed(user_report) and baseline.failure.failure_class == 'UNKNOWN'
                       and baseline.primary_incident is None and not baseline.verified
                       and not any(item.terminal and item.target_scope != 'CHILD' for item in baseline.incidents))
    if not (direct_failure or reported_output):
        return None
    if platform.machine() not in provider['host_architectures']:
        return None
    architecture = baseline.executable.get('architecture')
    if architecture not in ('x64', 'x86'):
        return None
    runtime = next((item for item in runtimes
                    if item.get('features', {}).get('vulkan') is True
                    and item.get('features', {}).get(architecture) is True
                    and (platform.machine() != 'arm64'
                         or item.get('features', {}).get('rosetta') is True)), None)
    if runtime is None:
        return None
    return Candidate(PROVIDER_ID, 'graphics_provider',
                     ('Direct D3D11 initialization failure' if direct_failure else 'User-reported broken graphics output')
                     + '; verified DXVK and MoltenVK provider supports the host and guest architecture',
                     {'D3D11_FEATURE_LEVEL_11_0': {'before': 'UNAVAILABLE' if direct_failure else 'UNKNOWN',
                                                   'planned': 'AVAILABLE'},
                      'graphics_backend': {'before': 'WineD3D', 'planned': 'DXVK'}},
                     {**provider, 'guest_architecture': architecture, 'runtime': runtime})


def user_report_progress(baseline, retry, minimum_seconds):
    if (baseline.failure.failure_class != 'UNKNOWN' or baseline.primary_incident is not None
            or retry.failure.failure_class != 'UNKNOWN' or retry.failed
            or retry.graphics.get('d3d11_feature_level') not in ('11_0', '11_1')
            or retry.duration_seconds < minimum_seconds
            or not (retry.timed_out or retry.exit_code == 0)):
        return Outcome.UNKNOWN
    return Outcome.PROGRESSED


def observe_capability(sources):
    """Recognize direct success telemetry emitted by D3D11 providers."""
    for source in sources:
        match = re.search(r'Using feature level D3D_FEATURE_LEVEL_(11_[01])', source.get('text', ''), re.I)
        if match:
            return {'d3d11_feature_level': match.group(1),
                    'd3d11_capability_evidence': {'source': source.get('path'),
                                                  'evidence_ref': source.get('path', '') + ':D3D_FEATURE_LEVEL'}}
    return {'d3d11_feature_level': None}


def _metadata(provider):
    result = {key: provider[key] for key in ('provider_id', 'moltenvk_version', 'moltenvk_sha256',
            'dxvk_version', 'dll_overrides', 'moltenvk_source', 'moltenvk_license',
            'moltenvk_license_source', 'dxvk_source', 'dxvk_license', 'dxvk_license_source')}
    if 'acquisition' in provider:
        result['moltenvk_patch_source'] = provider['acquisition']['patch_source']
        result['moltenvk_download_url'] = provider['acquisition']['moltenvk_url']
        result['dxvk_download_url'] = provider['acquisition']['dxvk_url']
        result['dxvk_archive_sha256'] = provider['acquisition']['dxvk_archive_sha256']
    return result


def install(provider, prefix, executable, sandbox, *, baseline_wine_path):
    """Stage files only in an owned retry clone and return its process environment."""
    prefix, executable, sandbox = Path(prefix).resolve(), Path(executable).resolve(), Path(sandbox).resolve()
    seed = sandbox.parent / 'seed/prefix'
    if (not re.fullmatch(r'retry-\d+', sandbox.name) or prefix != sandbox / 'prefix'
            or not seed.is_dir() or not prefix.is_dir() or prefix == seed.resolve()
            or prefix not in executable.parents):
        raise ValueError('graphics installation requires an isolated retry clone')
    current = load(provider['manifest_path'], cache_root=provider.get('cache_root'))
    if (current['manifest_sha256'] != provider['manifest_sha256']
            or current['moltenvk_sha256'] != provider['moltenvk_sha256']
            or current['dxvk_files'] != provider['dxvk_files']):
        raise ValueError('graphics provider inputs changed after validation')
    arch = provider.get('guest_architecture')
    if arch not in REQUIRED_DLLS:
        raise ValueError('graphics provider guest architecture is unsupported')
    if set(current['dxvk_files_resolved'][arch]) != REQUIRED_DLLS[arch]:
        raise ValueError('graphics provider lacks the required guest DLL set')
    if any(path.name.casefold() in ('d3d11.dll', 'd3d10core.dll')
           for path in executable.parent.rglob('*') if path.is_file()):
        raise ValueError('refusing to replace app-local graphics DLLs')
    # Windows child processes search system DLL directories, not the launcher's folder.
    # Replace only unmodified Wine builtins in this disposable clone.
    wine_path = Path(baseline_wine_path)
    if not wine_path.is_file():
        raise ValueError('baseline Wine executable is missing')
    # Wine's build-root executable is a symlink into tools/wine; its containing
    # directory, not the symlink target directory, holds the builtin DLLs.
    build = wine_path.parent.resolve(strict=True)
    layout=Layout()
    if layout.packaged and build!=layout.runtime_root.resolve():
        raise ValueError('Packaged graphics retry requires bundled Wine')
    replacements = []
    for architecture, windows, wine_arch in (('x64', 'system32', 'x86_64-windows'),
                                              ('x86', 'syswow64', 'i386-windows')):
        for name, source in current['dxvk_files_resolved'][architecture].items():
            destination = prefix / 'drive_c/windows' / windows / name
            builtin = (build/'lib/wine'/wine_arch/name if layout.packaged
                       else build/'dlls'/name.removesuffix('.dll')/wine_arch/name)
            if (destination.is_symlink() or builtin.is_symlink() or not destination.is_file()
                    or not builtin.is_file() or sha256_file(destination) != sha256_file(builtin)):
                raise ValueError('graphics retry may replace only a verified Wine builtin: ' + name)
            replacements.append((name, source, destination))
    installed = []
    for name, source, destination in replacements:
        shutil.copyfile(source, destination)
        installed.append({'name': name, 'path': str(destination.relative_to(prefix)),
                          'sha256': sha256_file(destination)})
    support = sandbox / 'awiline-support/graphics'
    library_directory = support / 'moltenvk'
    library_directory.mkdir(parents=True, exist_ok=False)
    library = library_directory / 'libMoltenVK.dylib'
    shutil.copyfile(current['moltenvk_path'], library)
    if sha256_file(library) != current['moltenvk_sha256']:
        raise ValueError('staged MoltenVK artifact SHA-256 mismatch')
    licenses = support / 'licenses'
    licenses.mkdir()
    for name in ('DXVK-LICENSE', 'MoltenVK-LICENSE'):
        shutil.copyfile(Path(__file__).with_name('licenses') / name, licenses / name)
    metadata = _metadata(current)
    metadata.update(schema_version=1, dxvk_files=installed)
    (support / 'provider.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    (support / 'runtime.conf').write_text('schema_version=1\ndll_overrides=' + current['dll_overrides']
        + '\nmoltenvk_sha256=' + current['moltenvk_sha256'] + '\n')
    environment = {'DYLD_LIBRARY_PATH': str(library_directory),
                   'WINEDLLOVERRIDES': current['dll_overrides']}
    return environment, metadata
