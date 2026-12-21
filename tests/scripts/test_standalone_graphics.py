import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from doctor import graphics_provider

class PackagedGraphicsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.contents=self.root/'Awiline.app/Contents'
        anchor=self.contents/'Resources/app/launcher/layout.py';anchor.parent.mkdir(parents=True);anchor.touch()
        (self.contents/'Resources/standalone-layout').write_bytes(b'awiline-standalone-v1\n')
        self.patch=patch('launcher.layout.__file__',str(anchor));self.patch.start();self.addCleanup(self.patch.stop)
        self.graphics=self.contents/'Resources/graphics';self.graphics.mkdir()
        self.receipt=self.graphics/'graphics-provider.json'
        source=Path(__file__).resolve().parents[2]/'doctor/graphics-provider.json'
        self.provider=json.loads(source.read_text());self.provider.pop('acquisition')
        self.entries=[]
        for item in self.provider['dxvk_files']:
            payload=self.graphics/item['path'];payload.parent.mkdir(parents=True,exist_ok=True);payload.write_bytes(item['path'].encode())
            item['sha256']=hashlib.sha256(payload.read_bytes()).hexdigest();self.add(payload)
        moltenvk=self.graphics/self.provider['moltenvk_path'];moltenvk.parent.mkdir(parents=True);moltenvk.write_bytes(b'final signed fixture')
        self.provider['moltenvk_sha256']=hashlib.sha256(moltenvk.read_bytes()).hexdigest();self.add(moltenvk)
        self.receipt.write_text(json.dumps(self.provider));self.add(self.receipt)
        self.manifest={'schema_version':1,'runtime_id':'wine-11.0-rosetta','versions':{'Wine':'11.0'},'files':self.entries,
                       'capabilities':{name:{'verified':True,'provenance':'fixture','files':[self.entries[0]]} for name in ('steam_crypto','coreaudio','mouse_in_pointer','vulkan','wow64')}}
        self.save()
    def add(self,path):self.entries.append({'path':str(path.relative_to(self.contents)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    def save(self):(self.contents/'Resources/runtime-manifest.json').write_text(json.dumps(self.manifest))
    def test_packaged_provider_uses_final_attestation_without_acquisition_or_lipo(self):
        with patch.object(graphics_provider.graphics_dependencies,'acquire',side_effect=AssertionError('no downloads')),patch.object(graphics_provider,'binary_architectures',side_effect=AssertionError('no end-user lipo')):
            provider=graphics_provider.load(self.root/'unused-development-provider.json')
        self.assertTrue(provider['validated'])
        self.assertEqual(provider['manifest_path'],str(self.receipt))
        self.assertEqual(provider['moltenvk_sha256'],self.provider['moltenvk_sha256'])
        self.assertIsNone(provider['cache_root'])
    def test_packaged_receipt_and_payload_must_appear_in_final_manifest(self):
        self.manifest['files']=self.entries[:-1];self.save()
        with self.assertRaises(ValueError):graphics_provider.load(self.receipt)
    def test_packaged_receipt_cannot_escape_resources_or_request_acquisition(self):
        for update in ({'moltenvk_path':'../../../outside.dylib'},{'acquisition':{'unexpected':'download'}}):
            self.provider.update(update);self.receipt.write_text(json.dumps(self.provider))
            self.entries[-1]['sha256']=hashlib.sha256(self.receipt.read_bytes()).hexdigest();self.save()
            with self.assertRaises(ValueError):graphics_provider.load(self.receipt)

    def test_packaged_install_compares_installed_wine_builtins_in_owned_retry(self):
        runtime=self.contents/'Frameworks/Wine';runtime.mkdir(parents=True)
        wine=runtime/'wine';wine.write_bytes(b'fixture Wine');self.add(wine)
        retry=self.root/'run/retry-0';prefix=retry/'prefix';seed=self.root/'run/seed/prefix';seed.mkdir(parents=True)
        exe=prefix/'drive_c/app/game.exe';exe.parent.mkdir(parents=True);exe.write_bytes(b'MZ')
        for windows,architecture in [('system32','x86_64-windows'),('syswow64','i386-windows')]:
            for name in ('d3d11.dll','d3d10core.dll'):
                builtin=runtime/'lib/wine'/architecture/name;builtin.parent.mkdir(parents=True,exist_ok=True);builtin.write_bytes(('Wine '+architecture+name).encode());self.add(builtin)
                target=prefix/'drive_c/windows'/windows/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(builtin.read_bytes())
        self.save()
        with patch.object(graphics_provider,'binary_architectures',side_effect=AssertionError('no end-user lipo')):
            provider=graphics_provider.load(self.receipt);provider['guest_architecture']='x64'
            env,receipt=graphics_provider.install(provider,prefix,exe,retry,baseline_wine_path=wine)
        self.assertEqual(len(receipt['dxvk_files']),4)
        self.assertEqual((prefix/'drive_c/windows/system32/d3d11.dll').read_bytes(),(self.graphics/self.provider['dxvk_files'][0]['path']).read_bytes())
        self.assertFalse((seed/'awiline-support').exists())
        self.assertEqual(env['WINEDLLOVERRIDES'],'d3d11=n;d3d10core=n')

if __name__=='__main__':unittest.main()
