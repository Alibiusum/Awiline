"""Persistent graphics caches use only explicit temporary Wine prefixes."""
import copy
import hashlib
import os
from pathlib import Path, PureWindowsPath
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher.steam_environment import game_environment, make_launch_view


class GraphicsCacheTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.prefix = self.root / 'prefix'
        (self.prefix / 'drive_c').mkdir(parents=True)
        self.base = {'WINEPREFIX': str(self.prefix), 'WINEDLLOVERRIDES': 'mscoree,mshtml='}
        self.graphics = {'dll_overrides': 'd3d11=n', 'moltenvk_directory': '/unused/graphics',
                         'moltenvk_sha256': 'a' * 64,
                         'dlls': [{'name': 'd3d11.dll', 'sha256': 'b' * 64},
                                  {'name': 'dxgi.dll', 'sha256': 'c' * 64}]}

    def environment(self, appid=123, logs='run-a', graphics=None):
        return game_environment(self.base, appid, self.root / logs,
                                self.graphics if graphics is None else graphics)

    def host_cache(self, environment):
        path = PureWindowsPath(environment['DXVK_STATE_CACHE_PATH'])
        self.assertEqual(path.drive, 'C:')
        return self.prefix / 'drive_c' / Path(*path.parts[1:])

    def test_repeated_launches_reuse_cache_but_keep_distinct_logs(self):
        first = self.environment()
        second = self.environment(logs='run-b')
        self.assertEqual(first['DXVK_STATE_CACHE_PATH'], second['DXVK_STATE_CACHE_PATH'])
        self.assertNotEqual(first['DXVK_LOG_PATH'], second['DXVK_LOG_PATH'])
        cache = self.host_cache(first)
        self.assertTrue(cache.is_dir())
        self.assertEqual(cache.parent, self.prefix / 'drive_c/awiline-cache/dxvk/123')
        self.assertEqual(len(cache.name), 64)
        self.assertEqual(self.base, {'WINEPREFIX': str(self.prefix), 'WINEDLLOVERRIDES': 'mscoree,mshtml='})

    def test_games_and_both_graphics_components_have_separate_caches(self):
        original = self.environment()['DXVK_STATE_CACHE_PATH']
        changed_dll = copy.deepcopy(self.graphics)
        changed_dll['dlls'][0]['sha256'] = 'd' * 64
        changed_mvk = dict(self.graphics, moltenvk_sha256='e' * 64)
        paths = {original, self.environment(appid=456)['DXVK_STATE_CACHE_PATH'],
                 self.environment(graphics=changed_dll)['DXVK_STATE_CACHE_PATH'],
                 self.environment(graphics=changed_mvk)['DXVK_STATE_CACHE_PATH']}
        self.assertEqual(len(paths), 4)
        reordered = dict(self.graphics, dlls=list(reversed(self.graphics['dlls'])))
        self.assertEqual(original, self.environment(graphics=reordered)['DXVK_STATE_CACHE_PATH'])

    def test_reuse_does_not_rewrite_existing_cache_files(self):
        cache = self.host_cache(self.environment())
        stored = cache / 'Game.dxvk-cache'
        stored.write_bytes(b'previous recipes')
        os.utime(stored, ns=(1234567890000000000, 1234567890000000000))
        before = stored.stat()
        self.environment(logs='new-run')
        self.assertEqual(stored.read_bytes(), b'previous recipes')
        self.assertEqual(stored.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(sorted(p.name for p in cache.iterdir()), ['Game.dxvk-cache'])

    def test_symlink_at_each_cache_level_cannot_escape_prefix(self):
        outside = self.root / 'outside'
        outside.mkdir()
        for components in [('awiline-cache',), ('awiline-cache', 'dxvk'),
                           ('awiline-cache', 'dxvk', '123')]:
            with self.subTest(components=components):
                target = self.prefix / 'drive_c' / Path(*components)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(outside, target_is_directory=True)
                with self.assertRaises(ValueError):
                    self.environment()
                target.unlink()
                self.assertEqual(list(outside.iterdir()), [])

    def test_final_cache_directory_cannot_be_a_symlink(self):
        cache = self.host_cache(self.environment())
        cache.rmdir()
        outside = self.root / 'outside'
        outside.mkdir()
        cache.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.environment()
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_drive_and_prefix_are_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        drive = self.prefix / 'drive_c'
        drive.rmdir()
        drive.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.environment()
        drive.unlink()
        self.prefix.rmdir()
        self.prefix.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.environment()
        self.assertEqual(list(outside.iterdir()), [])

    def test_invalid_receipts_fail_before_creating_cache(self):
        for graphics in [dict(self.graphics, moltenvk_sha256='bad'),
                         dict(self.graphics, dlls=[]),
                         dict(self.graphics, dlls=[{'name': '../escape.dll', 'sha256': 'b' * 64}]),
                         dict(self.graphics, dlls=self.graphics['dlls'] * 2)]:
            with self.subTest(graphics=graphics):
                with self.assertRaises(ValueError):
                    self.environment(graphics=graphics)
                self.assertFalse((self.prefix / 'drive_c/awiline-cache').exists())

    def test_missing_explicit_prefix_preserves_legacy_callers_without_guessing(self):
        result = game_environment({'WINEDLLOVERRIDES': ''}, 123, self.root / 'logs', self.graphics)
        self.assertEqual(result['DXVK_STATE_CACHE_PATH'], str(self.root / 'logs'))
        self.assertFalse((self.prefix / 'drive_c/awiline-cache').exists())

    def test_relative_prefix_is_rejected_without_creating_it(self):
        with self.assertRaises(ValueError):
            game_environment(dict(self.base, WINEPREFIX='relative-prefix'), 123,
                             self.root / 'logs', self.graphics)

    def test_added_cache_hash_preserves_existing_launch_view_identity(self):
        source = self.root / 'source'
        source.mkdir()
        executable = source / 'Game.exe'
        executable.write_bytes(b'MZ')
        dll = self.root / 'd3d11.dll'
        dll.write_bytes(b'validated DLL')
        graphics = dict(self.graphics, dlls=[{'name': dll.name, 'path': str(dll),
                                            'sha256': hashlib.sha256(dll.read_bytes()).hexdigest()}])
        legacy = dict(graphics)
        del legacy['moltenvk_sha256']
        game_id = 'game-12345678-1234-1234-1234-123456789abc'
        view = make_launch_view(self.prefix, game_id, executable, legacy)
        marker = (view / '.awiline-view.json').read_bytes()
        self.assertEqual(make_launch_view(self.prefix, game_id, executable, graphics), view)
        self.assertEqual((view / '.awiline-view.json').read_bytes(), marker)


if __name__ == '__main__':
    unittest.main()
