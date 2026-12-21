import hashlib
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve(); self.contents=self.root/'Awiline.app/Contents'
        self.anchor=self.contents/'Resources/app/launcher/layout.py'; self.anchor.parent.mkdir(parents=True); self.anchor.touch()
        (self.contents/'Resources/standalone-layout').write_bytes(b'awiline-standalone-v1\n')
        self.data=self.root/'data'; self.data.mkdir()
        import launcher.layout
        self.anchor_patch=patch.object(launcher.layout,'__file__',str(self.anchor)); self.anchor_patch.start(); self.addCleanup(self.anchor_patch.stop)
        self.files=[]
        for relative in ['Frameworks/Wine/wine','Frameworks/Wine/server/wineserver','Resources/support/steam-status.exe','Resources/support/steamwebhelper-wrapper.exe']:
            p=self.contents/relative;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture')
            self.files.append({'path':relative,'sha256':hashlib.sha256(b'fixture').hexdigest()})
        self.manifest={'schema_version':1,'runtime_id':'wine-11.0-rosetta','versions':{'Wine':'11.0'},'files':self.files,'capabilities':{k:{'verified':True,'files':[self.files[0]],'provenance':'fixture'} for k in ['steam_crypto','coreaudio','mouse_in_pointer','vulkan','wow64']}}
        self.save()
    def save(self): (self.contents/'Resources/runtime-manifest.json').write_text(json.dumps(self.manifest))
    def module(self):
        path=Path(__file__).resolve().parents[2]/'launcher/setup.py'
        self.assertTrue(path.is_file(),'standalone setup module is missing')
        return importlib.import_module('launcher.setup')
    def test_runtime_failure_and_rosetta_no_state_mutation(self):
        m=self.module()
        self.assertEqual(m.setup_snapshot(self.data,rosetta=False)['status'],'rosetta_required')
        self.assertEqual(list(self.data.iterdir()),[])
        (self.contents/self.files[0]['path']).write_bytes(b'changed')
        self.assertEqual(m.setup_snapshot(self.data,rosetta=True)['status'],'runtime_missing')
    def test_manifest_escape_rejected(self):
        m=self.module(); self.manifest['files'][0]['path']='../escape';self.save()
        with self.assertRaises(ValueError): m.load_manifest(m.Layout(self.data))
    def test_fresh_bootstrap_has_no_game_api_or_auth_dependency(self):
        m=self.module(); calls=[]
        def run(command,**kw):
            calls.append((command,kw)); prefix=Path(kw['env']['WINEPREFIX'])
            (prefix/'drive_c/windows').mkdir(parents=True,exist_ok=True)
            return type('Result',(),{'returncode':0})()
        with patch.object(m,'rosetta_available',return_value=True),patch.object(m.subprocess,'run',side_effect=run):
            steam=m.bootstrap(self.data)
            again=m.bootstrap(self.data)
        self.assertEqual(len(calls),1)
        self.assertEqual(steam.state,self.data/"state/steam")
        self.assertEqual(steam.prefix,again.prefix)
        self.assertEqual(steam.runtime,self.contents/'Frameworks/Wine')
        self.assertNotEqual(calls[0][1]['env']['HOME'],str(Path.home()))
        self.assertFalse((steam.prefix/'drive_c/users').exists())
        self.assertEqual(m.setup_snapshot(self.data,rosetta=True)['status'],'steam_not_installed')
    def test_missing_capability_blocks_bootstrap(self):
        m=self.module();self.manifest['capabilities']['vulkan']['verified']=False;self.save()
        with self.assertRaises(ValueError): m.bootstrap(self.data)
        self.assertEqual(list(self.data.iterdir()),[])
    def test_installed_client_can_start_without_game_api(self):
        m=self.module()
        steam=m.SteamEnvironment(self.data)
        steam.steam.parent.mkdir(parents=True);steam.steam.touch()
        self.assertTrue(hasattr(steam,'start_client'),'client start must not depend on game API')
        with patch.object(steam,'processes',return_value={1:{}}),patch.object(steam,'_verify_client_update',return_value=None,create=True):
            self.assertIsNone(steam.start_client(lambda phase:None))

    def test_existing_config_never_overwritten(self):
        m=self.module(); path=self.data/'config.cfg';path.write_text('my preferences')
        self.assertFalse(m.write_demo_profile(path,'26260645'))
        self.assertEqual(path.read_text(),'my preferences')
        fresh=self.data/'fresh.cfg'
        self.assertFalse(m.write_demo_profile(fresh,'other'))
        self.assertTrue(m.write_demo_profile(fresh,'26260645'))
        self.assertIn('960',fresh.read_text())
    def test_managed_manifest_registration_and_snapshot(self):
        m=self.module();steam=m.SteamEnvironment(self.data)
        game=steam.steam.parent/'steamapps/common/Find The Needle Demo'
        game.mkdir(parents=True);exe=game/'FindTheNeedle.exe';exe.write_bytes(b'MZ')
        manifest=game.parents[1]/'appmanifest_5165210.acf'
        manifest.write_text('"AppState" { "appid" "5165210" "installdir" "Find The Needle Demo" "buildid" "26260645" "StateFlags" "4" }')
        from launcher.steam_environment import register_game
        self.assertEqual(register_game(self.data,m.GAME_ID,exe)['status'],'steam')
        steam.steam.touch()
        with patch.object(m,'rosetta_available',return_value=True),patch.object(m.SteamEnvironment,'processes',return_value={}):
            from launcher.library import snapshot
            value=snapshot(self.data,native_steam_root=self.root/'native')
        self.assertTrue(value['setup']['game']['verified_build'])
        self.assertEqual(value['steam']['prefixPath'],str(steam.prefix))
        (manifest.parent/'appmanifest_123.acf').write_text('"AppState" { "appid" "123" "installdir" "Find The Needle Demo" }')
        self.assertIsNone(m.installed_demo(steam))

    def test_packaged_doctor_uses_manifest_without_build_tools(self):
        m=self.module()
        from doctor.manifests import load_catalog,runtime_manifests,runtime_record
        source=Path(__file__).resolve().parents[2]/'doctor/catalog.json'
        catalog=self.contents/'Resources/app/doctor/catalog.json';catalog.parent.mkdir(parents=True)
        catalog.write_bytes(source.read_bytes())
        with patch('subprocess.run',side_effect=AssertionError('runtime must not invoke build tools')):
            loaded=load_catalog(catalog)
            self.assertEqual(len(loaded['runtimes']),1)
            manifests=runtime_manifests(loaded,self.data/'probe')
            record=runtime_record(manifests[0])
        self.assertEqual(record['runtime_id'],'wine-11.0-rosetta')
        self.assertTrue(record['features']['vulkan'])

    def test_packaged_window_probe_uses_compiled_helper(self):
        self.module()
        from doctor.legacy import engine
        completed=type('Result',(),{'stdout':'{"observed":true,"visible":true,"titles":[]}','returncode':0})()
        with patch('subprocess.run',return_value=completed) as run:
            self.assertTrue(engine(0).probe_windows(123)['visible'])
        self.assertEqual(run.call_args.args[0],[str(self.contents/'Helpers/doctor-window-probe'),'123'])

    def test_fresh_sanitize_retains_only_exact_bundled_runtime_links(self):
        m=self.module();prefix=self.data/'prefix';dlls=prefix/'drive_c/windows/system32';dlls.mkdir(parents=True)
        allowed=self.contents/'Frameworks/Wine/lib/test.dll';allowed.parent.mkdir(exist_ok=True);allowed.write_bytes(b'MZ')
        (dlls/'test.dll').symlink_to(allowed)
        outside=self.root/'secret';outside.write_text('private')
        (dlls/'outside').symlink_to(outside)
        self.assertTrue(hasattr(m,'sanitize_fresh_prefix'),'fresh prefix needs exact runtime link allowance')
        m.sanitize_fresh_prefix(prefix,m.Layout(self.data))
        self.assertEqual((dlls/'test.dll').resolve(),allowed)
        self.assertFalse((dlls/'outside').is_symlink())
        self.assertEqual(outside.read_text(),'private')

    def test_packaged_runtime_and_library_escape_rejected(self):
        m=self.module()
        for config in [{'runtime':str(self.root/'other')},{'home':str(self.root/'other')},{'library_path':str(self.root/'other')}]:
            with self.assertRaises(ValueError):m.SteamEnvironment(self.data,config)

    def test_packaged_code_identity_reads_only_app_resources(self):
        self.module()
        code=self.contents/'Resources/app'
        for name in ['awiline-doctor.py','awiline-doctor-v0.py','awiline-doctor-v1.py','awiline-doctor-v2.py','awiline_doctor_graphics.py']:
            p=code/'scripts'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('pass')
        from doctor.engine import code_identity
        self.assertIn('scripts/awiline-doctor.py',code_identity(self.data))

    def test_runtime_check_cli_has_no_process_or_state_side_effects(self):
        self.module()
        from launcher.library import main
        import io
        from contextlib import redirect_stdout
        out=io.StringIO()
        with patch('subprocess.run',side_effect=AssertionError('no subprocess needed')),redirect_stdout(out):
            self.assertEqual(main(['--repository-root',str(self.data),'runtime-check']),0)
        self.assertEqual(json.loads(out.getvalue())['status'],'runtime_ready')
        self.assertEqual(list(self.data.iterdir()),[])

    def test_first_client_update_does_not_require_cef_before_download(self):
        m=self.module();steam=m.SteamEnvironment(self.data)
        steam.steam.parent.mkdir(parents=True);steam.steam.touch()
        with patch.object(steam,'processes',return_value={}),patch('launcher.steam_webhelper.restore_for_verification') as restore,patch('subprocess.Popen',side_effect=RuntimeError('reached official bootstrap')):
            with self.assertRaisesRegex(RuntimeError,'reached official bootstrap'):
                steam._start_client_unlocked(lambda phase:None)
        restore.assert_not_called()

    def test_auto_started_installer_client_still_verifies_wrapper_lifecycle(self):
        m=self.module();steam=m.SteamEnvironment(self.data)
        steam.steam.parent.mkdir(parents=True);steam.steam.touch()
        with patch.object(steam,'processes',return_value={1:{}}),patch.object(steam,'_verify_client_update',return_value=None,create=True) as verify:
            steam.start_client(lambda phase:None)
        verify.assert_called_once()

    def test_packaged_doctor_sanitize_preserves_bundle_modules(self):
        self.module()
        from doctor.isolation import sanitize
        prefix=self.data/'trial/prefix';system=prefix/'drive_c/windows/system32';system.mkdir(parents=True)
        module=self.contents/'Frameworks/Wine/lib/test.dll';module.parent.mkdir(exist_ok=True);module.write_bytes(b'MZ')
        (system/'test.dll').symlink_to(module)
        sanitize(prefix)
        self.assertTrue((system/'test.dll').is_symlink())

    def test_environment_metadata_is_bounded_regular_object(self):
        m=self.module();path=self.data/'state/steam/environment.json';path.parent.mkdir(parents=True)
        path.write_text('[]')
        with self.assertRaises(ValueError):m.SteamEnvironment(self.data)
        path.write_text(' '*1048577)
        with self.assertRaises(ValueError):m.SteamEnvironment(self.data)
        path.unlink();outside=self.root/'outside.json';outside.write_text('{}');path.symlink_to(outside)
        with self.assertRaises(ValueError):m.SteamEnvironment(self.data)

    def test_pending_actions_survive_snapshot_and_completed_manifest_wins(self):
        m=self.module();steam=m.SteamEnvironment(self.data)
        steam.steam.parent.mkdir(parents=True);steam.steam.touch()
        self.assertTrue(hasattr(m,'record_progress'),'setup pending progress is missing')
        m.record_progress(steam,'steam_sign_in_required')
        self.assertEqual(m.setup_snapshot(self.data,rosetta=True)['status'],'steam_sign_in_required')
        m.record_progress(steam,'game_installing')
        self.assertEqual(m.setup_snapshot(self.data,rosetta=True)['status'],'game_installing')
        with patch.object(m.time,'time',return_value=m.time.time()+601):
            self.assertEqual(m.setup_snapshot(self.data,rosetta=True)['status'],'game_not_installed')
        game=steam.steam.parent/'steamapps/common/Find The Needle Demo';game.mkdir(parents=True)
        (game/'FindTheNeedle.exe').write_bytes(b'MZ')
        (game.parents[1]/'appmanifest_5165210.acf').write_text('"AppState" { "appid" "5165210" "installdir" "Find The Needle Demo" "StateFlags" "4" "buildid" "26260645" }')
        self.assertEqual(m.setup_snapshot(self.data,rosetta=True)['status'],'ready')

    def test_preflight_low_disk_rejects_before_creating_state_or_downloading(self):
        m=self.module()
        with patch.object(m,'rosetta_available',return_value=True),patch.object(m.shutil,'disk_usage',return_value=type('Usage',(),{'free':1024})()),patch.object(m.subprocess,'run') as run:
            with self.assertRaisesRegex(OSError,'2 ГиБ'):m.bootstrap(self.data)
            self.assertEqual(list(self.data.iterdir()),[])
            with self.assertRaisesRegex(OSError,'2 ГиБ'):m.download_installer(self.data/'downloads')
            self.assertFalse((self.data/'downloads').exists())
            run.assert_not_called()

    def test_owned_failed_bootstrap_can_retry_without_adopting_or_deleting(self):
        m=self.module();calls=[]
        def run(command,**kw):
            if command[-1] in ('-k','-w'):return type('Result',(),{'returncode':0})()
            calls.append(command);prefix=Path(kw['env']['WINEPREFIX']);(prefix/'drive_c/windows').mkdir(parents=True,exist_ok=True)
            (prefix/'sentinel').write_text('owned failed attempt' if len(calls)==1 else 'new attempt')
            return type('Result',(),{'returncode':1 if len(calls)==1 else 0})()
        with patch.object(m,'rosetta_available',return_value=True),patch.object(m.subprocess,'run',side_effect=run):
            with self.assertRaises(RuntimeError):m.bootstrap(self.data)
            steam=m.bootstrap(self.data)
        self.assertEqual(len(calls),2)
        self.assertEqual((steam.prefix/'sentinel').read_text(),'new attempt')
        retired=list((steam.state/'failed-initializations').glob('*/sentinel'))
        self.assertEqual(len(retired),1);self.assertEqual(retired[0].read_text(),'owned failed attempt')

    def test_unreceipted_prefix_is_never_retired_or_adopted(self):
        m=self.module();prefix=self.data/'state/steam/prefix';prefix.mkdir(parents=True);(prefix/'sentinel').write_text('existing user data')
        with patch.object(m,'rosetta_available',return_value=True),patch.object(m.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'Unregistered prefix'):m.bootstrap(self.data)
        run.assert_not_called();self.assertEqual((prefix/'sentinel').read_text(),'existing user data')

    def test_saved_bundle_references_follow_app_relocation(self):
        m=self.module()
        def run(command,**kw):
            (Path(kw['env']['WINEPREFIX'])/'drive_c/windows').mkdir(parents=True,exist_ok=True)
            return type('Result',(),{'returncode':0})()
        with patch.object(m,'rosetta_available',return_value=True),patch.object(m.subprocess,'run',side_effect=run):steam=m.bootstrap(self.data)
        saved=json.loads((steam.state/'environment.json').read_text())
        self.assertEqual(saved['runtime'],'Frameworks/Wine')
        moved=self.root/'Moved.app';self.contents.parent.rename(moved)
        import launcher.layout
        with patch.object(launcher.layout,'__file__',str(moved/'Contents/Resources/app/launcher/layout.py')):
            relocated=m.SteamEnvironment(self.data)
            self.assertEqual(relocated.runtime,moved/'Contents/Frameworks/Wine')
            self.assertEqual(relocated.config['wrapper'],str(moved/'Contents/Resources/support/steamwebhelper-wrapper.exe'))
            self.assertEqual(m.setup_snapshot(self.data,rosetta=True)['status'],'steam_not_installed')

    def test_malformed_manifest_shapes_are_explicit_validation_failures(self):
        m=self.module();path=self.contents/'Resources/runtime-manifest.json'
        cases=[[],{**self.manifest,'capabilities':[]},{**self.manifest,'capabilities':{**self.manifest['capabilities'],'vulkan':[]}}, {**self.manifest,'versions':[]}]
        for value in cases:
            path.write_text(json.dumps(value))
            with self.subTest(value=value),self.assertRaises(ValueError):m.load_manifest(m.Layout(self.data))

    def test_installer_download_failure_never_runs_wine(self):
        m=self.module()
        with patch.object(m,'bootstrap') as boot,patch.object(m,'download_installer',side_effect=OSError('network unavailable')):
            boot.return_value.state=self.data/'state'
            boot.return_value.steam=self.data/'absent.exe'
            with self.assertRaises(OSError): m.prepare_steam(self.data,lambda phase:None)

    def test_installer_cancel_clears_pending_progress(self):
        m=self.module()
        installer=self.data/'installer.exe';installer.write_bytes(b'MZfixture')
        with patch.object(m,'bootstrap') as boot,patch.object(m,'download_installer',return_value=installer),patch.object(m.subprocess,'run',side_effect=KeyboardInterrupt):
            steam=boot.return_value;steam.state=self.data/'state';steam.state.mkdir()
            steam.prefix=self.data/'prefix';(steam.prefix/'drive_c').mkdir(parents=True)
            (steam.prefix/'drive_c/SteamSetup.exe').write_bytes(b'MZfixture')
            steam.steam=steam.prefix/'drive_c/Steam/steam.exe'
            steam.runtime=self.contents/'Frameworks/Wine'
            with self.assertRaises(KeyboardInterrupt):m.prepare_steam(self.data,lambda phase:None)
            self.assertFalse((steam.state/'setup-progress.json').exists())

    def test_setup_cli_cancellation_is_a_finished_event(self):
        import io
        from contextlib import redirect_stdout
        from launcher.library import main
        m=self.module();out=io.StringIO()
        with patch.object(m,'prepare_steam',side_effect=KeyboardInterrupt),redirect_stdout(out):
            code=main(['--repository-root',str(self.data),'prepare-steam'])
        self.assertEqual(code,130)
        self.assertEqual(json.loads(out.getvalue())['status'],'cancelled')

    def test_cef_restart_preserves_client_and_reused_processes(self):
        from launcher.steam_environment import SteamEnvironment
        steam=SteamEnvironment(self.data)
        helper={'command':'steamwebhelper.exe','started':'original'}
        client={'command':'steam.exe','started':'original'}
        observed={101:helper,102:helper,103:client}
        current={101:helper,102:{**helper,'started':'replacement'},103:client}
        with patch.object(steam,'processes',side_effect=[observed,current]),patch('launcher.steam_environment.os.kill') as kill:
            steam._restart_webhelpers()
        self.assertEqual(kill.call_count,1)
        self.assertEqual(kill.call_args.args[0],101)

    def test_known_demo_build_explicitly_selects_vulkan_at_engine_start(self):
        m=self.module()
        for build,expected in ((m.BUILD_ID,('--rendering-driver','vulkan')),('unknown',())):
            with patch.object(m,'bootstrap') as boot,patch.object(m,'installed_demo',return_value={'source_executable':str(self.data/'game.exe'),'build_id':build}),patch('launcher.steam_environment.register_game'),patch('launcher.steam_environment.launch_registered',return_value={'status':'cancelled'}) as launch:
                boot.return_value.prefix=self.data/'prefix'
                m.launch_verified_game(self.data,lambda phase:None)
                self.assertEqual(launch.call_args.args[4],expected)

if __name__=='__main__':unittest.main()
