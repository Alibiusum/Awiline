"""Prepare a self-contained seed before the legacy clone/retry machinery runs."""
import os
from pathlib import Path
import shutil
import subprocess
from .legacy import engine
from .models import EnvironmentFingerprint
from launcher.layout import Layout


def contains(root, path):
    return path == root or root in path.parents


def fingerprint(source, output):
    v1 = engine(1)
    data = {'prefix': v1.tree_inventory(source)}
    external = source.parent / 'external'
    if external.is_dir() and not external.is_symlink():
        data['external'] = v1.tree_inventory(external)
    digest = v1.digest(data)
    v1.write_json(output, data)
    return EnvironmentFingerprint(digest, str(output), 'entire source prefix and adjacent external/; symlinks not followed')


def sanitize(prefix, source=None):
    """Rebase internal links; copy prior isolated external data; disconnect host links.

    Never recursively copy arbitrary host Documents or a Wine Z: drive.
    """
    prefix = prefix.resolve()
    source = (source or prefix).resolve()
    excluded = []
    layout = Layout()
    bundle_runtime = layout.runtime_root.resolve() if layout.packaged else None
    external = source.parent / 'external'
    owned = prefix / 'drive_c' / '.doctor-external'
    links = []
    for directory, dirs, files in os.walk(prefix, followlinks=False):
        links.extend(Path(directory) / n for n in dirs + files if (Path(directory) / n).is_symlink())
    for link in links:
        relative = link.relative_to(prefix)
        original = source / relative
        try:
            resolved = original.resolve()
        except (OSError, RuntimeError):
            raise ValueError('cyclic or unreadable symlink: ' + str(relative))
        if contains(source, resolved):
            destination = prefix / resolved.relative_to(source)
        elif contains(prefix, resolved):
            destination = resolved
        elif bundle_runtime and contains(bundle_runtime,resolved):
            # Installed Wine module links are immutable, attested app resources.
            destination = resolved
        elif external.is_dir() and not external.is_symlink() and contains(external, resolved) and source != prefix:
            destination = owned / 'retained' / resolved.relative_to(external)
            if not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                if resolved.is_dir():
                    engine(1).v0._clone_tree(resolved, destination)
                else:
                    shutil.copyfile(resolved, destination)
        else:
            excluded.append({'path': str(relative), 'target': str(resolved), 'action': 'disconnected'})
            link.unlink()
            if relative.parts[0] != 'dosdevices':
                link.mkdir()
            continue
        link.unlink()
        link.symlink_to(os.path.relpath(destination, link.parent), target_is_directory=destination.is_dir())
    # Retained external folders must themselves contain no host escapes.
    for directory, dirs, files in os.walk(prefix, followlinks=False):
        for name in dirs + files:
            link = Path(directory) / name
            if (link.is_symlink() and not contains(prefix, link.resolve())
                    and not (bundle_runtime and contains(bundle_runtime,link.resolve()))):
                raise ValueError('nested outgoing symlink in staged seed: ' + str(link))
    return excluded


def stage_source(source, output):
    source = source.resolve()
    prefix = output.resolve() / 'seed' / 'prefix'
    prefix.parent.mkdir()
    engine(1).v0._clone_tree(source, prefix)
    return prefix, sanitize(prefix, source)


def make_seed(executable, app_root, runtime, output):
    sandbox = output / 'seed'
    sandbox.mkdir()
    prefix = sandbox / 'prefix'
    env = engine(1).isolated_env(sandbox)
    wine = Path(runtime['wine_path'])
    with (sandbox / 'bootstrap.log').open('wb') as log:
        try:
            subprocess.run([str(wine), 'wineboot', '-u'], env=env, stdout=log, stderr=log, timeout=60, check=True)
        finally:
            for flag in ('-k', '-w'):
                result = subprocess.run([str(wine.parent / 'server/wineserver'), flag], env=env, capture_output=True, timeout=15)
                if result.returncode not in ((0, 1) if flag == '-k' else (0,)):
                    result.check_returncode()
    excluded = sanitize(prefix)
    dest = prefix / 'drive_c' / 'doctor-input'
    if app_root:
        root = Path(app_root).resolve(strict=True)
        if not root.is_dir() or root == Path.home() or root == Path('/') or not contains(root, executable):
            raise ValueError('app-root must be a dedicated folder containing the executable')
        # Explicit app inputs must be self-contained, not symlinks to unrelated data.
        for directory, dirs, files in os.walk(root, followlinks=False):
            for name in dirs + files:
                p = Path(directory) / name
                if p.is_symlink():
                    raise ValueError('app-root symlinks are unsupported; supply a self-contained folder')
        engine(1).v0._clone_tree(root, dest)
        target = dest / executable.relative_to(root)
    else:
        dest.mkdir()
        target = dest / executable.name
        shutil.copyfile(executable, target)
    return prefix, target, excluded
