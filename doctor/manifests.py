"""Local, explicit catalogs. No downloading, guessed fixes or executable recipes."""
import base64
import json
import math
from pathlib import Path
import re
from .legacy import engine
from launcher.layout import Layout

DEFAULT_POLICY = json.loads(Path(__file__).with_name('catalog.json').read_text())['policy']


def read_json(path):
    return json.loads(Path(path).read_text())


def absolute(value, parent):
    return str((parent / value).resolve())


def load_catalog(path):
    path = Path(path).resolve(strict=True)
    data = read_json(path)
    if data.get('schema_version') != 1 or not data.get('runtimes'):
        raise ValueError('catalog needs schema_version=1 and runtimes')
    allowed = {'schema_version', 'default_runtime', 'runtimes', 'providers_root', 'graphics_catalog', 'capture_tool', 'policy', 'freeze_dependencies', 'managed_provider', 'graphics_provider'}
    if set(data) - allowed:
        raise ValueError('unsupported catalog fields')
    layout = Layout()
    if layout.packaged:
        from launcher.setup import load_manifest
        load_manifest(layout)
        data['runtimes'] = [dict(next(r for r in data['runtimes'] if r['id']=='wine-11.0-rosetta'),build=str(layout.runtime_root))]
        for key in ('providers_root','graphics_catalog','managed_provider'):
            data.pop(key,None)
        data['graphics_provider'] = str(layout.contents/'Resources/graphics/graphics-provider.json')
        data['freeze_dependencies'] = []
        data['capture_tool'] = str(layout.contents/'Helpers/doctor-capture-window')
    ids = []
    for runtime in data['runtimes']:
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', runtime['id']):
            raise ValueError('invalid runtime id')
        if not runtime.get('source') or not runtime.get('license'):
            raise ValueError('runtime provenance required')
        runtime['build'] = absolute(runtime['build'], path.parent)
        ids.append(runtime['id'])
    if len(ids) != len(set(ids)) or data['default_runtime'] not in ids:
        raise ValueError('duplicate or missing default runtime')
    for key in ('providers_root', 'graphics_catalog', 'capture_tool', 'managed_provider', 'graphics_provider'):
        if data.get(key):
            data[key] = absolute(data[key], path.parent)
    data['freeze_dependencies'] = [absolute(p, path.parent) for p in data.get('freeze_dependencies', [])]
    policy = {**DEFAULT_POLICY, **data.get('policy', {})}
    if set(policy) != set(DEFAULT_POLICY):
        raise ValueError('unknown policy setting')
    for key, value in policy.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError('invalid numeric policy: ' + key)
    if (not isinstance(policy['max_candidates'], int) or policy['max_candidates'] > 4
            or policy['timeout_seconds'] > 120 or policy['graphics_samples'] != 3
            or policy['graphics_minimum_frames'] != 60 or policy['graphics_interval_seconds'] != 1
            or not 0 < policy['graphics_threshold'] <= 1 or policy['graphics_progress_delta'] > 1
            or policy['graphics_max_score_spread'] > 1 or policy['graphics_pixel_tolerance'] > 255):
        raise ValueError('policy exceeds bounded Doctor limits')
    data['policy'] = policy
    data['path'] = str(path)
    data['sha256'] = engine(1).sha256_file(path)
    return data


def load_oracle(path, policy):
    if path is None:
        return None
    path = Path(path).resolve(strict=True)
    oracle = read_json(path)
    if oracle.get('schema_version') != 1:
        raise ValueError('oracle schema_version must be 1')
    kind = oracle.get('kind', 'graphics' if 'reference' in oracle else '')
    if kind == 'stdout_bytes':
        expected = base64.b64decode(oracle['expected_base64'], validate=True)
        if len(expected) > 1_000_000:
            raise ValueError('stdout oracle exceeds 1 MB')
    elif kind in ('graphics', 'window_image'):
        if oracle.get('fixed_scene') is not True or not oracle.get('source'):
            raise ValueError('graphics oracle requires an attributed fixed scene')
        oracle['reference'] = absolute(oracle['reference'], path.parent)
        if engine(1).sha256_file(oracle['reference']) != oracle['reference_sha256']:
            raise ValueError('oracle image changed')
        checks = {'threshold': 'graphics_threshold', 'progress_delta': 'graphics_progress_delta',
                  'max_score_spread': 'graphics_max_score_spread', 'pixel_tolerance': 'graphics_pixel_tolerance'}
        for key, setting in checks.items():
            if oracle.get(key) != policy[setting]:
                raise ValueError('oracle differs from catalog policy: ' + key)
        if kind == 'graphics':
            trigger = oracle.get('capture_trigger', {})
            for key, setting in {'samples': 'graphics_samples', 'minimum_frames': 'graphics_minimum_frames', 'interval_seconds': 'graphics_interval_seconds'}.items():
                if trigger.get(key) != policy[setting]:
                    raise ValueError('oracle capture trigger differs from policy')
        else:
            if oracle.get('reference_layout') != 'raw_window' or oracle.get('crop') is not None:
                raise ValueError('window_image requires raw_window reference coordinates; use explicit regions, not a global crop')
            times = oracle.get('capture_seconds', [])
            if (len(times) != 3 or any(isinstance(t,bool) or not isinstance(t,(int,float)) or not math.isfinite(t) or not 1 <= t <= 110 for t in times)
                    or any(b-a < 1 for a,b in zip(times,times[1:])) or not oracle.get('scope')):
                raise ValueError('window oracle needs three increasing bounded capture times and explicit scope')
            if oracle.get('observation_bound') is not True:
                raise ValueError('window oracle must explicitly permit observation-bound termination')
            regions = oracle.get('regions', [])
            if not isinstance(regions,list) or not 1 <= len(regions) <= 8:
                raise ValueError('window oracle requires 1..8 explicit verification regions')
            for region in regions:
                crop=region.get('crop',[])
                if (not region.get('id') or len(crop)!=4 or any(isinstance(n,bool) or not isinstance(n,int) for n in crop)
                        or min(crop[:2])<0 or min(crop[2:])<2 or max(crop)>8192):
                    raise ValueError('invalid verification region')
    else:
        raise ValueError('only stdout_bytes, graphics and window_image oracles are supported')
    return {**oracle, 'kind': kind, 'path': str(path), 'sha256': engine(1).sha256_file(path)}


def runtime_manifests(catalog, probe_prefix):
    v1 = engine(1)
    manifests = []
    for entry in catalog['runtimes']:
        if entry.get('optional') is True and not Path(entry['build']).is_dir():
            continue
        manifest = v1.v0.read_manifest(Path(entry['build']), probe_prefix)
        manifest.runtime_id = entry['id']
        manifests.append(manifest)
    return manifests


def runtime_record(manifest):
    layout = Layout()
    if layout.packaged:
        from launcher.setup import load_manifest
        load_manifest(layout)
        return {**manifest.serializable(), 'wine_sha256': engine(1).sha256_file(manifest.wine_path),
                'config_sha256': engine(1).sha256_file(layout.contents/'Resources/runtime-manifest.json')}
    v1 = engine(1)
    return {**manifest.serializable(), 'wine_sha256': v1.sha256_file(manifest.wine_path),
            'config_sha256': v1.sha256_file(manifest.wine_path.parent / 'config.log')}
