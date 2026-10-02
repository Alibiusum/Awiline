import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher.steam_environment import register_game, registered_game, launch_registered
from launcher.product import launch

class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve(); self.exe=self.root/'Game.exe'; self.exe.write_bytes(b'MZ')
        self.id='game-12345678-1234-1234-1234-123456789abc'
        self.identity={'status':'steam','appid':123,'install_dir':'Game','library_root':str(self.root), 'manifest':str(self.root/'appmanifest_123.acf'), 'source_executable':str(self.exe)}

    def test_registration_keeps_only_discovery_not_authentication(self):
        with patch('launcher.steam_discovery.discover_steam_game', return_value={**self.identity, 'cookie':'must-not-persist'}):
            result=register_game(self.root,self.id,self.exe)
        text=(self.root/'.awiline-dev/state/steam/games'/f'{self.id}.json').read_text()
        self.assertNotIn('cookie',text); self.assertNotIn('owned',text); self.assertEqual(result['appid'],123)

    def test_nonsteam_registration_is_absent(self):
        with patch('launcher.steam_discovery.discover_steam_game', return_value={'status':'non_steam'}): register_game(self.root,self.id,self.exe)
        self.assertIsNone(registered_game(self.root,self.id))

    def test_unresolved_fails_without_invented_appid(self):
        with patch('launcher.steam_discovery.discover_steam_game', return_value={'status':'unresolved'}): register_game(self.root,self.id,self.exe)
        result=launch_registered(self.root,self.id,self.exe,self.root/'run',(),lambda event: None)
        self.assertEqual(result['status'],'compatibility_problem'); self.assertNotIn('appid',result)

    def test_metadata_routes_before_isolated_prepare(self):
        with patch('launcher.steam_discovery.discover_steam_game', return_value=self.identity): register_game(self.root,self.id,self.exe)
        with patch('launcher.steam_environment.launch_registered', return_value={'status':'launched'}) as shared, patch('launcher.product.prepare') as prepare:
            result=launch(self.root,Path('/native'),self.id,self.exe,self.root/'run')
        shared.assert_called_once(); prepare.assert_not_called(); self.assertEqual(result['status'],'launched')

    def test_repair_metadata_composes_without_copying_bottle(self):
        bottle=self.root/'.awiline-dev/state/bottles'/self.id; bottle.mkdir(parents=True)
        (bottle/'product.json').write_text(json.dumps({'source_executable':str(self.exe),'relative_executable':'drive_c/awiline-app/Game.exe'}))
        (bottle/'repair.json').write_text('{}')
        with patch('launcher.steam_discovery.discover_steam_game', return_value=self.identity): result=register_game(self.root,self.id,self.exe,migrate=True)
        self.assertEqual(result['repair_bottle_id'],self.id)

    def test_readding_an_existing_isolated_game_preserves_its_route(self):
        bottle=self.root/'.awiline-dev/state/bottles'/self.id; bottle.mkdir(parents=True)
        (bottle/'product.json').write_text(json.dumps({'source_executable':str(self.exe),'relative_executable':'drive_c/awiline-app/Game.exe'}))
        new_id='game-87654321-4321-4321-4321-cba987654321'
        with patch('launcher.steam_discovery.discover_steam_game',return_value=self.identity):
            result=register_game(self.root,new_id,self.exe)
        self.assertEqual(result['status'],'isolated')
        self.assertIsNone(registered_game(self.root,new_id))
        with patch('launcher.steam_discovery.discover_steam_game',return_value=self.identity):
            register_game(self.root,self.id,self.exe,migrate=True)
            result=register_game(self.root,new_id,self.exe)
        self.assertEqual(result['status'],'steam')
        self.assertEqual(result['repair_bottle_id'],self.id)

    def test_real_launch_plan_uses_shared_prefix_and_legitimate_appid(self):
        gamefiles=self.root/'gamefiles'; gamefiles.mkdir()
        self.exe=gamefiles/'Game.exe'; self.exe.write_bytes(b'MZ')
        self.identity['source_executable']=str(self.exe)
        (gamefiles / 'steam_api64.dll').write_bytes(b'official fixture')
        with patch('launcher.steam_discovery.discover_steam_game', return_value=self.identity):
            register_game(self.root,self.id,self.exe)
            with patch('launcher.steam_environment.SteamEnvironment.setup_missing',return_value=[]), patch('launcher.steam_environment.SteamEnvironment.ensure_ready',return_value=None), patch('launcher.steam_environment.SteamEnvironment.processes',return_value={9:{'command':'steam.exe'}}), patch('launcher.steam_environment.run_game',return_value={'status':'launched','exit_code':0}) as game:
                result=launch_registered(self.root,self.id,self.exe,self.root/'run',(),lambda event: None)
        command, environment, view, _ = game.call_args.args
        shared=self.root/'.awiline-dev/state/steam/prefix'
        self.assertEqual(environment['WINEPREFIX'],str(shared))
        self.assertEqual(environment['SteamAppId'],'123')
        self.assertTrue(command[1].startswith('C:\\awiline-games\\'))
        self.assertTrue(view.is_relative_to(shared))
        self.assertTrue(result['steam_alive_after_game'])
        receipt=json.loads((self.root/'run/launch.json').read_text())
        self.assertFalse(receipt['ownership_verified_by_appid_environment'])
        self.assertFalse(receipt['auth_state_copied'])

    def test_changed_discovery_fails_before_client_or_game_launch(self):
        with patch('launcher.steam_discovery.discover_steam_game',return_value=self.identity): register_game(self.root,self.id,self.exe)
        with patch('launcher.steam_discovery.discover_steam_game',return_value={**self.identity,'appid':321}), patch('launcher.steam_environment.SteamEnvironment.ensure_ready') as ready:
            result=launch_registered(self.root,self.id,self.exe,self.root/'run',(),lambda event: None)
        ready.assert_not_called(); self.assertEqual(result['status'],'compatibility_problem')

    def test_explicit_stop_cli_returns_an_existing_result_receipt(self):
        import io
        from contextlib import redirect_stdout
        from launcher.product import main
        output=io.StringIO()
        with patch('launcher.steam_environment.SteamEnvironment.stop',return_value={'status':'steam_stopped'}), patch('launcher.product.signal.signal'), redirect_stdout(output):
            code=main(['--repository-root',str(self.root),'--cli','/native','--bottle',self.id,'--stop-steam'])
        event=json.loads(output.getvalue().splitlines()[-1])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(Path(event['report']).read_text()),{'status':'steam_stopped'})

if __name__=='__main__': unittest.main()
