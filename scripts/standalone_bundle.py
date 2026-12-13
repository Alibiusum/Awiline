#!/usr/bin/env python3
"""Developer-only assembly of an immutable Awiline bundle from receipted inputs.

No downloads, prefix adoption, or signing-policy changes occur here. The resulting
local-validation artifact is ad-hoc signed and is not a public notarized release.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import tarfile
import zipfile

BUILD_COMMANDS=[]
BUILD_WARNINGS=[]
CAPABILITIES=('steam_crypto','coreaudio','mouse_in_pointer','vulkan','wow64')
MAGICS={bytes.fromhex(value) for value in ('feedface','cefaedfe','feedfacf','cffaedfe','cafebabe','bebafeca','cafebabf','bfbafeca')}


def run(arguments):
    command=[str(arg) for arg in arguments]
    result=subprocess.run(command,check=True,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    BUILD_COMMANDS.append(command)
    if result.stderr.strip():BUILD_WARNINGS.append({'command':command,'stderr':result.stderr.strip()})
    return result.stdout


def digest(path):
    result=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):result.update(chunk)
    return result.hexdigest()


def input_lock():
    return json.loads((Path(__file__).resolve().parents[1]/'runtime/standalone-inputs.json').read_text())



def verify_stage(contents,cache):
    """Check the original input stage before install-name or signature changes."""
    contents=Path(contents);cache=Path(cache);audit_symlinks(contents)
    provenance=json.loads((contents/'Resources/sources/runtime-provenance.json').read_text())
    lock=input_lock()
    for group in CAPABILITIES:
        receipt=provenance.get('capability_source_receipts',{}).get(group,{})
        if not receipt.get('files'):raise ValueError('Missing capability source receipt: '+group)
        for item in receipt['files']:
            path=contents/item['path']
            if not inside(path,contents) or not item.get('staging_sha256') or digest(path)!=item['staging_sha256']:
                raise ValueError('Staged capability hash mismatch: '+item['path'])
    source_hashes={item.get('archive_sha256') for item in lock.get('native_source_inputs',[])}|{lock.get('runtime',{}).get('sha256')}
    for item in provenance.get('source_archives',[]):
        path=contents/item['path']
        if not inside(path,contents) or item['sha256'] not in source_hashes or digest(path)!=item['sha256']:raise ValueError('Source archive hash mismatch: '+item['path'])
    if not provenance.get('source_archives'):raise ValueError('Source archives required')
    graphics=json.loads((Path(__file__).resolve().parents[1]/lock['graphics_provider_receipt']).read_text())
    graphics_root=contents/'Resources/graphics'
    staged_graphics=json.loads((graphics_root/'graphics-provider.json').read_text())
    if staged_graphics!=graphics:raise ValueError('Graphics provider receipt mismatch')
    for item in [{'path':graphics['moltenvk_path'],'sha256':graphics['moltenvk_sha256']}]+graphics['dxvk_files']:
        path=graphics_root/item['path']
        if not inside(path,graphics_root) or digest(path)!=item['sha256']:raise ValueError('Graphics stage hash mismatch: '+item['path'])
    receipt=json.loads((contents/'Resources/python-dependencies.json').read_text())
    entries={item['filename']:item for item in receipt.get('inputs',[])}
    pinned={item['filename']:item for item in lock['inputs']}
    if entries!=pinned:raise ValueError('Unexpected Python input receipt')
    expected={};links={}
    for filename,item in pinned.items():
        checksum=item['sha256'];archive=cache/filename
        if digest(archive)!=checksum:raise ValueError('Python input archive hash mismatch: '+filename)
        if filename.endswith('.tar.gz'):
            with tarfile.open(archive) as distribution:
                for member in distribution:
                    relative=Path(member.name).relative_to('python')
                    if member.issym():links[relative]=member.linkname
                    elif member.isfile() and relative.suffix!='.pyc':
                        stream=distribution.extractfile(member)
                        expected[relative]=hashlib.sha256(stream.read()).hexdigest()
        else:
            with zipfile.ZipFile(archive) as wheel:
                for member in wheel.infolist():
                    if not member.is_dir():expected[Path('lib/python3.13/site-packages')/member.filename]=hashlib.sha256(wheel.read(member)).hexdigest()
    root=contents/'Frameworks/Python'
    for relative,checksum in expected.items():
        path=root/relative
        if not inside(path,root) or not path.is_file() or path.is_symlink() or digest(path)!=checksum:
            raise ValueError('Python staged input differs from pinned archive: '+str(relative))
    for relative,target in links.items():
        path=root/relative
        if not path.is_symlink() or os.readlink(path)!=target:raise ValueError('Python staged link differs from pinned archive: '+str(relative))
    for path in root.rglob('*'):
        if path.is_file() and path.suffix!='.pyc' and path.relative_to(root) not in expected and path.relative_to(root) not in links:
            raise ValueError('Unreceipted Python staged file: '+str(path.relative_to(root)))
    return provenance


def inside(path,root):
    return path.resolve().is_relative_to(root.resolve())


def audit_symlinks(contents):
    contents=Path(contents).resolve()
    for path in contents.rglob('*'):
        if not path.is_symlink():continue
        target=os.readlink(path)
        boundary=contents
        for payload in ('Frameworks/Python','Frameworks/Wine','Resources/app'):
            root=contents/payload
            if path==root or path.is_relative_to(root.resolve()):boundary=root.resolve();break
        if os.path.isabs(target) or not path.exists() or not inside(path,boundary):
            raise ValueError('Escaping, absolute, or broken payload symlink: '+str(path))


def macho_files(contents):
    result=[]
    for path in contents.rglob('*'):
        if path.is_symlink() or not path.is_file():continue
        with path.open('rb') as stream:magic=stream.read(4)
        if magic in MAGICS:result.append(path)
    return sorted(result)


def parse_dependencies(output):
    return list(dict.fromkeys(line.strip().split(' (compatibility version',1)[0]
                             for line in output.splitlines() if line.startswith('\t')))


def parse_rpaths(output):
    lines=output.splitlines();result=[]
    for index,line in enumerate(lines):
        if line.strip()=='cmd LC_RPATH':
            for value in lines[index+1:index+5]:
                if value.strip().startswith('path '):result.append(value.strip()[5:].rsplit(' (offset ',1)[0]);break
    return list(dict.fromkeys(result))


def check_load_path(value):
    if value.startswith(('/usr/lib/','/System/Library/','@loader_path/','@executable_path/','@rpath/')):return
    raise ValueError('Unsupported external native load path: '+value)


def expand_path(value,binary,executable):
    if value.startswith('@loader_path/'):
        return binary.parent/value[len('@loader_path/'):]
    if value.startswith('@executable_path/'):
        return executable/value[len('@executable_path/'):]
    return Path(value)


def normalize_native_rpaths(contents):
    removed=[]
    for binary in macho_files(contents):
        for value in parse_rpaths(run(['/usr/bin/otool','-l',binary])):
            if value.startswith('/') and not value.startswith(('/usr/lib/','/System/Library/')):
                run(['/usr/bin/install_name_tool','-delete_rpath',value,binary])
                removed.append({'path':str(binary.relative_to(contents)),'rpath':value})
    return removed


def audit_native(contents):
    contents=Path(contents).resolve();binaries=macho_files(contents);records=[]
    executables=[(contents/path).resolve() for path in ('MacOS','Helpers','Frameworks/Python/bin','Frameworks/Wine/bin')]
    executable_rpaths={}
    def payload(binary):
        for name in ('Frameworks/Python','Frameworks/Wine'):
            if binary.is_relative_to((contents/name).resolve()):return name
        return str(binary.parent.relative_to(contents))
    raw={}
    for binary in binaries:
        dependencies=parse_dependencies(run(['/usr/bin/otool','-L',binary]))
        rpaths=parse_rpaths(run(['/usr/bin/otool','-l',binary]))
        # LC_ID_DYLIB is the first -L record for a dylib and is not a load edge.
        ids=run(['/usr/bin/otool','-D',binary]).splitlines()
        own_ids={line.strip() for line in ids if line and not line.endswith(':') and ' (architecture ' not in line}
        raw[binary]=(dependencies,rpaths,own_ids)
        if binary.parent in executables:
            for value in rpaths:
                check_load_path(value)
                executable_rpaths.setdefault(payload(binary),[]).append(expand_path(value,binary,binary.parent))
    for binary,(dependencies,rpaths,own_ids) in raw.items():
        for value in rpaths:
            check_load_path(value)
            candidates=[expand_path(value,binary,entry) for entry in executables]
            if value.startswith('@rpath/') or not any(inside(path,contents) for path in candidates):
                raise ValueError('Native rpath leaves bundle: '+str(binary)+': '+value)
        for value in dependencies:
            if value in own_ids:continue
            check_load_path(value)
            if value.startswith(('/usr/lib/','/System/Library/')):continue
            if value.startswith('@rpath/'):
                contexts=[entry for entry in executables if payload(entry/'binary')==payload(binary)] or [binary.parent]
                roots=executable_rpaths.get(payload(binary),[])+[expand_path(rpath,binary,entry) for rpath in rpaths for entry in contexts]
                candidates=[root/value[len('@rpath/'):] for root in roots]
            else:candidates=[expand_path(value,binary,entry) for entry in executables]
            if not any(path.is_file() and inside(path,contents) for path in candidates):
                raise ValueError('Unresolved bundled native dependency: '+str(binary)+': '+value)
        records.append({'path':str(binary.relative_to(contents)),'dependencies':dependencies,'rpaths':rpaths})
    return records


def identity(contents,relative):
    path=contents/relative
    if not path.is_file() or not inside(path,contents):raise ValueError('Missing manifest input: '+relative)
    return {'path':relative,'sha256':digest(path)}


def make_manifest(contents,provenance,critical):
    entries={}
    def add(relative):
        if relative not in entries:entries[relative]=identity(contents,relative)
        return entries[relative]
    for relative in critical:add(relative)
    capabilities={}
    for name in CAPABILITIES:
        receipt=provenance.get('capability_source_receipts',{}).get(name)
        if not receipt or not receipt.get('files'):raise ValueError('Missing capability source receipt: '+name)
        capabilities[name]={'verified':True,'provenance':{'kind':'signed-file-attestation','source_receipt':receipt,
            'standalone_behavior_verified':False},'files':[add(entry['path']) for entry in receipt['files']]}
    return {'schema_version':1,'runtime_id':'wine-11.0-rosetta','versions':{**provenance.get('versions',{}),
            'Python':'3.13.18','Pillow':'13.0.0','NumPy':'2.5.5'},'files':list(entries.values()),'capabilities':capabilities}


def framework_envelopes(contents,temporary):
    """Seal data-heavy runtimes as proper nested frameworks, keeping public paths."""
    source=temporary/'runtime-envelope.c'
    source.write_text('/* Awiline-owned framework metadata entry point; not a runtime loader. */\nunsigned awiline_runtime_bundle_version(void) { return 1; }\n')
    shutil.copy2(source,contents/'Resources/sources/awiline-runtime-envelope.c')
    result=[]
    for name in ('Python','Wine'):
        old=contents/'Frameworks'/name;framework=old.with_suffix('.framework')
        old.rename(framework);old.symlink_to(framework.name)
        (framework/'Resources').mkdir(exist_ok=True)
        marker='Awiline'+name+'Runtime'
        if any(path.name.casefold()==marker.casefold() for path in framework.iterdir()):
            raise ValueError('Framework entry point collides with runtime payload: '+marker)
        (framework/'Resources/Info.plist').write_bytes(plistlib.dumps({'CFBundleExecutable':marker,
            'CFBundleIdentifier':'dev.awiline.runtime.'+name.lower(),'CFBundlePackageType':'FMWK','CFBundleVersion':'1'}))
        run(['/usr/bin/clang','-target','arm64-apple-macos26.0','-dynamiclib','-Os',source,
            '-Wl,-install_name,@rpath/'+name+'.framework/'+marker,'-o',framework/marker])
        result.append(framework)
    return result


def copy_tree(source,destination):
    # cp -c is an APFS clone; fallback preserves symlinks and metadata elsewhere.
    try:run(['/bin/cp','-cR',source,destination])
    except subprocess.CalledProcessError:
        if destination.exists():shutil.rmtree(destination)
        shutil.copytree(source,destination,symlinks=True)


def assemble(args):
    repository=Path(__file__).resolve().parents[1];app=Path(args.app).resolve()
    dependencies=Path(args.dependencies).resolve()
    if app.suffix!='.app' or app.exists():raise ValueError('Output must be a new .app path')
    if app.is_relative_to(dependencies):raise ValueError('Output cannot be inside the dependency stage')
    if not (dependencies/'Resources/sources/runtime-provenance.json').is_file():raise ValueError('Receipted dependency stage required')
    if not (dependencies/'Resources/python-dependencies.json').is_file():raise ValueError('Python source/license receipt required')
    provenance=verify_stage(dependencies,Path(args.input_cache) if args.input_cache else dependencies.parent.parent/'downloads')
    app.parent.mkdir(parents=True,exist_ok=True)
    temporary=Path(tempfile.mkdtemp(prefix='.Awiline-standalone-',dir=app.parent));staged=temporary/'Awiline.app';staged.mkdir()
    try:
        contents=staged/'Contents';copy_tree(dependencies,contents)
        # Regenerate no bytecode at runtime (-B); never trust build-host caches.
        for path in (contents/'Frameworks/Python').rglob('*.pyc'):path.unlink()
        # Console entrypoints are developer tooling and are not part of user setup.
        for path in (contents/'Frameworks/Python/bin').iterdir():
            if not path.name.startswith('python'):path.unlink()
            elif 'config' in path.name:path.unlink()
        for path in ('MacOS','Helpers','Resources/app','Resources/licenses/python'): (contents/path).mkdir(parents=True,exist_ok=True)
        for source,relative in ((args.gui,'MacOS/Awiline'),(args.native_helper,'Helpers/awiline'),
            (args.window_probe,'Helpers/doctor-window-probe'),(args.capture_helper,'Helpers/doctor-capture-window')):
            shutil.copy2(source,contents/relative);(contents/relative).chmod(0o755)
        if getattr(args,'steam_wrapper',None):
            binary=Path(args.steam_wrapper)
            if binary.is_symlink() or not binary.is_file():raise ValueError('Steam wrapper must be a regular build artifact')
            hook=binary.with_name('awiline-steam-quit-hook.dll')
            if hook.is_symlink() or not hook.is_file():raise ValueError('Rebuilt Steam wrapper requires its quit hook DLL')
            if args.steam_wrapper_target!='x86_64-w64-mingw32' or not args.steam_wrapper_compiler_version:
                raise ValueError('Wrapper compiler version and x86_64 target receipt required')
            shutil.copy2(binary,contents/'Resources/support/steamwebhelper-wrapper.exe')
            shutil.copy2(hook,contents/'Resources/support/awiline-steam-quit-hook.dll')
            sources=contents/'Resources/sources/awiline-steam-helpers';sources.mkdir(parents=True,exist_ok=True)
            for name in ('steam_webhelper.c','steam_quit_hook.c','STEAM_WEBHELPER_LICENSE'):
                shutil.copy2(repository/'launcher/windows'/name,sources/name)
            (sources/'webhelper-build.json').write_text(json.dumps({
                'source':'steam_webhelper.c','source_sha256':digest(sources/'steam_webhelper.c'),
                'binary_sha256':digest(contents/'Resources/support/steamwebhelper-wrapper.exe'),
                'hook_source_sha256':digest(sources/'steam_quit_hook.c'),
                'hook_binary_sha256':digest(contents/'Resources/support/awiline-steam-quit-hook.dll'),
                'license':'MIT','target':args.steam_wrapper_target,'compiler_version':args.steam_wrapper_compiler_version,
                'flags':['-Wall','-Wextra','-Werror','-O2','-municode','-lshell32','-luser32'],
                'hook_flags':['-Wall','-Wextra','-Werror','-O2','-shared','-luser32'],
                'behavior':'Targeted WM_ENDSESSION observation; graceful Steam IPC shutdown on Dock Quit'
            },indent=2)+'\n')
        for package in ('launcher','doctor'):
            for source in (repository/package).rglob('*'):
                if source.is_file() and not source.is_symlink() and (source.suffix in ('.py','.json') or 'licenses' in source.parts) and '__pycache__' not in source.parts:
                    destination=contents/'Resources/app'/source.relative_to(repository)
                    destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,destination)
        for source in (repository/'scripts').glob('*'):
            if source.is_file() and not source.is_symlink() and (source.name.startswith('awiline') and source.suffix=='.py' or source.name=='doctor-capture-window.swift'):
                destination=contents/'Resources/app/scripts'/source.name;destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,destination)
        for name in ('Awiline.icns','AwilineBrand.png','AwilineHero.png'):
            shutil.copy2(repository/'macos/Resources'/name,contents/'Resources'/name)
        shutil.copy2(repository/'launcher/builtin-profiles.json',contents/'Resources/builtin-profiles.json')
        shutil.copy2(contents/'Frameworks/Python/lib/python3.13/LICENSE.txt',contents/'Resources/licenses/python/CPython-LICENSE.txt')
        shutil.copy2(contents/'Resources/graphics/moltenvk/libMoltenVK.dylib',contents/'Frameworks/Wine/lib/libMoltenVK.dylib')
        (contents/'Resources/standalone-layout').write_text('awiline-standalone-v1\n')
        info=plistlib.loads((repository/'macos/Info.plist').read_bytes());info.update(CFBundleIdentifier='dev.awiline.app',LSMinimumSystemVersion='26.0',AwilineStandalone=True)
        info.pop('AwilineRepositoryRoot',None);(contents/'Info.plist').write_bytes(plistlib.dumps(info))
        rosetta=contents/'Helpers/RosettaCheck.app/Contents';(rosetta/'MacOS').mkdir(parents=True)
        shutil.copy2(args.rosetta_executable,rosetta/'MacOS/RosettaCheck');(rosetta/'MacOS/RosettaCheck').chmod(0o755)
        (rosetta/'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier':'dev.awiline.rosetta-check','CFBundleExecutable':'RosettaCheck',
            'CFBundleName':'Awiline Rosetta Check','CFBundlePackageType':'APPL','CFBundleVersion':'1','LSMinimumSystemVersion':'26.0','LSUIElement':True}))
        frameworks=framework_envelopes(contents,temporary)
        audit_symlinks(contents);removed_rpaths=normalize_native_rpaths(contents);audit=audit_native(contents)
        signer='-' if args.local_validation else args.signing_identity
        if not signer or signer=='-' and not args.local_validation:raise ValueError('Explicit signing identity or --local-validation required')
        for binary in sorted(macho_files(contents),key=lambda path:len(path.parts),reverse=True):
            if binary==contents/'MacOS/Awiline':continue
            run(['/usr/bin/codesign','--force','--sign',signer,binary])
        for framework in frameworks:run(['/usr/bin/codesign','--force','--sign',signer,framework])
        run(['/usr/bin/codesign','--force','--sign',signer,rosetta.parent])
        graphics_path=contents/'Resources/graphics/graphics-provider.json'
        provider=json.loads(graphics_path.read_text())
        shutil.copy2(graphics_path,contents/'Resources/sources/graphics-provider-source.json')
        architectures=run(['/usr/bin/lipo','-archs',contents/'Resources/graphics'/provider['moltenvk_path']]).split()
        if set(architectures)!={'arm64','x86_64'}:raise ValueError('MoltenVK must contain arm64 and x86_64 slices')
        provider.pop('acquisition',None)
        provider['host_architectures']=sorted(architectures)
        provider['moltenvk_sha256']=digest(contents/'Resources/graphics'/provider['moltenvk_path'])
        for item in provider['dxvk_files']:item['sha256']=digest(contents/'Resources/graphics'/item['path'])
        graphics_path.write_text(json.dumps(provider,indent=2)+'\n')
        provenance=json.loads((contents/'Resources/sources/runtime-provenance.json').read_text())
        # Add loader and complete architecture bridge identities, not merely source receipts.
        for name,paths in {'vulkan':['Frameworks/Wine/lib/libMoltenVK.dylib']+
            ['Frameworks/Wine/lib/wine/'+arch+'/winevulkan.dll' for arch in ('x86_64-windows','i386-windows')],
            'wow64':['Frameworks/Wine/lib/wine/x86_64-windows/'+name for name in ('wow64.dll','wow64cpu.dll','wow64win.dll')]+
            ['Frameworks/Wine/lib/wine/i386-windows/'+name for name in ('ntdll.dll','kernel32.dll','kernelbase.dll')]}.items():
            provenance['capability_source_receipts'][name]['files'].extend({'path':path} for path in paths)
        critical=[str(path.relative_to(contents)) for path in macho_files(contents) if path!=contents/'MacOS/Awiline']
        critical += [str(path.relative_to(contents)) for root in ('Resources/app','Resources/support','Resources/graphics','Resources/licenses','Resources/sources') for path in (contents/root).rglob('*') if path.is_file() and not path.is_symlink()]
        critical.extend(['Resources/python-dependencies.json','Info.plist']+[str((framework/'Resources/Info.plist').relative_to(contents)) for framework in frameworks])
        manifest=make_manifest(contents,provenance,critical)
        (contents/'Resources/runtime-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        (contents/'Resources/bundle-validation.json').write_text(json.dumps({'local_validation':bool(args.local_validation),'notarized':False,
            'native_closure':audit,'removed_external_build_rpaths':removed_rpaths,'runtime_behavior_verified':False},indent=2)+'\n')
        run(['/usr/bin/codesign','--force','--sign',signer,staged])
        run(['/usr/bin/codesign','--verify','--deep','--strict',staged])
        audit_symlinks(contents)
        # Full inventory is external to avoid signature and self-hash cycles.
        inventory=[{'path':str(path.relative_to(contents)),'sha256':digest(path)} for path in contents.rglob('*') if path.is_file() and not path.is_symlink()]
        staged.rename(app)
        app.with_suffix('.inventory.json').write_text(json.dumps({'schema_version':1,'files':inventory},indent=2)+'\n')
        app.with_suffix('.build-report.json').write_text(json.dumps({'commands':BUILD_COMMANDS,'warnings':BUILD_WARNINGS,'removed_external_build_rpaths':removed_rpaths},indent=2)+'\n')
        print(json.dumps({'app':str(app),'local_validation':bool(args.local_validation),'notarized':False,'native_files':len(audit),'inventory_files':len(inventory),'warning_count':len(BUILD_WARNINGS),'build_report':str(app.with_suffix('.build-report.json'))}))
    finally:shutil.rmtree(temporary)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('dependencies','app','native-helper','gui','window-probe','capture-helper','rosetta-executable'):parser.add_argument('--'+name,required=True)
    parser.add_argument('--steam-wrapper-compiler-version')
    parser.add_argument('--steam-wrapper-target')
    parser.add_argument('--steam-wrapper',help='Rebuilt Awiline-owned Windows CEF wrapper')
    parser.add_argument('--input-cache',help='Verified upstream Python archive/wheel cache; default sibling downloads directory')
    signing=parser.add_mutually_exclusive_group(required=True);signing.add_argument('--local-validation',action='store_true');signing.add_argument('--signing-identity')
    args=parser.parse_args()
    try:assemble(args)
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        parser.exit(1,'Standalone bundle failed: '+str(error)+'\n'+getattr(error,'stderr',''))

if __name__=='__main__':main()
