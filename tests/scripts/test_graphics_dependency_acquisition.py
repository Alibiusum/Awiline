"""The graphics provider obtains pinned payloads without development resources."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from doctor import graphics_provider


def digest(data):
    return hashlib.sha256(data).hexdigest()


class GraphicsAcquisitionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / 'shared-cache'
        self.library = b'patched universal MoltenVK fixture'
        self.dlls = {(arch, name): (arch + name).encode()
                     for arch in ('x64', 'x86') for name in ('d3d11.dll', 'd3d10core.dll')}
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode='w:gz') as tar:
            for (arch, name), payload in self.dlls.items():
                info = tarfile.TarInfo('release/' + arch + '/' + name)
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
        self.archive = archive.getvalue()
        self.manifest = {
            'schema_version': 1, 'provider_id': graphics_provider.PROVIDER_ID,
            'dxvk_version': '1.10.3-20230507-async',
            'dxvk_source': 'https://github.com/Gcenx/DXVK-macOS/releases/tag/v1.10.3-20230507-repack',
            'dxvk_license': 'zlib/libpng',
            'dxvk_license_source': 'https://github.com/doitsujin/dxvk/blob/v1.10.3/LICENSE',
            'moltenvk_version': '1.4.2',
            'moltenvk_source': 'https://github.com/KhronosGroup/MoltenVK/tree/v1.4.2',
            'moltenvk_license': 'Apache-2.0',
            'moltenvk_license_source': 'https://github.com/KhronosGroup/MoltenVK/blob/v1.4.2/LICENSE',
            'moltenvk_path': 'moltenvk/libMoltenVK.dylib',
            'moltenvk_sha256': digest(self.library),
            'host_architectures': ['x86_64', 'arm64'],
            'dxvk_files': [{'path': 'release/' + arch + '/' + name, 'name': name,
                            'architecture': arch, 'sha256': digest(payload)}
                           for (arch, name), payload in self.dlls.items()],
            'dll_overrides': 'd3d11=n;d3d10core=n',
            'acquisition': {
                'dxvk_url': 'https://example.invalid/dxvk.tar.gz',
                'dxvk_archive_sha256': digest(self.archive),
                'moltenvk_url': 'https://example.invalid/libMoltenVK.dylib',
                'patch_source': 'https://github.com/Alibiusum/Awiline/blob/main/.github/workflows/build-moltenvk-ue4.yml',
            },
        }
        self.path = self.root / 'graphics-provider.json'
        self.path.write_text(json.dumps(self.manifest))

    def fetch(self, url, **kwargs):
        if url == self.manifest['acquisition']['dxvk_url']:
            return io.BytesIO(self.archive)
        if url == self.manifest['acquisition']['moltenvk_url']:
            return io.BytesIO(self.library)
        raise AssertionError('unexpected URL: ' + url)

    def test_clean_acquisition_is_shared_and_survives_restart_offline(self):
        with patch('doctor.graphics_provider.binary_architectures', return_value={'x86_64', 'arm64'}), \
                patch('doctor.graphics_dependencies.urlopen', side_effect=self.fetch) as download:
            first = graphics_provider.load(self.path, cache_root=self.cache)
            self.assertEqual(download.call_count, 2)
            self.assertTrue(Path(first['moltenvk_path']).is_file())
            self.assertEqual(Path(first['moltenvk_path']).read_bytes(), self.library)
        with patch('doctor.graphics_provider.binary_architectures', return_value={'x86_64', 'arm64'}), \
                patch('doctor.graphics_dependencies.urlopen', side_effect=OSError('offline')):
            second = graphics_provider.load(self.path, cache_root=self.cache)
        self.assertEqual(second['moltenvk_path'], first['moltenvk_path'])
        self.assertTrue(second['validated'])
        self.assertFalse((self.root / '.awiline-dev').exists())

    def test_corrupt_download_never_publishes_cache(self):
        def corrupt(url, **kwargs):
            return io.BytesIO(b'corrupt' if url.endswith('dxvk.tar.gz') else self.library)
        with patch('doctor.graphics_dependencies.urlopen', side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                graphics_provider.load(self.path, cache_root=self.cache)
        self.assertFalse(any(self.cache.rglob('libMoltenVK.dylib')))
        with patch('doctor.graphics_provider.binary_architectures', return_value={'x86_64', 'arm64'}), \
                patch('doctor.graphics_dependencies.urlopen', side_effect=self.fetch):
            self.assertTrue(graphics_provider.load(self.path, cache_root=self.cache)['validated'])

    def test_failed_stream_leaves_no_published_or_partial_cache(self):
        class Interrupted(io.BytesIO):
            def read(self, size=-1):
                if self.tell() == 0:
                    return super().read(4)
                raise OSError('connection interrupted')
        with patch('doctor.graphics_dependencies.urlopen', return_value=Interrupted(self.archive)):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                graphics_provider.load(self.path, cache_root=self.cache)
        self.assertFalse(any(p.is_dir() for p in self.cache.iterdir()))
        with patch('doctor.graphics_provider.binary_architectures', return_value={'x86_64', 'arm64'}), \
                patch('doctor.graphics_dependencies.urlopen', side_effect=self.fetch):
            self.assertTrue(graphics_provider.load(self.path, cache_root=self.cache)['validated'])

    def test_cache_entry_is_published_after_both_artifacts_validate(self):
        def fetch(url, **kwargs):
            self.assertFalse(any(p.is_dir() and p.name.startswith('graphics-')
                                 for p in self.cache.iterdir()))
            return self.fetch(url, **kwargs)
        with patch('doctor.graphics_provider.binary_architectures', return_value={'x86_64', 'arm64'}), \
                patch('doctor.graphics_dependencies.urlopen', side_effect=fetch):
            provider = graphics_provider.load(self.path, cache_root=self.cache)
        self.assertTrue(provider['validated'])
        self.assertEqual(len([p for p in self.cache.iterdir() if p.is_dir()]), 1)

    def test_corrupt_cached_file_is_rejected_offline(self):
        with patch('doctor.graphics_provider.binary_architectures', return_value={'x86_64', 'arm64'}), \
                patch('doctor.graphics_dependencies.urlopen', side_effect=self.fetch):
            provider = graphics_provider.load(self.path, cache_root=self.cache)
        Path(provider['moltenvk_path']).write_bytes(b'corrupt cache')
        with patch('doctor.graphics_dependencies.urlopen', side_effect=OSError('offline')):
            with self.assertRaises((OSError, ValueError)):
                graphics_provider.load(self.path, cache_root=self.cache)


if __name__ == '__main__':
    unittest.main()
