"""Shared session isolation with synthetic clients; never accesses Steam secrets."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher.steam_environment import SteamEnvironment, make_launch_view, runtime_capabilities, game_environment, run_game

class SteamEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.env = SteamEnvironment(self.root)
        self.source = self.root / 'source'; self.source.mkdir()
        (self.source / 'Game.exe').write_bytes(b'MZ')

    def test_stable_shared_identity(self):
        self.assertEqual(self.env.prefix, self.root / '.awiline-dev/state/steam/prefix')
        self.assertEqual(SteamEnvironment(self.root).prefix, self.env.prefix)

    def test_large_game_directory_is_reused(self):
        data = self.source / 'Game_Data'; data.mkdir()
        with (data / 'assets').open('wb') as f: f.truncate(3 * 1024**3)
        view = make_launch_view(self.env.prefix, 'game-12345678-1234-1234-1234-123456789abc', self.source / 'Game.exe')
        self.assertTrue((view / 'Game_Data').is_symlink())
        self.assertFalse((view / 'Game.exe').is_symlink())
        self.assertEqual((self.source / 'Game.exe').read_bytes(), b'MZ')

    def test_source_escape_is_rejected(self):
        (self.source / 'escape').symlink_to(self.root)
        with self.assertRaises(ValueError):
            make_launch_view(self.env.prefix, 'game-12345678-1234-1234-1234-123456789abc', self.source / 'Game.exe')

    def test_large_godot_pack_is_reused_without_copying_mutable_files(self):
        for index, size_mib in enumerate((65, 513)):
            with self.subTest(size_mib=size_mib):
                source = self.source / str(size_mib); source.mkdir()
                (source / 'Game.exe').write_bytes(b'MZ')
                (source / 'settings.cfg').write_text('original')
                pack = source / 'Game.PCK'
                with pack.open('wb') as stream:
                    stream.truncate(size_mib * 1024**2)
                game_id = f'game-12345678-1234-1234-1234-{index:012d}'
                try:
                    view = make_launch_view(self.env.prefix, game_id, source / 'Game.exe')
                except OSError as error:
                    self.fail(f'Godot resource pack should be reusable: {error}')
                self.assertTrue((view / 'Game.PCK').is_symlink())
                self.assertEqual((view / 'Game.PCK').resolve(), pack)
                self.assertFalse((view / 'Game.exe').is_symlink())
                self.assertFalse((view / 'settings.cfg').is_symlink())
                (view / 'settings.cfg').write_text('changed')
                self.assertEqual((source / 'settings.cfg').read_text(), 'original')
                self.assertEqual(pack.stat().st_size, size_mib * 1024**2)

    def test_capabilities_distinguish_missing_modules_and_changed_hash(self):
        import hashlib
        module = self.root / 'module'; module.write_bytes(b'proved')
        receipt = {name: {'verified': True, 'files': [{'path': str(module), 'sha256': hashlib.sha256(b'proved').hexdigest()}]} for name in ('steam_crypto', 'coreaudio', 'mouse_in_pointer', 'vulkan', 'wow64')}
        self.assertEqual(runtime_capabilities(receipt), [])
        del receipt['coreaudio']; self.assertEqual(runtime_capabilities(receipt), ['coreaudio'])
        module.write_bytes(b'changed'); self.assertIn('steam_crypto', runtime_capabilities(receipt))
        self.assertIn('mouse_in_pointer', runtime_capabilities(receipt))

    def test_process_local_graphics_and_appid_are_not_ownership(self):
        base = {'WINEPREFIX': str(self.env.prefix), 'WINEDLLOVERRIDES': 'mscoree,mshtml='}
        local = game_environment(base, 123, self.root, {'dll_overrides': 'd3d11=n', 'moltenvk_directory': str(self.root / 'graphics')})
        self.assertEqual(base, {'WINEPREFIX': str(self.env.prefix), 'WINEDLLOVERRIDES': 'mscoree,mshtml='})
        self.assertEqual(local['SteamAppId'], '123')
        self.assertNotIn('owned', local); self.assertNotIn('ownership', local)
        self.assertNotIn('DYLD_LIBRARY_PATH', base)

    def test_config_rejects_secret_fields(self):
        with self.assertRaises(ValueError): SteamEnvironment(self.root, {'password': 'never-store'})

    def test_logged_out_and_unknown_fail_safe(self):
        for status in ({}, {'logged_on': False}, {'logged_on': True, 'client_module_loaded': False}):
            with patch.object(self.env, 'status', return_value=status): self.assertFalse(self.env.ready(self.source / 'steam_api64.dll'))

    def test_normal_game_exit_never_stops_shared_session(self):
        fake = Mock(); fake.poll.return_value = 0; fake.wait.return_value = 0; fake.returncode = 0
        with patch('launcher.steam_environment.subprocess.Popen', return_value=fake), patch('launcher.steam_environment.owned_processes', return_value={}), patch('launcher.steam_environment.selectors.DefaultSelector') as selector:
            selector.return_value.select.return_value = []
            result = run_game(['/wine', 'Game.exe'], {}, self.source, lambda event: None)
        self.assertEqual(result['exit_code'], 0); fake.send_signal.assert_not_called()

    def test_game_cancel_targets_only_launch_view(self):
        fake = Mock(); fake.poll.return_value = None; fake.wait.return_value = 0
        fake.pid = 12345
        with patch('launcher.steam_environment.subprocess.Popen', return_value=fake), patch('launcher.steam_environment.reap_detached') as reap, patch('launcher.steam_environment.os.killpg') as kill, patch('launcher.steam_environment.owned_processes', return_value={}), patch('launcher.steam_environment.selectors.DefaultSelector') as selector:
            selector.return_value.select.side_effect = KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt): run_game(['/wine', 'Game.exe'], {}, self.source, lambda event: None)
        reap.assert_called_once_with(self.source); kill.assert_called()

    def test_immediate_exit_output_is_inspected_without_persisting_secrets(self):
        import sys
        with patch('launcher.steam_environment.owned_processes', return_value={}):
            result = run_game([sys.executable, '-c', 'print("SteamAPI_Init() failed");print("private-ticket-material")'], {}, self.source, lambda event: None)
        self.assertEqual(result['status'], 'compatibility_problem')
        self.assertGreater(result['observations']['steam_init_failure'], 0)
        self.assertNotIn('private-ticket-material', json.dumps(result))
        self.assertEqual(list(self.source.iterdir()), [self.source / 'Game.exe'])

    def test_health_collection_does_not_block_game_output(self):
        import time
        metrics = self.source / 'write-times.json'
        # A real child models synchronous game logging. Its timing is independent
        # of the launcher's clock and includes time blocked in the OS pipe.
        child = '''
import json, os, sys, time
deadline = time.monotonic() + 16.5
payload = b"game network state " + b"x" * 4076 + b"\\n"
longest = 0.0
writes = 0
# macOS timer coalescing can make a 2 ms sleep last much longer.
# Keep the health overlap AND a fixed minimum workload on slower hosts.
while time.monotonic() < deadline or writes < 2000:
    start = time.monotonic()
    os.write(1, payload)
    longest = max(longest, time.monotonic() - start)
    writes += 1
    time.sleep(.002)
with open(sys.argv[1], 'w') as stream:
    json.dump({'max_write_ms': longest * 1000, 'writes': writes}, stream)
'''
        publications = []
        def slow_health(record):
            publications.append(record)
            time.sleep(.65)
        with patch('launcher.steam_environment.owned_processes', return_value={}):
            result = run_game([sys.executable, '-c', child, str(metrics)], {},
                              self.source, lambda event: None, health=slow_health)
        timing = json.loads(metrics.read_text())
        self.assertEqual(result['status'], 'launched')
        self.assertTrue(publications)
        self.assertGreater(timing['writes'], 1000)
        self.assertLess(timing['max_write_ms'], 200, timing)

    def test_fragmented_mixed_case_output_keeps_exact_error_counts(self):
        import base64
        payload = (
            b"steamapi_init() failed; SteamAPI_Init() FAILED\n"
            b"SteamAPI_Init() failed\n"
            b"steamworks is not initialized; STEAMWORKS IS NOT INITIALIZED\n"
            b"Steamworks is not initialized\n"
            b"failed to get steam auth ticket\n"
            b"FAILED TO GENERATE AUTH-TICKET\n"
            b"ERROR fetching steam auth ticket\n"
            b"private-ticket-material, ordinary game update\n"
            b"WiNe:\tUnhandled exception\n"
        )
        child = (
            'import base64,os,sys,time;data=base64.b64decode(sys.argv[1]);'
            '[(os.write(1,data[i:i+7]),time.sleep(.001)) for i in range(0,len(data),7)]'
        )
        with patch('launcher.steam_environment.owned_processes', return_value={}):
            result = run_game([sys.executable, '-c', child,
                               base64.b64encode(payload).decode()], {},
                              self.source, lambda event: None)
        self.assertEqual(result['observations'], {
            'steam_init_failure': 2, 'steam_uninitialized': 3,
            'auth_ticket_failure': 3, 'unhandled_exception': 1,
        })
        self.assertNotIn('private-ticket-material', json.dumps(result))

    def _immediate_health_clock(self):
        import time
        from types import SimpleNamespace
        calls = []
        def clock():
            calls.append(None)
            return time.monotonic() + (16 if len(calls) > 1 else 0)
        return SimpleNamespace(monotonic=clock, sleep=time.sleep)

    def test_health_worker_preserves_memory_limit_and_is_joined(self):
        import subprocess, threading
        original_popen = subprocess.Popen
        children = []
        def spawn(*args, **kwargs):
            child = original_popen(*args, **kwargs)
            children.append(child)
            return child
        with patch('launcher.steam_environment.time', self._immediate_health_clock()), \
             patch('launcher.steam_environment.owned_processes', return_value={}), \
             patch('launcher.steam_environment.subprocess.run', return_value=Mock(stdout=str(4*1024**2))), \
             patch('launcher.steam_environment.subprocess.Popen', side_effect=spawn):
            result = run_game([sys.executable, '-c', 'import time;print("ready",flush=True);time.sleep(30)'],
                              {}, self.source, lambda event: None)
        self.assertEqual(result['reason'], 'Game memory safety limit exceeded')
        self.assertTrue(all(child.poll() is not None for child in children))
        self.assertFalse(any(t.name.startswith('awiline-game-health') for t in threading.enumerate()))

    def test_health_worker_failure_propagates_after_game_cleanup(self):
        import subprocess, threading
        original_popen = subprocess.Popen
        children = []
        def spawn(*args, **kwargs):
            child = original_popen(*args, **kwargs)
            children.append(child)
            return child
        def failing_health(record):
            raise RuntimeError('health publication failed')
        with patch('launcher.steam_environment.time', self._immediate_health_clock()), \
             patch('launcher.steam_environment.owned_processes', return_value={}), \
             patch('launcher.steam_environment.subprocess.run', return_value=Mock(stdout='1024')), \
             patch('launcher.steam_environment.subprocess.Popen', side_effect=spawn):
            with self.assertRaisesRegex(RuntimeError, 'health publication failed'):
                run_game([sys.executable, '-c', 'import time;print("ready",flush=True);time.sleep(30)'],
                         {}, self.source, lambda event: None, health=failing_health)
        self.assertTrue(all(child.poll() is not None for child in children))
        self.assertFalse(any(t.name.startswith('awiline-game-health') for t in threading.enumerate()))

    def test_game_failure_is_handled_while_health_publication_is_slow(self):
        import subprocess, time
        original_popen = subprocess.Popen
        children = []
        observed_alive = []
        def spawn(*args, **kwargs):
            child = original_popen(*args, **kwargs)
            children.append(child)
            return child
        def slow_health(record):
            time.sleep(.5)
            observed_alive.append(children[0].poll() is None)
        child = 'import time;print("ready",flush=True);time.sleep(.05);print("wine: Unhandled exception",flush=True);time.sleep(30)'
        with patch('launcher.steam_environment.time', self._immediate_health_clock()), \
             patch('launcher.steam_environment.owned_processes', return_value={}), \
             patch('launcher.steam_environment.subprocess.run', return_value=Mock(stdout='1024')), \
             patch('launcher.steam_environment.subprocess.Popen', side_effect=spawn):
            result = run_game([sys.executable, '-c', child], {}, self.source,
                              lambda event: None, health=slow_health)
        self.assertEqual(result['exit_code'], 70)
        self.assertEqual(observed_alive, [False])

    def test_mutable_configuration_is_local(self):
        (self.source / 'settings.xml').write_text('original')
        view = make_launch_view(self.env.prefix, 'game-12345678-1234-1234-1234-123456789abc', self.source / 'Game.exe')
        (view / 'settings.xml').write_text('changed by game')
        self.assertEqual((self.source / 'settings.xml').read_text(), 'original')

    def test_launch_view_reuse_checks_local_binaries(self):
        game_id = 'game-12345678-1234-1234-1234-123456789abc'
        view = make_launch_view(self.env.prefix, game_id, self.source / 'Game.exe')
        (view / 'Game.exe').write_bytes(b'changed')
        with self.assertRaises(ValueError): make_launch_view(self.env.prefix, game_id, self.source / 'Game.exe')

    def test_launch_reservation_prevents_shutdown_before_game_spawn(self):
        with self.env.reserve_game('game-12345678-1234-1234-1234-123456789abc'):
            with patch('launcher.steam_environment.subprocess.run') as run:
                with self.assertRaises(RuntimeError): self.env.stop()
            run.assert_not_called()

    def test_aggregate_local_clone_budget_is_checked_before_copy(self):
        for index in range(9):
            directory = self.source / str(index); directory.mkdir()
            with (directory / 'mutable').open('wb') as stream: stream.truncate(60 * 1024**2)
        with patch('launcher.steam_environment.clone_small') as clone:
            with self.assertRaises(OSError): make_launch_view(self.env.prefix, 'game-12345678-1234-1234-1234-123456789abc', self.source / 'Game.exe')
        clone.assert_not_called()

    def test_explicit_shutdown_targets_only_managed_prefix(self):
        self.env.steam.parent.mkdir(parents=True); self.env.steam.write_bytes(b'MZ')
        with patch('launcher.steam_environment.owned_processes', return_value={}), patch('launcher.steam_environment.subprocess.run',side_effect=[Mock(returncode=1),Mock(returncode=0)]) as run, patch('launcher.steam_environment.reap_detached') as reap:
            self.env.stop()
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            self.assertEqual(call.kwargs['env']['WINEPREFIX'], str(self.env.prefix))
        self.assertEqual(run.call_args_list[0].args[0][-1], '-k')
        self.assertEqual(run.call_args_list[1].args[0][-1], '-w')
        reap.assert_called_once_with(self.env.steam.parent)

    def test_explicit_shutdown_continues_after_graceful_timeout(self):
        import subprocess
        self.env.steam.parent.mkdir(parents=True); self.env.steam.write_bytes(b'MZ')
        with patch.object(self.env,'processes',side_effect=[{1:{'command':'steam.exe'}},{}]), patch('launcher.steam_environment.subprocess.run',side_effect=[subprocess.TimeoutExpired('graceful shutdown',15),Mock(returncode=0)]) as run, patch('launcher.steam_environment.reap_detached'):
            self.assertEqual(self.env.stop(),{'status':'steam_stopped'})
        self.assertEqual([call.args[0][-1] for call in run.call_args_list],['-shutdown','-k'])
        for call in run.call_args_list: self.assertEqual(call.kwargs['env']['WINEPREFIX'],str(self.env.prefix))

    def test_launcher_exit_does_not_terminate_live_game_child(self):
        import os, sys, time
        # Real subprocess exits, while a separately owned game child remains alive.
        child = __import__('subprocess').Popen([sys.executable,'-c','import time;time.sleep(.4)'])
        def cleanup_child():
            if child.poll() is None: child.kill()
            child.wait()
        self.addCleanup(cleanup_child)
        def children(view): return {child.pid:{'command':'RealGame.exe'}} if child.poll() is None else {}
        started = time.monotonic()
        with patch('launcher.steam_environment.owned_processes', side_effect=children), patch('launcher.steam_environment.reap_detached') as reap:
            result = run_game([sys.executable,'-c','pass'], {}, self.source, lambda event: None)
        self.assertGreater(time.monotonic()-started, .3)
        reap.assert_not_called(); self.assertEqual(result['exit_code'],0)
        child.wait()

    def test_changed_binary_during_clone_is_not_published(self):
        from launcher.steam_environment import clone_small
        def changing_clone(source,target):
            source.write_bytes(b'changed during import')
            clone_small(source,target)
        with patch('launcher.steam_environment.clone_small', side_effect=changing_clone):
            with self.assertRaises(ValueError): make_launch_view(self.env.prefix, 'game-12345678-1234-1234-1234-123456789abc', self.source / 'Game.exe')
        self.assertEqual(list((self.env.prefix / 'drive_c/awiline-games').iterdir()), [])

    def test_logged_out_session_keeps_official_ui_and_requests_retry(self):
        events=[]
        with patch.object(self.env,'setup_missing',return_value=[]), patch.object(self.env,'ready',return_value=False), patch.object(self.env,'processes',return_value={1:{'command':'steam.exe'}}), patch('launcher.steam_environment.subprocess.Popen') as spawn:
            result=self.env.ensure_ready(self.source/'steam_api64.dll',events.append,timeout=0)
        spawn.assert_not_called()
        self.assertEqual(result,{'status':'steam_sign_in_required'})
        self.assertEqual(events,['steam_sign_in_required'])

    def test_source_cannot_contain_its_launch_view(self):
        self.env.prefix = self.source / 'managed'
        with patch('launcher.steam_environment.clone_small') as clone:
            with self.assertRaises(ValueError): make_launch_view(self.env.prefix, 'game-12345678-1234-1234-1234-123456789abc', self.source/'Game.exe')
        clone.assert_not_called()

    def test_status_bridge_runs_inside_c_drive_without_host_z_mapping(self):
        support=self.env.state/'support'; support.mkdir(parents=True)
        probe=support/'steam-status.exe'; probe.write_bytes(b'MZ own status bridge')
        api=self.env.prefix/'drive_c/app/steam_api64.dll'; api.parent.mkdir(parents=True); api.write_bytes(b'official fixture')
        self.env.steam.parent.mkdir(parents=True)
        payload={'awiline_steam_status':1, 'client_module_loaded':True,'CreateSteamPipe_success':True,'SteamUser_available':True,'logged_on':True,'ticket':'never-copy'}
        result=Mock(stdout=json.dumps(payload).encode(),returncode=0)
        with patch('launcher.steam_environment.sys.platform','linux'), patch('launcher.steam_environment.subprocess.run',return_value=result) as run:
            state=self.env.status(api)
        self.assertEqual(run.call_args.args[0][1], 'C:\\awiline-support\\steam-status.exe')
        self.assertEqual((self.env.prefix/'drive_c/awiline-support/steam-status.exe').read_bytes(),probe.read_bytes())
        self.assertNotIn('ticket',state)

    def test_cancel_reaps_crash_handler_created_during_game_shutdown(self):
        fake=Mock(); fake.poll.return_value=None
        selector=Mock(); selector.select.side_effect=KeyboardInterrupt
        calls=[]
        fake.wait.side_effect=lambda **kwargs: calls.append('parent_exited')
        def reap(view):
            self.assertEqual(view,self.source)
            self.assertIn('parent_exited',calls)
            calls.append('reap')
            if calls.count('reap') == 1:
                raise RuntimeError('Owned Wine processes remain after cleanup: [late handler]')
        with patch('launcher.steam_environment.subprocess.Popen',return_value=fake), patch('launcher.steam_environment.selectors.DefaultSelector',return_value=selector), patch('launcher.steam_environment.os.killpg'), patch('launcher.steam_environment.reap_detached',side_effect=reap):
            with self.assertRaises(KeyboardInterrupt): run_game(['/wine','Game.exe'],{},self.source,lambda event:None)
        self.assertEqual(calls.count('reap'),2)

    def test_explicit_shutdown_refuses_active_games(self):
        self.env.prefix.mkdir(parents=True)
        (self.env.prefix / 'drive_c/awiline-games/a').mkdir(parents=True)
        with patch('launcher.steam_environment.owned_processes', return_value={3: {'command':'Game.exe'}}), patch('launcher.steam_environment.subprocess.run') as run:
            with self.assertRaises(RuntimeError): self.env.stop()
        run.assert_not_called()

if __name__ == '__main__': unittest.main()
