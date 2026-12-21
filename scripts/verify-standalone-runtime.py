#!/usr/bin/env python3
"""Developer smoke test; requires a relocated app and a fresh disposable data root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


def inventory(app):
    result = {}
    for path in app.rglob('*'):
        if path.is_symlink():
            result[str(path.relative_to(app))] = {'link':os.readlink(path)}
        elif path.is_file():
            with path.open('rb') as stream:
                digest = hashlib.sha256()
                for chunk in iter(lambda: stream.read(1024*1024), b''): digest.update(chunk)
            result[str(path.relative_to(app))] = digest.hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('app', 'data-root', 'pe-x64', 'pe-x86', 'report'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--deny-source', type=Path, action='append', default=[])
    args = parser.parse_args()
    app = args.app.resolve(); data = args.data_root.resolve(); report = args.report.resolve()
    if data.exists(): parser.error('Use a new, disposable data root')
    if data.is_relative_to(app): parser.error('Data root must be outside app')
    contents = app/'Contents'
    before = inventory(app)
    profile = report.with_suffix('.sb')
    profile.parent.mkdir(parents=True, exist_ok=True)
    denied = args.deny_source + [Path('/opt/homebrew'), Path('/Library/Developer'), Path('/Applications/Xcode.app')]
    profile.write_text('(version 1)\n(allow default)\n' + ''.join(
        '(deny file-read* (subpath '+json.dumps(str(path.resolve()))+'))\n' for path in denied) + ''.join(
        '(deny process-exec (literal '+json.dumps(path)+'))\n' for path in
        ('/usr/bin/python3','/usr/bin/swift','/usr/bin/swiftc','/usr/bin/otool','/usr/bin/lipo','/usr/bin/xcrun','/usr/bin/clang','/usr/bin/make')))
    environment = {key:value for key,value in os.environ.items()
                   if not key.startswith(('PYTHON','DYLD','WINE','AWILINE'))}
    environment.update(PATH='/usr/bin:/bin:/usr/sbin:/sbin', AWILINE_DATA_ROOT=str(data))
    records = []

    def run(command, timeout=180, expect_success=True):
        command = ['/usr/bin/sandbox-exec','-f',str(profile)] + [str(value) for value in command]
        result = subprocess.run(command, cwd=app.parent, env=environment, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=timeout)
        records.append({'command':command,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
        if (result.returncode == 0) != expect_success:
            raise RuntimeError('Unexpected smoke result: '+str(command))
        return result

    python = contents/'Frameworks/Python/bin/python3'
    service = contents/'Resources/app/scripts/awiline-library.py'
    status = 'failed'
    try:
        run(['/usr/bin/python3','--version'], expect_success=False)
        for source in args.deny_source:
            run(['/bin/cat',source/'CMakeLists.txt'], expect_success=False)
        run([python,'-I','-B','-c','import sys,PIL,numpy;from PIL import ImageCms; print(sys.version); print(PIL.__version__,numpy.__version__)'])
        run([contents/'Helpers/awiline','--version'])
        run([python,'-I','-B',service,'--repository-root',data,'runtime-check'])
        graphics='import sys;sys.path.insert(0,sys.argv[1]);from doctor.graphics_provider import load;p=load(sys.argv[2]);print(p["provider_id"],p["moltenvk_version"])'
        run([python,'-I','-B','-c',graphics,contents/'Resources/app',contents/'Resources/graphics/graphics-provider.json'])
        run([python,'-I','-B',service,'--repository-root',data,'snapshot'])
        code = 'import sys;sys.path.insert(0,sys.argv[1]);from launcher.setup import bootstrap;s=bootstrap(sys.argv[2]);print(s.prefix)'
        run([python,'-I','-B','-c',code,contents/'Resources/app',data])
        # Use the product's controlled environment and exact receipted prefix.
        code = ('import sys,subprocess;sys.path.insert(0,sys.argv[1]);'
                'from launcher.setup import bootstrap;s=bootstrap(sys.argv[2]);'
                'raise SystemExit(subprocess.call([str(s.runtime/"wine"),sys.argv[3]],env=s.environment(),cwd=s.prefix/"drive_c"))')
        run([python,'-I','-B','-c',code,contents/'Resources/app',data,'--version'])
        for executable, architecture in ((args.pe_x64.resolve(),'x86_64 / PE32+'), (args.pe_x86.resolve(),'i386 / PE32')):
            # Fresh managed prefixes intentionally have no host-wide Z: mapping.
            destination=data/'state/steam/prefix/drive_c/awiline-smoke'/executable.name
            destination.parent.mkdir(exist_ok=True)
            shutil.copy2(executable,destination)
            result=run([python,'-I','-B','-c',code,contents/'Resources/app',data,'C:\\awiline-smoke\\'+executable.name])
            if 'Hello from Awiline Windows PE!' not in result.stdout or architecture not in result.stdout:
                raise RuntimeError('PE fixture output was not observed: '+architecture)
        status = 'passed'
    finally:
        unchanged = before == inventory(app)
        if not unchanged:status='failed'
        report.write_text(json.dumps({'status':status,'bundle_unchanged':unchanged,'app':str(app),
            'data_root':str(data),'commands':records,'physical_clean_mac':False},indent=2)+'\n')
        if not unchanged: raise RuntimeError('Bundle contents changed during runtime smoke')
    print(str(report))


if __name__ == '__main__': main()
