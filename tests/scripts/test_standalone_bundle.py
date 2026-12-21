import importlib.util
from pathlib import Path
import tempfile
import json
import plistlib
import unittest
from unittest.mock import patch

SPEC=importlib.util.spec_from_file_location('standalone_bundle',Path(__file__).parents[2]/'scripts/standalone_bundle.py')
bundle=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bundle)

class BundleTests(unittest.TestCase):
    def test_payload_symlink_cannot_escape_to_other_payload(self):
        with tempfile.TemporaryDirectory() as temporary:
            contents=Path(temporary)/'Contents'
            wine=contents/'Frameworks/Wine';python=contents/'Frameworks/Python'
            wine.mkdir(parents=True);python.mkdir()
            (python/'secret').write_text('x')
            (wine/'escape').symlink_to('../Python/secret')
            with self.assertRaises(ValueError):bundle.audit_symlinks(contents)
    def test_internal_relative_symlink_is_allowed(self):
        with tempfile.TemporaryDirectory() as temporary:
            contents=Path(temporary)/'Contents';wine=contents/'Frameworks/Wine'
            wine.mkdir(parents=True);(wine/'target').write_text('x');(wine/'alias').symlink_to('target')
            bundle.audit_symlinks(contents)
    def test_otool_fat_headers_are_not_dependencies(self):
        text='/tmp/lib (architecture arm64):\n\t@rpath/lib.dylib (compatibility version 1.0.0, current version 1.0.0)\n/tmp/lib (architecture x86_64):\n\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0, current version 1.0.0)\n'
        self.assertEqual(bundle.parse_dependencies(text),['@rpath/lib.dylib','/usr/lib/libSystem.B.dylib'])
    def test_developer_absolute_dependency_rejected(self):
        with self.assertRaises(ValueError):bundle.check_load_path('/opt/homebrew/lib/libx.dylib')
        bundle.check_load_path('/usr/lib/libSystem.B.dylib')
        bundle.check_load_path('@loader_path/../lib/x.dylib')
    def test_only_external_absolute_build_rpaths_are_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            contents=Path(temporary);binary=contents/'lib.dylib'
            binary.write_bytes(bytes.fromhex('cffaedfe'))
            commands=[]
            def fake_run(args):
                commands.append(args)
                return 'cmd LC_RPATH\n    path /Users/builder/temp/lib (offset 12)\ncmd LC_RPATH\n    path @loader_path/../lib (offset 12)\n' if '-l' in args else ''
            with patch.object(bundle,'run',side_effect=fake_run):
                removed=bundle.normalize_native_rpaths(contents)
            self.assertEqual(removed,[{'path':'lib.dylib','rpath':'/Users/builder/temp/lib'}])
            self.assertEqual(len([command for command in commands if '-delete_rpath' in command]),1)

    def test_runtime_receipt_hash_is_checked_before_transforms(self):
        with tempfile.TemporaryDirectory() as temporary:
            contents=Path(temporary);(contents/'Resources/sources').mkdir(parents=True)
            (contents/'module.dll').write_text('tampered')
            groups={name:{'files':[{'path':'module.dll','staging_sha256':'0'*64}]} for name in bundle.CAPABILITIES}
            (contents/'Resources/sources/runtime-provenance.json').write_text(json.dumps({'capability_source_receipts':groups}))
            with self.assertRaisesRegex(ValueError,'Staged capability hash mismatch'):
                bundle.verify_stage(contents,contents/'cache')

    def test_wine_cannot_borrow_python_rpath(self):
        with tempfile.TemporaryDirectory() as temporary:
            contents=Path(temporary).resolve()
            python=contents/'Frameworks/Python/bin/python3'
            wine=contents/'Frameworks/Wine/bin/wine'
            library=contents/'Frameworks/Python/lib/libprivate.dylib'
            for binary in (python,wine,library):
                binary.parent.mkdir(parents=True,exist_ok=True);binary.write_bytes(bytes.fromhex('cffaedfe'))
            def fake_run(args):
                binary=Path(args[-1])
                if '-l' in args and binary==python:return 'cmd LC_RPATH\n    path @loader_path/../lib (offset 12)\n'
                if '-L' in args and binary==wine:return str(wine)+':\n\t@rpath/libprivate.dylib (compatibility version 1.0.0, current version 1.0.0)\n'
                return str(binary)+':\n'
            with patch.object(bundle,'run',side_effect=fake_run):
                with self.assertRaisesRegex(ValueError,'Unresolved bundled native dependency'):
                    bundle.audit_native(contents)

    def test_framework_alias_keeps_payload_boundary(self):
        with tempfile.TemporaryDirectory() as temporary:
            contents=Path(temporary).resolve();frameworks=contents/'Frameworks'
            wine=frameworks/'Wine.framework';python=frameworks/'Python.framework'
            wine.mkdir(parents=True);python.mkdir();(frameworks/'Wine').symlink_to('Wine.framework');(frameworks/'Python').symlink_to('Python.framework')
            (python/'secret').write_text('x');(wine/'escape').symlink_to('../Python.framework/secret')
            with self.assertRaises(ValueError):bundle.audit_symlinks(contents)

    def test_framework_marker_cannot_replace_wine_alias_on_case_insensitive_disk(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);contents=root/'Contents';(contents/'Resources/sources').mkdir(parents=True)
            for name in ('Wine','Python'):
                runtime=contents/'Frameworks'/name;(runtime/'bin').mkdir(parents=True)
                (runtime/'bin/wine').write_bytes(b'original-loader')
                (runtime/'wine').symlink_to('bin/wine')
            def fake_run(arguments):
                if '-o' in arguments:Path(arguments[arguments.index('-o')+1]).write_bytes(b'marker')
                return ''
            with patch.object(bundle,'run',side_effect=fake_run):frameworks=bundle.framework_envelopes(contents,root)
            for framework in frameworks:
                info=plistlib.loads((framework/'Resources/Info.plist').read_bytes())
                self.assertNotEqual(info['CFBundleExecutable'].casefold(),'wine')
                self.assertTrue((framework/'wine').is_symlink())
                self.assertEqual((framework/'wine').read_bytes(),b'original-loader')
                self.assertEqual((framework/info['CFBundleExecutable']).read_bytes(),b'marker')

    def test_capability_members_are_top_level_manifest_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            contents=Path(temporary)
            groups={name:{'files':[{'path':f'{name}.dll'}]} for name in bundle.CAPABILITIES}
            for name in groups:(contents/f'{name}.dll').write_text(name)
            manifest=bundle.make_manifest(contents,{'versions':{},'capability_source_receipts':groups},[])
            self.assertEqual(manifest['runtime_id'],'wine-11.0-rosetta')
            identities={(v['path'],v['sha256']) for v in manifest['files']}
            for group in manifest['capabilities'].values():
                self.assertTrue(group['verified'])
                self.assertTrue(group['provenance'])
                self.assertTrue(all((v['path'],v['sha256']) in identities for v in group['files']))

if __name__=='__main__':unittest.main()
