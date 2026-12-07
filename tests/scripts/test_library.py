"""Library recovery uses synthetic metadata and never starts Wine."""
import json
import io
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher import library

ROOT = Path(__file__).resolve().parents[2]
A = 'game-11111111-1111-4111-8111-111111111111'
B = 'game-22222222-2222-4222-8222-222222222222'
FART = 'game-844a51f6-e428-4d52-b3f7-2eac980fb975'

class LibraryFixture:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.state = self.root / '.awiline-dev/state'
        self.prefix = self.state / 'steam/prefix'
        self.native = self.root / 'native-steam'

    def json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))
        return path

    def file(self, path, data='synthetic'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        return path

    def bottle(self, identity, source, *, repair=False, external=False):
        bottle = self.state / 'bottles' / identity
        self.json(bottle / 'product.json', {'source_executable':str(source),
                  'relative_executable':'drive_c/awiline-app/' + source.name, 'external':external})
        self.file(bottle / 'metadata.conf', 'runtime_id=wine-11.0-rosetta\n')
        self.file(bottle / 'state', 'ready\n')
        self.file(bottle / 'prefix/drive_c/awiline-app' / source.name)
        if repair:
            self.json(bottle / 'repair.json', {'selected':'managed:wine-mono-10.4.1',
                      'outcome':'PROGRESSED', 'timestamp':'2026-10-01T00:00:00Z', 'report':str(bottle / 'doctor/report.json')})
        return bottle

    def snapshot(self):
        with patch.object(library.SteamEnvironment, 'processes', return_value={}):
            return library.snapshot(self.root, native_steam_root=self.native)


class LibraryTests(LibraryFixture, unittest.TestCase):
    def test_repaired_routes_deduplicate_and_identity_does_not_depend_on_bottle(self):
        source = self.file(self.native / 'steamapps/common/Real Game/Game.exe')
        self.bottle(A, source)
        first = self.snapshot()['games'][0]
        self.bottle(B, source, repair=True)
        result = self.snapshot()
        self.assertEqual(len(result['games']), 1)
        game = result['games'][0]
        self.assertEqual(game['bottleID'], B)
        self.assertEqual(game['id'], first['id'])
        UUID(game['id'])
        self.assertEqual(game['executablePath'], str(source))
        self.assertEqual(game['launchKind'], 'product')
        self.assertTrue(game['available'])
        self.assertEqual(next(e for e in result['environments'] if e['id'] == B)['components'].get('Wine Mono'), '10.4.1')

    def test_external_original_route_wins_and_uses_its_existing_executable(self):
        source = self.file(self.native / 'steamapps/common/Racer/Game.exe')
        self.bottle(A, source, repair=True)
        bottle = self.bottle('racer-official', source, external=True)
        game = self.snapshot()['games'][0]
        self.assertEqual(game['bottleID'], 'racer-official')
        self.assertEqual(game['executablePath'], str(source))
        self.assertEqual(game['launchPath'], str(bottle / 'prefix/drive_c/awiline-app/Game.exe'))

    def test_missing_source_remains_unavailable_despite_old_prefix_copy(self):
        source = self.native / 'steamapps/common/Missing/Missing.exe'
        self.bottle(A, source, repair=True)
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob('*'))
        result = self.snapshot()
        self.assertFalse(result['games'][0]['available'])
        self.assertEqual(sorted(str(p.relative_to(self.root)) for p in self.root.rglob('*')), before)

    def test_manifest_supplies_real_name_appid_and_cached_cover_even_missing_source(self):
        source = self.native / 'steamapps/common/InstallName/Game.exe'
        self.bottle(A, source)
        self.file(self.native / 'steamapps/appmanifest_123.acf',
                  '"AppState" { "appid" "123" "name" "A Real Title" "installdir" "InstallName" }')
        cover = self.file(self.native / 'appcache/librarycache/123/library_600x900.jpg')
        game = self.snapshot()['games'][0]
        self.assertEqual(game['name'], 'A Real Title')
        self.assertEqual(game['appID'], 123)
        self.assertEqual(game['coverPath'], str(cover))

    def test_launch_view_resolves_back_to_original_source_and_keeps_repaired_route(self):
        source = self.file(self.native / 'steamapps/common/Game/Game.exe')
        bottle = self.bottle(A, source, repair=True)
        view = self.prefix / 'drive_c/awiline-games' / B
        self.json(view / '.awiline-view.json', {'source_executable':str(bottle / 'prefix/drive_c/awiline-app/Game.exe')})
        self.json(self.state / 'steam/games' / (B + '.json'), {'source_executable':str(source), 'appid':123,'repair_bottle_id':A})
        games = self.snapshot()['games']
        self.assertEqual(len(games), 1)
        # Registered source route needs the registered game's identity; repair stays in its receipt.
        self.assertIn(games[0]['bottleID'], (A, B))
        self.assertEqual(games[0]['executablePath'], str(source))

    def test_known_custom_launcher_requires_launch_view_and_receipt(self):
        source = self.file(self.prefix / 'drive_c/Steam/steamapps/common/Fart Together Demo/Fart Together.exe')
        view = self.prefix / 'drive_c/awiline-games' / FART
        self.json(view / '.awiline-view.json', {'source_executable':str(source)})
        self.file(self.root / '.awiline-dev/run_fart_together.py', 'print("Awiline: running", flush=True)\n')
        self.assertFalse(self.snapshot()['games'][0]['available'])
        receipt = self.json(self.root / '.awiline-dev/product/runs/previous/launch.json', {
            'game_id':FART, 'appid':5208630, 'prefix':str(self.prefix), 'view':str(view)})
        game = self.snapshot()['games'][0]
        self.assertTrue(game['available'])
        self.assertEqual(game['launchKind'], 'local')
        self.assertEqual(game['bottleID'], FART)
        self.assertEqual(game['diagnosticPath'], str(receipt.parent))
        self.assertIsNotNone(game['lastPlayed'])

    def test_malformed_oversized_and_escaping_metadata_warn_and_are_skipped(self):
        self.file(self.state / 'bottles/broken/product.json', '{')
        self.file(self.state / 'bottles/huge/product.json', ' ' * (1024*1024+1))
        self.json(self.state / 'bottles/escape/product.json', {'source_executable':'relative.exe','relative_executable':'../../outside.exe'})
        result = self.snapshot()
        self.assertEqual(result['games'], [])
        self.assertGreaterEqual(len(result['warnings']), 3)

    def test_steam_summary_reads_versions_without_launching_status_probe(self):
        self.file(self.prefix / 'drive_c/Steam/steam.exe')
        self.json(self.state / 'steam/environment.json', {'versions':{'DXVK':'1.10.3'},'runtime':str(self.state / 'steam/runtime/wine-11.0-steam')})
        with patch.object(library.SteamEnvironment, 'status', side_effect=AssertionError('snapshot must not probe Wine')):
            steam = self.snapshot()['steam']
        self.assertTrue(steam['installed'])
        self.assertFalse(steam['running'])
        self.assertEqual(steam['components'].get('DXVK'), '1.10.3')

    def test_cli_snapshot_emits_one_json_without_creating_state(self):
        result = subprocess.run([sys.executable,str(ROOT / 'scripts/awiline-library.py'), '--repository-root',str(self.root),'snapshot'],capture_output=True,text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['repositoryRoot'], str(self.root))
        self.assertFalse(self.state.exists())


