"""Read-only Steam identity discovery against synthetic local libraries."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher import steam_discovery


def quoted(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"') + '"'


class SteamDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.library = self.root / 'Library'
        self.common = self.library / 'steamapps/common'
        self.common.mkdir(parents=True)

    def game(self, name='Example Game', relative='Binaries/Win64/Game.exe'):
        executable = self.common / name / relative
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_bytes(b'MZ synthetic')
        return executable

    def manifest(self, appid=123456, name='Example Game', body=None, filename=None):
        path = self.library / 'steamapps' / (filename or ('appmanifest_%s.acf' % appid))
        path.write_text(body if body is not None else
                        '"AppState" { "appid" %s "installdir" %s }' %
                        (quoted(appid), quoted(name)))
        return path

    def discover(self, executable, roots=None):
        return steam_discovery.discover_steam_game(
            executable, [self.library] if roots is None else roots)

    def test_nested_executable_has_manifest_identity(self):
        exe = self.game()
        manifest = self.manifest()
        self.assertEqual(self.discover(exe), {
            'status': 'steam', 'appid': 123456,
            'install_dir': str(self.common / 'Example Game'),
            'library_root': str(self.library), 'manifest': str(manifest),
            'source_executable': str(exe)})

    def test_unrelated_executable_is_non_steam(self):
        exe = self.root / 'standalone/Game.exe'
        exe.parent.mkdir()
        exe.write_bytes(b'MZ synthetic')
        self.assertEqual(self.discover(exe)['status'], 'non_steam')

    def test_nested_steam_api_is_unresolved_without_appid(self):
        exe = self.root / 'standalone/Game.exe'
        exe.parent.mkdir()
        exe.write_bytes(b'MZ synthetic')
        dll = exe.parent / 'Plugins/x86_64/steam_api64.dll'
        dll.parent.mkdir(parents=True)
        dll.write_bytes(b'not a credential')
        (exe.parent / 'steam_appid.txt').write_text('123456')
        result = self.discover(exe)
        self.assertEqual(result['status'], 'unresolved')
        self.assertNotIn('appid', result)

    def test_library_game_without_manifest_is_unresolved(self):
        self.assertEqual(self.discover(self.game())['status'], 'unresolved')

    def test_invalid_or_mismatched_manifest_cannot_supply_identity(self):
        exe = self.game()
        bodies = [
            '"AppState" { "appid" "654321" "installdir" "Example Game" }',
            '"AppState" { "appid" "123456" "installdir" "Other Game" }',
            '"AppState" { "appid" "123456" "installdir" "../Example Game" }',
            '"AppState" { "appid" "123456" "installdir" "/Example Game" }',
            '"AppState" { "appid" "123456" "installdir" "Example Game"',
            '"AppState" { "appid" "123456" "appid" "123456" "installdir" "Example Game" }',
            '"AppState" { "appid" "0" "installdir" "Example Game" }',
            '"AppState" { "appid" "123456" "installdir" "Example Game" } trailing',
            '"AppState" { "appid" "123456" "installdir" "Example Game" }\0',
        ]
        for body in bodies:
            with self.subTest(body=body):
                self.manifest(body=body)
                result = self.discover(exe)
                self.assertEqual(result['status'], 'unresolved')
                self.assertNotIn('appid', result)

    def test_vdf_comments_nested_objects_and_escaped_quotes(self):
        name = 'Game "Edition"'
        exe = self.game(name)
        self.manifest(name=name, body='// comment\n"AppState" {\n'
                      '"appid" "123456" // ignored\n"installdir" ' + quoted(name) +
                      '\n"Nested" { "value" "back\\\\slash" } }')
        self.assertEqual(self.discover(exe)['appid'], 123456)

    def test_default_libraryfolders_discovers_alternate_root(self):
        home = self.root / 'home'
        steam = home / 'Library/Application Support/Steam'
        (steam / 'steamapps').mkdir(parents=True)
        (steam / 'steamapps/libraryfolders.vdf').write_text(
            '"libraryfolders" { "0" { "path" ' + quoted(steam) +
            ' "apps" { "111" "1" } } "1" { "path" ' + quoted(self.library) + ' } }')
        exe = self.game()
        self.manifest()
        with patch.object(Path, 'home', return_value=home):
            result = steam_discovery.discover_steam_game(exe)
        self.assertEqual(result['library_root'], str(self.library))

    def test_legacy_libraryfolders_and_native_root_are_supported(self):
        home = self.root / 'home'
        steam = home / 'Library/Application Support/Steam'
        (steam / 'steamapps').mkdir(parents=True)
        (steam / 'steamapps/libraryfolders.vdf').write_text(
            '"LibraryFolders" { "TimeNextStatsReport" "0" "1" ' + quoted(self.library) + ' }')
        exe = self.game()
        self.manifest()
        with patch.object(Path, 'home', return_value=home):
            self.assertEqual(steam_discovery.discover_steam_game(exe)['status'], 'steam')
        native_exe = steam / 'steamapps/common/Native/Game.exe'
        native_exe.parent.mkdir(parents=True)
        native_exe.write_bytes(b'MZ synthetic')
        (steam / 'steamapps/appmanifest_54321.acf').write_text(
            '"AppState" { "appid" "54321" "installdir" "Native" }')
        with patch.object(Path, 'home', return_value=home):
            self.assertEqual(steam_discovery.discover_steam_game(native_exe)['appid'], 54321)

    def test_explicit_empty_roots_do_not_consult_default_library(self):
        exe = self.game()
        self.manifest()
        self.assertEqual(self.discover(exe, [])['status'], 'non_steam')

    def test_duplicate_roots_are_deduplicated(self):
        exe = self.game()
        self.manifest()
        self.assertEqual(self.discover(exe, [self.library, self.library])['status'], 'steam')

    def test_multiple_matching_manifests_are_unresolved(self):
        exe = self.game()
        self.manifest()
        self.manifest(appid=654321)
        self.assertEqual(self.discover(exe)['status'], 'unresolved')

    def test_path_component_boundaries_prevent_prefix_matches(self):
        self.game()
        self.manifest()
        exe = self.game('Example Game Extra')
        self.assertEqual(self.discover(exe)['status'], 'unresolved')
        other = self.library / 'steamapps/common_extra/Example Game/Game.exe'
        other.parent.mkdir(parents=True)
        other.write_bytes(b'MZ synthetic')
        self.assertEqual(self.discover(other)['status'], 'non_steam')

    def test_symlink_game_escape_is_not_steam(self):
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'Game.exe').write_bytes(b'MZ synthetic')
        (self.common / 'Example Game').symlink_to(outside, target_is_directory=True)
        self.manifest()
        self.assertNotEqual(self.discover(self.common / 'Example Game/Game.exe')['status'], 'steam')

    def test_symlink_executable_escape_is_not_steam(self):
        exe = self.game()
        self.manifest()
        outside = self.root / 'Outside.exe'
        outside.write_bytes(b'MZ synthetic')
        exe.unlink()
        exe.symlink_to(outside)
        self.assertNotEqual(self.discover(exe)['status'], 'steam')

    def test_manifest_symlink_is_never_read(self):
        exe = self.game()
        manifest = self.manifest()
        saved = self.root / 'untrusted.acf'
        manifest.rename(saved)
        manifest.symlink_to(saved)
        self.assertEqual(self.discover(exe)['status'], 'unresolved')

    def test_missing_executable_is_not_steam(self):
        exe = self.game()
        self.manifest()
        exe.unlink()
        self.assertNotEqual(self.discover(exe)['status'], 'steam')

    def test_oversized_and_deep_metadata_fail_safe(self):
        exe = self.game()
        self.manifest(body=' ' * 1_048_577)
        self.assertEqual(self.discover(exe)['status'], 'unresolved')
        self.manifest(body='"x" {' * 100 + '"key" "value"' + '}' * 100)
        self.assertEqual(self.discover(exe)['status'], 'unresolved')

    def test_aggregate_metadata_limit_cannot_hide_ambiguous_match(self):
        exe = self.game()
        first = self.manifest()
        second = self.manifest(appid=654321)
        limit = first.stat().st_size + second.stat().st_size - 1
        with patch.object(steam_discovery, '_MAX_TOTAL_BYTES', limit):
            self.assertEqual(self.discover(exe)['status'], 'unresolved')

    def test_common_directory_symlink_cannot_supply_identity(self):
        exe = self.game()
        self.manifest()
        outside = self.root / 'outside-common'
        self.common.rename(outside)
        self.common.symlink_to(outside, target_is_directory=True)
        self.assertNotEqual(self.discover(exe)['status'], 'steam')

    def test_libraryfolder_symlink_cannot_add_alternate_root(self):
        home = self.root / 'home'
        steam = home / 'Library/Application Support/Steam'
        (steam / 'steamapps').mkdir(parents=True)
        external = self.root / 'external-libraryfolders.vdf'
        external.write_text('"libraryfolders" { "1" { "path" ' +
                            quoted(self.library) + ' } }')
        (steam / 'steamapps/libraryfolders.vdf').symlink_to(external)
        exe = self.game()
        self.manifest()
        with patch.object(Path, 'home', return_value=home):
            self.assertEqual(steam_discovery.discover_steam_game(exe)['status'], 'non_steam')

    def test_secondary_scan_does_not_follow_symlinks(self):
        exe = self.root / 'standalone/Game.exe'
        exe.parent.mkdir()
        exe.write_bytes(b'MZ synthetic')
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'steam_api.dll').write_bytes(b'dll')
        (exe.parent / 'Plugins').symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.discover(exe)['status'], 'non_steam')

    def test_secondary_scan_entry_limit_preserves_uncertainty(self):
        exe = self.root / 'standalone/Game.exe'
        exe.parent.mkdir()
        exe.write_bytes(b'MZ synthetic')
        (exe.parent / 'steam_api64.dll').write_bytes(b'dll')
        with patch.object(steam_discovery, '_MAX_ENTRIES', 0):
            result = self.discover(exe)
        self.assertEqual(result['status'], 'unresolved')
        self.assertNotIn('appid', result)

    def test_secondary_scan_depth_limit_preserves_uncertainty(self):
        exe = self.root / 'standalone/Game.exe'
        exe.parent.mkdir()
        exe.write_bytes(b'MZ synthetic')
        nested = exe.parent.joinpath(*('level-%d' % index for index in range(9)))
        nested.mkdir(parents=True)
        (nested / 'steam_api.dll').write_bytes(b'dll')
        self.assertEqual(self.discover(exe)['status'], 'unresolved')

    def test_unreadable_secondary_scan_preserves_uncertainty(self):
        exe = self.root / 'standalone/Game.exe'
        exe.parent.mkdir()
        exe.write_bytes(b'MZ synthetic')
        with patch.object(steam_discovery.os, 'scandir', side_effect=PermissionError('unreadable')):
            self.assertEqual(self.discover(exe)['status'], 'unresolved')

    def test_looped_default_native_root_is_unresolved(self):
        home = self.root / 'home'
        steam = home / 'Library/Application Support/Steam'
        steam.parent.mkdir(parents=True)
        steam.symlink_to(steam)
        exe = self.root / 'Standalone.exe'
        exe.write_bytes(b'MZ synthetic')
        with patch.object(Path, 'home', return_value=home):
            self.assertEqual(steam_discovery.discover_steam_game(exe)['status'], 'unresolved')


if __name__ == '__main__':
    unittest.main()
