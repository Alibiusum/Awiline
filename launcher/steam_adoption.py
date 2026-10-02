"""Development-only, reversible adoption of an already attested official session.

Rename opaque Valve-owned directories on the same filesystem, retaining aliases
at every old location. No authenticated files are read/copied into our metadata.
"""
from pathlib import Path
import shutil
from .steam_environment import sha256, write_metadata
from doctor.processes import owned_processes


def adopt(root, prefix, runtime, libraries, home, temp, anchor):
    state = Path(root).resolve() / '.awiline-dev/state/steam'
    sources = [Path(p).resolve(strict=True) for p in (prefix,runtime,libraries,home,temp)]
    targets = [state/'prefix', state/'runtime/wine-11.0-steam', state/'libraries', state/'home', state/'temp']
    if any(p.exists() or p.is_symlink() for p in targets) or (state/'environment.json').exists():
        raise ValueError('Managed destination already exists; adoption will not overwrite it')
    if owned_processes(sources[0]): raise RuntimeError('Close the Windows Steam session before adoption')
    entries = []
    for path, item in anchor['runtime_binaries'].items():
        path = Path(path)
        if sources[1] not in path.parents and path != sources[1]/'wine': continue
        if sha256(path) != item['sha256']: raise ValueError('Frozen runtime identity mismatch')
        entries.append({'path':str(targets[1]/path.relative_to(sources[1])), 'sha256':item['sha256']})
    if not entries: raise ValueError('No attested runtime files')
    library_entries = [{'path':str(targets[2]/p.relative_to(sources[2])), 'sha256':sha256(p)}
                       for p in (sources[2]/'lib').glob('*.dylib') if p.is_file()]
    groups = {
        'steam_crypto':[e for e in entries if any('/'+name+'/' in e['path'] for name in ('bcrypt','crypt32','secur32','ntdll'))]+library_entries,
        'coreaudio':[e for e in entries if '/winecoreaudio.drv/' in e['path']],
        'mouse_in_pointer':[e for e in entries if '/win32u/' in e['path'] or '/user32/' in e['path']],
        'vulkan':[e for e in entries if '/winevulkan/' in e['path']],
        'wow64':[e for e in entries if '/i386-windows/' in e['path']],
    }
    config = {'schema_version':1, 'prefix':str(targets[0]), 'runtime':str(targets[1]),
              'home':str(targets[3]), 'temp':str(targets[4]), 'library_path':str(targets[2]/'lib'),
              'versions':anchor.get('versions', {}),
              'capabilities':{name:{'verified':bool(files), 'files':files} for name,files in groups.items()}}
    before = shutil.disk_usage(Path(root).resolve()).free
    moves = []; state.mkdir(parents=True,exist_ok=True)
    journal = state/'adoption.json'
    write_metadata(journal, {'status':'prepared','moves':[{'from':str(a),'to':str(b)} for a,b in zip(sources,targets)],
                             'disk_free_before':before, 'opaque_state_not_inspected':True})
    try:
        for source,target in zip(sources,targets):
            target.parent.mkdir(parents=True,exist_ok=True)
            source.rename(target); moves.append((source,target)); source.symlink_to(target,target_is_directory=True)
        write_metadata(state/'environment.json',config)
    except BaseException:
        for source,target in reversed(moves):
            if source.is_symlink(): source.unlink()
            target.rename(source)
        (state/'environment.json').unlink(missing_ok=True)
        write_metadata(journal, {'status':'rolled_back','disk_free_before':before}); raise
    write_metadata(journal, {'status':'adopted', 'moves':[{'from':str(a),'to':str(b)} for a,b in moves],
                             'disk_free_before':before,'disk_free_after':shutil.disk_usage(state).free,
                             'opaque_state_not_inspected':True,'rollback':'Stop managed Windows Steam, unlink old aliases, rename managed directories back in reverse order; remove environment.json.'})
    return config