class LibraryActionTests(LibraryFixture, unittest.TestCase):
    def custom(self, script):
        source = self.file(self.prefix / 'drive_c/Steam/steamapps/common/Fart Together Demo/Fart Together.exe')
        view = self.prefix / 'drive_c/awiline-games' / FART
        self.json(view / '.awiline-view.json', {'source_executable':str(source)})
        self.json(self.root / '.awiline-dev/product/runs/previous/launch.json', {
            'game_id':FART,'appid':5208630,'prefix':str(self.prefix),'view':str(view)})
        self.file(self.root / '.awiline-dev/run_fart_together.py', script)
        return self.snapshot()['games'][0]

    def test_cli_local_forwards_only_structured_phases_and_bounds_output(self):
        game = self.custom('print("secret arbitrary output" * 100000)\nprint("Awiline: running",flush=True)\n')
        result = subprocess.run([sys.executable,str(ROOT / 'scripts/awiline-library.py'), '--repository-root',str(self.root),'launch-local','--game-id',game['id'].upper()],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        events = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertIn({'event':'running'},events)
        self.assertEqual(events[-1]['event'],'finished')
        self.assertEqual(events[-1]['status'],'launched')
        self.assertNotIn('secret',result.stdout)

    def test_cli_cancel_forwards_interrupt_and_waits_for_child_cleanup(self):
        game = self.custom('import signal,sys,time\nfrom pathlib import Path\ndef stop(*args):\n Path("cleaned-up").write_text("yes")\n sys.exit(130)\nsignal.signal(signal.SIGINT,stop)\nprint("Awiline: running",flush=True)\nwhile True: time.sleep(.1)\n')
        process = subprocess.Popen([sys.executable,str(ROOT / 'scripts/awiline-library.py'), '--repository-root',str(self.root),'launch-local','--game-id',game['id']],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            self.assertEqual(json.loads(process.stdout.readline()),{'event':'preparing'})
            self.assertEqual(json.loads(process.stdout.readline()),{'event':'running'})
            process.terminate()
            output,errors = process.communicate(timeout=10)
            self.assertEqual(process.returncode,130,errors)
            self.assertEqual(json.loads(output)['status'],'cancelled')
            self.assertEqual((self.root / 'cleaned-up').read_text(),'yes')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            process.stdout.close()
            process.stderr.close()

    def test_custom_launcher_cannot_escape_repository_through_parent_symlink(self):
        game = self.custom('raise AssertionError("must not run")\n')
        outside = self.root / 'outside'
        self.root.joinpath('.awiline-dev').rename(outside)
        (self.root / '.awiline-dev').symlink_to(outside,target_is_directory=True)
        # Move the symlink target outside the repository, preserving corroborated paths.
        external = Path(self.temp.name).parent / (self.root.name + '-external')
        outside.rename(external)
        self.addCleanup(lambda: __import__('shutil').rmtree(external,ignore_errors=True))
        (self.root / '.awiline-dev').unlink()
        (self.root / '.awiline-dev').symlink_to(external,target_is_directory=True)
        recovered = self.snapshot()['games'][0]
        self.assertFalse(recovered['available'])
        self.assertNotEqual(recovered['launchKind'],'local')

    def test_cli_action_exit_codes_match_existing_product_contract(self):
        cases = {'launched':0,'cancelled':130,'compatibility_problem':20,'internal_failure':21}
        for status,expected in cases.items():
            with self.subTest(status=status), patch.object(library,'launch_local',return_value={'status':status}), redirect_stdout(io.StringIO()) as output:
                code = library.main(['--repository-root',str(self.root),'launch-local','--game-id','00000000-0000-0000-0000-000000000000'])
                self.assertEqual(code,expected)
                self.assertEqual(json.loads(output.getvalue())['status'],status)
        for status,expected in {'steam_ready':0,'steam_stopped':0,'steam_setup_required':22,'steam_sign_in_required':22,'steam_startup_failed':22}.items():
            with self.subTest(status=status), patch.object(library,'steam_action',return_value={'status':status}), patch.object(library,'snapshot',return_value={}), redirect_stdout(io.StringIO()):
                self.assertEqual(library.main(['--repository-root',str(self.root),'steam-start']),expected)
        with patch.object(library,'launch_local',side_effect=ValueError('invalid route')), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(library.main(['--repository-root',str(self.root),'launch-local','--game-id','invalid']),21)
            self.assertEqual(json.loads(output.getvalue())['status'],'internal_failure')

    def test_cli_local_rejects_unknown_game_without_running_script(self):
        self.custom('raise AssertionError("must not run")\n')
        result = subprocess.run([sys.executable,str(ROOT / 'scripts/awiline-library.py'), '--repository-root',str(self.root),'launch-local','--game-id','00000000-0000-0000-0000-000000000000'],capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout)['status'],'internal_failure')


class LibraryRobustnessTests(LibraryFixture, unittest.TestCase):
    def test_invalid_steam_config_is_skipped_with_warning(self):
        self.json(self.state / 'steam/environment.json', {'prefix':None,'unexpected':True})
        result = self.snapshot()
        self.assertTrue(result['warnings'])
        self.assertEqual(result['steam']['prefixPath'],str(self.prefix))

    def test_landscape_cover_in_hashed_cache_wins_over_direct_portrait(self):
        source = self.file(self.native / 'steamapps/common/Game/Game.exe')
        self.bottle(A,source)
        self.file(self.native / 'steamapps/appmanifest_123.acf', '"AppState" { "appid" "123" "installdir" "Game" }')
        self.file(self.native / 'appcache/librarycache/123/library_600x900.jpg')
        header = self.file(self.native / 'appcache/librarycache/123/hash/library_header.jpg')
        self.assertEqual(self.snapshot()['games'][0]['coverPath'],str(header))

    def test_managed_view_receipt_appid_finds_art_in_native_cache_without_native_install(self):
        source = self.file(self.prefix / 'drive_c/Steam/steamapps/common/Fart Together Demo/Fart Together.exe')
        view = self.prefix / 'drive_c/awiline-games' / FART
        self.json(view / '.awiline-view.json', {'source_executable':str(source)})
        self.file(self.root / '.awiline-dev/run_fart_together.py')
        self.json(self.root / '.awiline-dev/product/runs/previous/launch.json', {'game_id':FART,'appid':5208630,'prefix':str(self.prefix),'view':str(view)})
        header = self.file(self.native / 'appcache/librarycache/5208630/hash/library_header.jpg')
        self.assertEqual(self.snapshot()['games'][0]['coverPath'],str(header))

    def test_environment_reports_persisted_states_and_includes_empty_bottles(self):
        source = self.file(self.native / 'steamapps/common/Game/Game.exe')
        bottle = self.bottle(A,source)
        self.file(bottle / 'state','broken\n')
        empty = self.state / 'bottles/empty-environment'
        self.file(empty / 'metadata.conf','id=empty-environment\nruntime_id=wine-11.0-rosetta\n')
        self.file(empty / 'state','creating\n')
        (empty / 'prefix').mkdir()
        environments = {e['id']:e for e in self.snapshot()['environments']}
        self.assertEqual(environments[A]['state'],'broken')
        self.assertEqual(environments['empty-environment']['state'],'creating')

    def test_repair_timestamp_alone_does_not_become_last_played(self):
        source = self.file(self.native / 'steamapps/common/Game/Game.exe')
        bottle = self.bottle(A,source,repair=True)
        self.assertIsNone(self.snapshot()['games'][0]['lastPlayed'])
        report = bottle / 'doctor/report.json'
        raw = report.parent / 'baseline/run.json'
        self.json(report,{'completed':True,'baseline':{'duration_seconds':2,'process_result':{'status':'EXITED_NONZERO'},'artifacts':{'raw_record':str(raw)}}})
        self.json(raw,{'duration_seconds':2,'exit_code':53,'started_at':'2026-09-29T05:15:08.281046+00:00'})
        self.assertEqual(self.snapshot()['games'][0]['lastPlayed'],'2026-09-29T05:15:08.281046+00:00')
        view = self.prefix / 'drive_c/awiline-games' / B
        self.json(view / '.awiline-view.json',{'source_executable':str(source)})
        receipt = self.json(self.root / '.awiline-dev/product/runs/recent/launch.json',{'game_id':B,'appid':123,'prefix':str(self.prefix),'view':str(view)})
        self.assertEqual(self.snapshot()['games'][0]['lastPlayed'],library.date_for(receipt))

    def test_steam_version_comes_from_package_manifest(self):
        self.file(self.prefix / 'drive_c/Steam/package/steam_client_win64.manifest', '"win64" { "version" "1792618285" }')
        result = self.snapshot()
        self.assertEqual(result['steam']['version'],'1792618285')
        self.assertEqual(result['warnings'],[])

    def test_invalid_optional_repair_fields_do_not_break_catalog(self):
        source = self.file(self.native / 'steamapps/common/Game/Game.exe')
        bottle = self.bottle(A,source,repair=True)
        self.json(bottle / 'repair.json', {'selected':{},'outcome':'PROGRESSED','timestamp':{},'runtime_id':[],'report':[]})
        result = self.snapshot()
        self.assertEqual(len(result['games']),1)
        self.assertIsNone(result['games'][0]['diagnosticPath'])
        self.assertTrue(result['warnings'])

    def test_symlinked_metadata_is_not_followed(self):
        bottle = self.state / 'bottles' / A
        bottle.mkdir(parents=True)
        target = self.json(self.root / 'outside.json', {'source_executable':'/tmp/Else.exe','relative_executable':'drive_c/Game.exe'})
        (bottle / 'product.json').symlink_to(target)
        result = self.snapshot()
        self.assertEqual(result['games'],[])
        self.assertTrue(result['warnings'])

    def test_steam_api_discovery_does_not_follow_host_symlinks(self):
        dll = self.file(self.root / 'unrelated/steam_api64.dll')
        common = self.prefix / 'drive_c/Steam/steamapps/common'
        common.mkdir(parents=True)
        (common / 'unrelated').symlink_to(dll.parent,target_is_directory=True)
        self.assertIsNone(library.find_steam_api(self.prefix))
        real = self.file(common / 'Installed/Game_Data/Plugins/x86_64/steam_api64.dll')
        self.assertEqual(library.find_steam_api(self.prefix),real)

    def test_steam_summary_does_not_treat_orphan_webhelper_as_running_client(self):
        with patch.object(library.SteamEnvironment,'processes',return_value={123:{'command':'C:\\Steam\\bin\\steamwebhelper.exe'}}):
            self.assertFalse(library.snapshot(self.root,native_steam_root=self.native)['steam']['running'])
        with patch.object(library.SteamEnvironment,'processes',return_value={124:{'command':'C:\\Steam\\steam.exe'}}):
            self.assertTrue(library.snapshot(self.root,native_steam_root=self.native)['steam']['running'])

    def test_steam_actions_delegate_to_existing_session_owner(self):
        api = self.file(self.prefix / 'drive_c/Steam/steamapps/common/Installed/steam_api64.dll')
        events = []
        with patch.object(library.SteamEnvironment,'processes',return_value={}), patch.object(library.SteamEnvironment,'ensure_ready',return_value=None) as ready, patch.object(library.subprocess,'Popen') as show:
            self.assertEqual(library.steam_action(self.root,'steam-start',events.append)['status'],'steam_ready')
            ready.assert_called_once_with(api,events.append)
            show.assert_called_once()
            command = show.call_args.args[0]
            self.assertEqual(command[-2:],['-open','steam://open/main'])
            self.assertEqual(show.call_args.kwargs['env']['WINEPREFIX'],str(self.prefix))
            self.assertEqual(command[1],str(self.prefix / 'drive_c/Steam/steam.exe'))
        with patch.object(library.SteamEnvironment,'processes',return_value={}), patch.object(library.SteamEnvironment,'stop',return_value={'status':'steam_stopped'}) as stop:
            self.assertEqual(library.steam_action(self.root,'steam-stop',events.append)['status'],'steam_stopped')
            stop.assert_called_once_with()

if __name__ == '__main__':
    unittest.main()
