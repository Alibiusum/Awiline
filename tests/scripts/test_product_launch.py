"""Product orchestration and real filesystem promotion with synthetic games."""
import copy
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher.product import launch, compatibility_failure, confirm_graphics_repair, changed_game_logs, main
from launcher.product import run_native
import launcher.product as product
from launcher.promotion import promote
from doctor.graphics_provider import USER_GRAPHICS_REPORT
from doctor.isolation import fingerprint


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        # Product imports require 2 GiB free; these synthetic tests do not copy a real game.
        disk = shutil.disk_usage(self.root)
        free_space = patch('launcher.product.shutil.disk_usage', return_value=disk._replace(free=3 * 1024 ** 3))
        free_space.start()
        self.addCleanup(free_space.stop)
        self.id = 'game-12345678-1234-1234-1234-123456789abc'
        self.bottle = self.root / '.awiline-dev/state/bottles' / self.id
        self.app = self.root / 'input'
        self.app.mkdir()
        self.exe = self.app / 'Unrelated.exe'
        self.exe.write_bytes(b'MZ synthetic')
        self.calls, self.events, self.diagnoses = [], [], 0
        self.outcome = 'PROGRESSED'
        self.ordinary_success = False

    def native(self, cli, args, directory, emit):
        self.calls.append(args)
        directory.mkdir(parents=True, exist_ok=True)
        if args[:2] == ['bottle', 'create']:
            (self.bottle / 'prefix/drive_c').mkdir(parents=True)
            (self.bottle / 'prefix/drive_c/original').write_text('untouched')
            (self.bottle / 'state').write_text('ready\n')
            (self.bottle / 'metadata.conf').write_text('schema_version=1\nid=' + self.id +
                '\nruntime_id=wine-11.0-rosetta\nprefix_mode=wow64\nbootstrap_addons=disabled_during_bootstrap\n')
            return 0
        self.assertEqual(args[:3], ['launch', '--bottle', self.id])
        self.assertEqual(Path(args[3]), self.exe)
        self.assertTrue((self.bottle / 'prefix/drive_c/awiline-app' / self.exe.name).is_file())
        repaired = ((self.bottle / 'prefix/.doctor-managed.json').exists()
                    or (self.bottle / 'awiline-support/graphics/provider.json').is_file())
        (directory / 'stderr.log').write_text('' if repaired or self.ordinary_success else 'err:mscoree:CLRRuntimeInfo_GetRuntimeHost Wine Mono is not installed\n')
        (directory / 'stdout.log').write_text('')
        return 0 if repaired or self.ordinary_success else 53

    def doctor(self, executable, **kwargs):
        self.diagnoses += 1
        self.assertTrue(str(executable).startswith(str(self.bottle / 'prefix')))
        output = kwargs['output']
        output.mkdir()
        before = fingerprint(self.bottle / 'prefix', output / 'source-before.json')
        retry_dir = output / 'retry-0'
        retry_dir.mkdir()
        shutil.copytree(self.bottle / 'prefix', retry_dir / 'prefix', symlinks=True)
        receipt = {'status': 'PASS', 'provider': 'synthetic-mono', 'installed_files': {}}
        (retry_dir / 'prefix/.doctor-managed.json').write_text(json.dumps(receipt))
        (retry_dir / 'cleanup.json').write_text('{"complete":true,"remaining":{}}')
        self.assertFalse((self.bottle / 'prefix/.doctor-managed.json').exists())
        self.assertEqual(before.sha256, fingerprint(self.bottle / 'prefix', output / 'source-after.json').sha256)
        result = dict(schema_version=2, completed=True, errors=[], source_unchanged=True,
            source_after={'sha256': before.sha256}, outcome=self.outcome,
            selected='managed:synthetic-mono' if self.outcome in ('PROGRESSED', 'VERIFIED_SUCCESS') else None,
            candidates=[dict(id='managed:synthetic-mono', kind='managed_provider', payload={'validated': True})],
            comparisons=[dict(candidate='managed:synthetic-mono', run_id='retry-0', outcome=self.outcome)],
            baseline={'failure': {'failure_class': 'MANAGED_BOOTSTRAP'}, 'duration_seconds': 1},
            registration={'timeout_seconds': 24, 'catalog': {'policy': {'minimum_progress_seconds': 5}}},
            retries=[dict(id='retry-0', runtime={'id': 'wine-11.0-rosetta'},
                failure={'failure_class': 'UNKNOWN', 'signatures': []}, incidents=[], limitations=[],
                exit_code=None, signal=None, timed_out=True, duration_seconds=24,
                verification={'status': 'UNAVAILABLE'})])
        (output / 'report.json').write_text(json.dumps(result))
        self.result, self.doctor_output = result, output
        return result

    def run_product(self, suffix='first', **extra):
        return launch(self.root, Path('/synthetic/awiline'), self.id, self.exe,
                      self.root / suffix, native=self.native, diagnose=self.doctor,
                      emit=self.events.append, quiesce=lambda bottle, root: None, **extra)

    def test_success_skips_doctor(self):
        self.ordinary_success = True
        self.assertEqual(self.run_product()['status'], 'launched')
        self.assertEqual(self.diagnoses, 0)

    def test_delayed_graphics_crash_after_running_enters_isolated_repair(self):
        def failed_after_running(cli, args, directory, emit):
            if args[:2] == ['bottle', 'create']:
                return self.native(cli, args, directory, emit)
            directory.mkdir(parents=True)
            (directory / 'stdout.log').write_text('')
            (directory / 'stderr.log').write_text('')
            if directory.name == 'promoted':
                emit('running')
                return 0
            log = self.bottle / 'prefix/drive_c/users/test/AppData/LocalLow/Studio/Game/Player.log'
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text('d3d11: failed to create device and context (80004005).\n'
                           'Failed to initialize graphics.\nInitializeEngineGraphics failed\n')
            emit('running')
            return 0  # Wine can exit successfully after the game crashes.
        result = launch(self.root, Path('/synthetic/awiline'), self.id, self.exe,
                        self.root / 'delayed-crash', native=failed_after_running,
                        diagnose=self.doctor, emit=self.events.append,
                        quiesce=lambda bottle, root: None)
        self.assertEqual(result['status'], 'repaired_progressed')
        self.assertEqual(self.diagnoses, 1)
        self.assertTrue((self.bottle / 'repair.json').is_file())

    def test_rotated_copy_of_previous_failure_does_not_trigger_repair(self):
        self.ordinary_success = True
        self.assertEqual(self.run_product()['status'], 'launched')
        log = self.bottle / 'prefix/drive_c/users/test/Game/Player.log'
        log.parent.mkdir(parents=True)
        log.write_text('d3d11: failed to create device and context (80004005).\n'
                       'Failed to initialize graphics.\n')
        def rotate_only(cli, args, directory, emit):
            directory.mkdir(parents=True)
            (directory / 'stdout.log').write_text('')
            (directory / 'stderr.log').write_text('')
            shutil.copyfile(log, log.with_name('Player-prev.log'))
            return 0
        result = launch(self.root, Path('/synthetic/awiline'), self.id, self.exe,
                        self.root / 'rotated', native=rotate_only,
                        diagnose=self.doctor, quiesce=lambda bottle, root: None)
        self.assertEqual(result['status'], 'launched')
        self.assertEqual(self.diagnoses, 0)

    def test_appended_benign_line_does_not_revive_old_graphics_failure(self):
        self.ordinary_success = True
        self.assertEqual(self.run_product()['status'], 'launched')
        log = self.bottle / 'prefix/drive_c/users/test/Game/Player.log'
        log.parent.mkdir(parents=True)
        log.write_text('d3d11: failed to create device and context (80004005).\n'
                       'Failed to initialize graphics.\n')
        def append_only(cli, args, directory, emit):
            directory.mkdir(parents=True)
            (directory / 'stdout.log').write_text('')
            (directory / 'stderr.log').write_text('')
            with log.open('a') as stream:
                stream.write('Next launch started normally.\n')
            return 0
        result = launch(self.root, Path('/synthetic/awiline'), self.id, self.exe,
                        self.root / 'appended', native=append_only,
                        diagnose=self.doctor, quiesce=lambda bottle, root: None)
        self.assertEqual(result['status'], 'launched')
        self.assertEqual(self.diagnoses, 0)

    def test_rewritten_game_log_can_report_new_graphics_failure(self):
        prefix = self.root / 'rewritten-prefix'
        log = prefix / 'drive_c/users/test/Game/Player.log'
        log.parent.mkdir(parents=True)
        log.write_text('Previous launch completed.\n')
        before = product.game_log_snapshot(prefix)
        log.write_text('d3d11: failed to create device and context (80004005).\n'
                       'Failed to initialize graphics.\n')
        sources = changed_game_logs(prefix, before)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]['freshness'], 'REPLACED_IN_LAUNCH')
        self.assertTrue(product.terminal_failure(sources))

    def test_log_only_crash_after_running_stops_hung_native(self):
        self.ordinary_success = True
        self.assertEqual(self.run_product()['status'], 'launched')
        log = self.bottle / 'prefix/drive_c/users/test/Game/Player.log'
        helper = self.root / 'fake-cli-log-crash'
        helper.write_text('#!' + sys.executable + '\nimport pathlib,sys,time\n'
                          'time.sleep(5.2)\n'
                          'path=pathlib.Path(' + repr(str(log)) + ')\n'
                          'path.parent.mkdir(parents=True,exist_ok=True)\n'
                          'path.write_text("d3d11: failed to create device and context (80004005).\\n"'
                          '                "Failed to initialize graphics.\\n")\n'
                          'time.sleep(30)\n')
        helper.chmod(0o755)
        stopped = []
        def no_repair(*args, **kwargs):
            self.diagnoses += 1
            return {'completed': False, 'errors': ['synthetic stop']}
        started = time.monotonic()
        result = launch(self.root, helper, self.id, self.exe, self.root / 'log-only-crash',
                        diagnose=no_repair, emit=self.events.append,
                        quiesce=lambda bottle, root: stopped.append(bottle))
        self.assertLess(time.monotonic() - started, 13)
        self.assertEqual(result['status'], 'internal_failure')
        self.assertIn('running', self.events)
        self.assertIn('diagnosing', self.events)
        self.assertEqual(stopped, [self.bottle])

    def test_unhandled_crash_stops_hung_native_and_clears_running_status(self):
        helper = self.root / 'fake-cli'
        helper.write_text('#!' + sys.executable + '\nimport sys,time\n'
                          'time.sleep(5.2)\n'
                          'sys.stderr.write("wine: Unhandled access violation at address 0000000140001000\\n")\n'
                          'sys.stderr.flush()\n'
                          'time.sleep(30)\n')
        helper.chmod(0o755)
        started = time.monotonic()
        result = run_native(helper, ['launch'], self.root / 'hung-native', self.events.append)
        self.assertIn('running', self.events)
        self.assertNotEqual(result, 0)
        self.assertLess(time.monotonic() - started, 12)

    def test_cancelled_running_launch_quiesces_bottle(self):
        self.ordinary_success = True
        self.assertEqual(self.run_product()['status'], 'launched')
        stopped = []
        def interrupted_native(cli, args, directory, emit):
            emit('running')
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            launch(self.root, Path('/synthetic/awiline'), self.id, self.exe,
                   self.root / 'interrupted-running', native=interrupted_native,
                   quiesce=lambda bottle, root: stopped.append(bottle))
        self.assertEqual(stopped, [self.bottle])

    def test_crash_monitor_reads_only_new_output_after_large_log(self):
        self.assertTrue(hasattr(product, 'crash_marker_since'))
        log = self.root / 'large-stderr.log'
        log.write_bytes(b'x' * 2_100_000)
        found, offset, suffix = product.crash_marker_since(log, 0, b'')
        self.assertFalse(found)
        self.assertEqual(offset, 2_100_000)
        self.assertLessEqual(len(suffix), 64)
        with log.open('ab') as stream:
            stream.write(b'\nwine: Unhandled access violation at address 0000000140001000\n')
        found, offset, suffix = product.crash_marker_since(log, offset, suffix)
        self.assertTrue(found)
        self.assertEqual(offset, log.stat().st_size)

    def test_changed_game_evidence_has_an_aggregate_memory_bound(self):
        prefix = self.root / 'large-prefix'
        logs = prefix / 'drive_c/users/test/Game'
        logs.mkdir(parents=True)
        for n in range(14):
            (logs / ('log-%02d.log' % n)).write_bytes(b'x' * 1_000_000)
        sources = changed_game_logs(prefix, {})
        self.assertLessEqual(sum(len(s['text']) for s in sources), 12_000_000)

    def test_unchanged_game_logs_are_not_reopened_for_each_probe(self):
        prefix = self.root / 'unchanged-prefix'
        logs = prefix / 'drive_c/users/test/Game'
        logs.mkdir(parents=True)
        for index in range(120):
            (logs / ('log-%03d.log' % index)).write_text('Previous launch completed.\n' * 100)
        before = product.game_log_snapshot(prefix)
        with patch('launcher.product.open_regular', wraps=product.open_regular) as opened:
            for _ in range(3):
                self.assertEqual(changed_game_logs(prefix, before), [])
        self.assertEqual(opened.call_count, 0, 'Unchanged logs must need metadata checks only')

    def test_periodic_probe_caches_observed_logs_and_final_evidence_stays_complete(self):
        self.assertTrue(hasattr(product, 'game_log_probe'))
        prefix = self.root / 'observed-prefix'
        log = prefix / 'drive_c/users/test/Game/Player.log'
        log.parent.mkdir(parents=True)
        log.write_text('Previous launch completed.\n')
        before = product.game_log_snapshot(prefix)
        probe = product.game_log_probe(prefix, before)
        with log.open('a') as stream:
            stream.write('Next launch started normally.\n')
        self.assertFalse(probe())
        with patch('launcher.product.open_regular', wraps=product.open_regular) as opened:
            self.assertFalse(probe())
        self.assertEqual(opened.call_count, 0)
        # A complete final report still includes earlier benign output.
        self.assertIn('Next launch started normally.', changed_game_logs(prefix, before)[0]['text'])
        with log.open('a') as stream:
            stream.write('d3d11: failed to create device and context (80004005).\n'
                         'Failed to initialize graphics.\n')
        self.assertTrue(probe())

    def test_probe_detects_rewrite_with_restored_mtime_and_rotation(self):
        self.assertTrue(hasattr(product, 'game_log_probe'))
        prefix = self.root / 'rotation-prefix'
        log = prefix / 'drive_c/users/test/Game/Player.log'
        log.parent.mkdir(parents=True)
        failure = 'd3d11: failed to create device and context (80004005).\nFailed to initialize graphics.\n'
        log.write_text('x' * len(failure))
        before = product.game_log_snapshot(prefix)
        probe = product.game_log_probe(prefix, before)
        original = log.stat()
        log.write_text(failure)
        os.utime(log, ns=(original.st_atime_ns, original.st_mtime_ns))
        self.assertTrue(probe())
        log.unlink()
        log.write_text(failure + 'Rotated log.\n')
        self.assertTrue(probe())
        log.unlink()
        outside = self.root / 'outside.log'
        outside.write_text(failure)
        log.symlink_to(outside)
        self.assertFalse(probe())

    def test_periodic_probe_does_not_forget_logs_deferred_by_source_limit(self):
        self.assertTrue(hasattr(product, 'game_log_probe'))
        prefix = self.root / 'many-new-prefix'
        logs = prefix / 'drive_c/users/test/Game'
        logs.mkdir(parents=True)
        probe = product.game_log_probe(prefix, {})
        for index in range(65):
            (logs / ('log-%03d.log' % index)).write_text('Next launch started normally.\n')
        (logs / 'log-064.log').write_text('d3d11: failed to create device and context (80004005).\n'
                                          'Failed to initialize graphics.\n')
        self.assertFalse(probe())
        self.assertTrue(probe())

    def test_large_existing_game_log_reads_only_new_bytes(self):
        prefix = self.root / 'large-existing-prefix'
        log = prefix / 'drive_c/users/test/Game/Player.log'
        log.parent.mkdir(parents=True)
        log.write_bytes(b'x' * 2_100_000)
        before = product.game_log_snapshot(prefix)
        with log.open('ab') as stream:
            stream.write(b'\nd3d11: failed to create device and context (80004005).\n'
                         b'Failed to initialize graphics.\n')
        sources = changed_game_logs(prefix, before)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]['freshness'], 'APPENDED')
        self.assertLess(len(sources[0]['text']), 200)
        self.assertTrue(product.terminal_failure(sources))

    def test_progress_promotes_and_second_launch_reuses_without_install(self):
        result = self.run_product()
        self.assertEqual(result['status'], 'repaired_progressed')
        self.assertEqual(self.diagnoses, 1)
        metadata = json.loads((self.bottle / 'repair.json').read_text())
        self.assertEqual(metadata['outcome'], 'PROGRESSED')
        self.assertTrue((Path(metadata['rollback_bottle']) / 'prefix/drive_c/original').is_file())
        self.assertFalse((Path(metadata['rollback_bottle']) / 'prefix/.doctor-managed.json').exists())
        self.assertEqual(self.run_product('second')['status'], 'launched')
        self.assertEqual(self.diagnoses, 1)
        self.assertEqual(sum(c[:2] == ['bottle','create'] for c in self.calls), 1)
        self.assertEqual(self.exe.read_bytes(), b'MZ synthetic')
        self.assertTrue(all('Duck' not in str(c) for c in self.calls))

    def test_promoted_failure_does_not_rerun_doctor(self):
        self.assertEqual(self.run_product()['status'], 'repaired_progressed')
        self.assertEqual(self.diagnoses, 1)
        def failed_native(cli, args, directory, emit):
            directory.mkdir(parents=True)
            (directory / 'stdout.log').write_text('')
            (directory / 'stderr.log').write_text('err:mscoree:CLRRuntimeInfo_GetRuntimeHost Wine Mono is not installed\n')
            return 53
        result = launch(self.root, Path('/synthetic/awiline'), self.id, self.exe,
                        self.root / 'after-repair-failure', native=failed_native,
                        diagnose=self.doctor, quiesce=lambda bottle, root: None)
        self.assertEqual(result['status'], 'compatibility_problem')
        self.assertEqual(self.diagnoses, 1)

    def test_repaired_bottle_crash_quiesces_and_finishes_compatibility_problem(self):
        self.assertEqual(self.run_product()['status'], 'repaired_progressed')
        stopped = []
        events = []
        def crashed_native(cli, args, directory, emit):
            directory.mkdir(parents=True)
            (directory / 'stdout.log').write_text('')
            (directory / 'stderr.log').write_text(
                'wine: Unhandled access violation at address 0000000140001000\n')
            emit('running')
            emit('crashed')
            return 70
        result = launch(self.root, Path('/synthetic/awiline'), self.id, self.exe,
                        self.root / 'repaired-crash', native=crashed_native,
                        diagnose=self.doctor, emit=events.append,
                        quiesce=lambda bottle, root: stopped.append(bottle))
        self.assertEqual(result['status'], 'compatibility_problem')
        self.assertEqual(stopped, [self.bottle])
        self.assertEqual(self.diagnoses, 1)
        self.assertEqual(events, ['launching', 'running'])

    def test_unknown_and_failed_repairs_leave_source_untouched(self):
        for outcome in ('UNKNOWN', 'SAME_FAILURE', 'DIFFERENT_FAILURE', 'REGRESSED'):
            self.outcome = outcome
            self.assertEqual(self.run_product(outcome)['status'], 'compatibility_problem')
            self.assertFalse((self.bottle / 'repair.json').exists())
            self.assertFalse((self.bottle / 'prefix/.doctor-managed.json').exists())

    def prepared(self):
        self.ordinary_success = True
        self.run_product()
        self.doctor(self.bottle / 'prefix/drive_c/awiline-app' / self.exe.name, output=self.root / 'doctor')

    def prepared_graphics(self):
        self.prepared()
        result, output = self.result, self.doctor_output
        retry = output / 'retry-0'
        (retry / 'prefix/.doctor-managed.json').unlink()
        dxvk_files = []
        for windows in ('system32', 'syswow64'):
            for name in ('d3d11.dll', 'd3d10core.dll'):
                target = retry / 'prefix/drive_c/windows' / windows / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(('synthetic ' + windows + name).encode())
                dxvk_files.append({'name': name, 'path':str(target.relative_to(retry / 'prefix')),
                                   'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
        support = retry / 'awiline-support/graphics'
        (support / 'moltenvk').mkdir(parents=True)
        library = support / 'moltenvk/libMoltenVK.dylib'
        library.write_bytes(b'synthetic self-contained MoltenVK')
        library_hash = hashlib.sha256(library.read_bytes()).hexdigest()
        metadata = {'schema_version':1, 'provider_id':'graphics:dxvk-macos-moltenvk',
            'moltenvk_version':'1.4.2', 'moltenvk_sha256':library_hash,
            'dxvk_version':'1.10.3-20230507-async', 'dll_overrides':'d3d11=n;d3d10core=n',
            'moltenvk_source':'https://github.com/KhronosGroup/MoltenVK/tree/v1.4.2',
            'moltenvk_license':'Apache-2.0',
            'moltenvk_license_source':'https://github.com/KhronosGroup/MoltenVK/blob/v1.4.2/LICENSE',
            'dxvk_source':'https://github.com/Gcenx/DXVK-macOS/releases/tag/v1.10.3-20230507-repack',
            'dxvk_license':'zlib/libpng',
            'dxvk_license_source':'https://github.com/doitsujin/dxvk/blob/v1.10.3/LICENSE',
            'dxvk_files':dxvk_files}
        (support / 'provider.json').write_text(json.dumps(metadata))
        (support / 'runtime.conf').write_text('schema_version=1\ndll_overrides=' + metadata['dll_overrides']
            + '\nmoltenvk_sha256=' + library_hash + '\n')
        result.update(selected='graphics:dxvk-macos-moltenvk', outcome='PROGRESSED')
        result['candidates'] = [dict(id=result['selected'], kind='graphics_provider', payload={
            **{k:v for k,v in metadata.items() if k != 'dxvk_files'}, 'validated':True})]
        result['comparisons'] = [dict(candidate=result['selected'], run_id='retry-0', outcome='PROGRESSED')]
        result['baseline']['failure']['failure_class'] = 'GRAPHICS_INIT'
        result['retries'][0]['graphics'] = {'d3d11_feature_level':'11_0'}
        result['retries'][0]['duration_seconds'] = 24
        self.result = result

    def test_graphics_progress_copies_support_and_second_launch_reuses_it(self):
        self.prepared_graphics()
        source_hash = fingerprint(self.bottle / 'prefix', self.root / 'source-hash.json').sha256
        repair = promote(self.bottle, self.result, self.doctor_output)
        support = self.bottle / 'awiline-support/graphics'
        provider = json.loads((support / 'provider.json').read_text())
        self.assertEqual(provider['provider_id'], 'graphics:dxvk-macos-moltenvk')
        self.assertEqual(repair['graphics_provider']['moltenvk_version'], '1.4.2')
        self.assertEqual(hashlib.sha256((support / 'moltenvk/libMoltenVK.dylib').read_bytes()).hexdigest(),
                         provider['moltenvk_sha256'])
        self.assertTrue((support / 'runtime.conf').is_file())
        self.assertTrue((Path(repair['rollback_bottle']) / 'prefix/drive_c/original').is_file())
        self.assertEqual(self.run_product('graphics-second')['status'], 'launched')
        self.assertEqual(self.diagnoses, 1)
        self.assertEqual(fingerprint(Path(repair['rollback_bottle']) / 'prefix',
                                     self.root / 'rollback-hash.json').sha256, source_hash)

    def test_graphics_progress_rejects_missing_capability_or_bad_hash(self):
        self.prepared_graphics()
        data = copy.deepcopy(self.result)
        del data['retries'][0]['graphics']['d3d11_feature_level']
        with self.assertRaisesRegex(ValueError, 'D3D11 capability'):
            promote(self.bottle, data, self.doctor_output)
        library = self.doctor_output / 'retry-0/awiline-support/graphics/moltenvk/libMoltenVK.dylib'
        library.write_bytes(b'changed after retry')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            promote(self.bottle, self.result, self.doctor_output)
        self.assertFalse((self.bottle / 'repair.json').exists())
        self.assertTrue((self.bottle / 'prefix/drive_c/original').is_file())

    def test_acquired_graphics_rejects_missing_license_before_promotion(self):
        self.prepared_graphics()
        acquisition = {'patch_source':'https://example.invalid/patch',
                       'moltenvk_url':'https://example.invalid/moltenvk',
                       'dxvk_url':'https://example.invalid/dxvk',
                       'dxvk_archive_sha256':'a' * 64}
        self.result['candidates'][0]['payload']['acquisition'] = acquisition
        support = self.doctor_output / 'retry-0/awiline-support/graphics'
        metadata_path = support / 'provider.json'
        metadata = json.loads(metadata_path.read_text())
        metadata.update(moltenvk_patch_source=acquisition['patch_source'],
                        moltenvk_download_url=acquisition['moltenvk_url'],
                        dxvk_download_url=acquisition['dxvk_url'],
                        dxvk_archive_sha256=acquisition['dxvk_archive_sha256'])
        metadata_path.write_text(json.dumps(metadata))
        with self.assertRaisesRegex(ValueError, 'license'):
            promote(self.bottle, self.result, self.doctor_output)
        self.assertFalse((self.bottle / 'repair.json').exists())
        shutil.copytree(Path(__file__).resolve().parents[2] / 'doctor/licenses', support / 'licenses')
        repair = promote(self.bottle, self.result, self.doctor_output)
        self.assertEqual(repair['graphics_provider']['moltenvk_patch_source'], acquisition['patch_source'])
        self.assertTrue((self.bottle / 'awiline-support/graphics/licenses/MoltenVK-LICENSE').is_file())
        self.assertEqual(self.run_product('acquired-second')['status'], 'launched')

    def test_user_report_keeps_unknown_baseline_and_defers_promotion(self):
        self.prepared_graphics()
        self.result['baseline']['failure']['failure_class'] = 'UNKNOWN'
        self.result['registration']['user_report'] = USER_GRAPHICS_REPORT
        self.result['registration']['source_bottle_id'] = self.id
        native_calls = len(self.calls)
        source_hash = fingerprint(self.bottle / 'prefix', self.root / 'user-source-before.json').sha256

        def reported_doctor(executable, **kwargs):
            self.assertEqual(kwargs['user_report'], USER_GRAPHICS_REPORT)
            shutil.copytree(self.doctor_output, kwargs['output'])
            return self.result

        with patch.object(self, 'doctor', side_effect=reported_doctor):
            result = self.run_product('reported', user_report=USER_GRAPHICS_REPORT)
        self.assertEqual(result['status'], 'awaiting_visual_confirmation')
        self.assertEqual(len(self.calls), native_calls, 'reported repair must skip the ordinary game launch')
        self.assertFalse((self.bottle / 'repair.json').exists())
        self.assertEqual(fingerprint(self.bottle / 'prefix', self.root / 'user-source-after.json').sha256, source_hash)
        with self.assertRaisesRegex(ValueError, 'visual confirmation'):
            promote(self.bottle, self.result, self.root / 'reported/doctor')
        repair = promote(self.bottle, self.result, self.root / 'reported/doctor',
                         visual_confirmation={'attribution': 'USER', 'graphics_output': 'PLAYABLE_3D'})
        self.assertEqual(repair['visual_confirmation']['graphics_output'], 'PLAYABLE_3D')
        self.assertIn('user confirmed', repair['acceptance'])

    def test_unreported_unknown_graphics_stays_unpromoted(self):
        self.prepared_graphics()
        self.result['baseline']['failure']['failure_class'] = 'UNKNOWN'
        self.result['registration']['user_report'] = None
        with self.assertRaises(ValueError):
            promote(self.bottle, self.result, self.doctor_output,
                    visual_confirmation={'attribution': 'USER', 'graphics_output': 'PLAYABLE_3D'})

    def test_confirm_pending_graphics_repair_promotes_only_its_report(self):
        self.prepared_graphics()
        self.result['baseline']['failure']['failure_class'] = 'UNKNOWN'
        self.result['registration']['user_report'] = USER_GRAPHICS_REPORT
        self.result['registration']['source_bottle_id'] = self.id
        run_id = 'a' * 32
        output = self.root / '.awiline-dev/product/runs' / run_id
        output.mkdir(parents=True)
        shutil.copytree(self.doctor_output, output / 'doctor')
        (output / 'doctor/report.json').write_text(json.dumps(self.result))
        (output / 'result.json').write_text(json.dumps({
            'status':'awaiting_visual_confirmation',
            'doctor_report':str(output / 'doctor/report.json')}))
        with self.assertRaisesRegex(ValueError, 'pending'):
            confirm_graphics_repair(self.root, self.id, 'b' * 32, self.exe,
                                    quiesce=lambda bottle, root: None)
        self.assertFalse((self.bottle / 'repair.json').exists())
        outcome = confirm_graphics_repair(self.root, self.id, run_id, self.exe,
                                          quiesce=lambda bottle, root: None)
        self.assertEqual(outcome['status'], 'repair_promoted')
        self.assertEqual(outcome['repair']['visual_confirmation']['graphics_output'], 'PLAYABLE_3D')
        self.assertTrue((self.bottle / 'awiline-support/graphics/moltenvk/libMoltenVK.dylib').is_file())
        self.assertEqual(self.run_product('confirmed-second')['status'], 'launched')

    def test_confirm_cli_reports_missing_pending_run_cleanly(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(['--repository-root', str(self.root), '--cli', '/synthetic/awiline',
                         '--bottle', self.id, '--confirm-graphics-run', 'b' * 32, str(self.exe)])
        self.assertEqual(code, 21)
        self.assertEqual(json.loads(output.getvalue())['status'], 'internal_failure')

    def test_rejects_unsafe_progress(self):
        self.prepared()
        original = copy.deepcopy(self.result)
        mutations = [
            lambda r: r.update(source_unchanged=False),
            lambda r: r.update(completed=False),
            lambda r: r.update(errors=['cleanup failed']),
            lambda r: r.update(selected=None),
            lambda r: r['candidates'][0]['payload'].update(validated=False),
            lambda r: r['retries'][0].update(timed_out=False, exit_code=0),
            lambda r: r['retries'][0].update(signal=11),
            lambda r: r['retries'][0].update(duration_seconds=2),
            lambda r: r['retries'][0]['failure'].update(signatures=['new blocker']),
            lambda r: r['retries'][0]['incidents'].append({'disposition':'TERMINAL'}),
            lambda r: r['retries'][0]['limitations'].append('INCOMPLETE_EVIDENCE: truncated'),
            lambda r: r['comparisons'][0].update(run_id='../elsewhere'),
            lambda r: r['candidates'][0].update(kind='graphics'),
        ]
        for mutation in mutations:
            data = copy.deepcopy(original)
            mutation(data)
            with self.subTest(mutation=mutation):
                with self.assertRaises(ValueError):
                    promote(self.bottle, data, self.doctor_output)
                self.assertFalse((self.bottle / 'repair.json').exists())

    def test_failed_atomic_swap_preserves_previous_bottle(self):
        self.prepared()
        with patch('launcher.promotion.exchange', side_effect=OSError('injected swap failure')):
            with self.assertRaises(OSError):
                promote(self.bottle, self.result, self.doctor_output)
        self.assertEqual((self.bottle / 'prefix/drive_c/original').read_text(), 'untouched')
        self.assertFalse((self.bottle / 'prefix/.doctor-managed.json').exists())
        self.assertTrue((self.doctor_output / 'retry-0/prefix/.doctor-managed.json').is_file())

    def test_interrupt_at_atomic_commit_preserves_promoted_and_rollback_bottles(self):
        self.prepared()
        from launcher.promotion import exchange
        def interrupted_exchange(left, right):
            exchange(left, right)
            signal.raise_signal(signal.SIGINT)
        with patch('launcher.promotion.exchange', side_effect=interrupted_exchange):
            with self.assertRaises(KeyboardInterrupt):
                promote(self.bottle, self.result, self.doctor_output)
        repair = json.loads((self.bottle / 'repair.json').read_text())
        self.assertTrue((self.bottle / 'prefix/.doctor-managed.json').is_file())
        self.assertEqual((Path(repair['rollback_bottle']) / 'prefix/drive_c/original').read_text(), 'untouched')

    def test_outer_group_cancellation_reaches_native_cleanup(self):
        child = self.root / 'native.py'
        marker, cleaned = self.root / 'started', self.root / 'cleaned'
        child.write_text('import signal, time\nfrom pathlib import Path\n'
                         + 'def clean(s, f):\n    Path(' + repr(str(cleaned)) + ').touch()\n    raise SystemExit(0)\n'
                         + 'signal.signal(signal.SIGINT, clean)\nPath(' + repr(str(marker)) + ').touch()\ntime.sleep(30)\n')
        supervisor = ('from launcher.product import run_native\nfrom pathlib import Path\nimport signal\n'
                      'def stop(s, f):\n    raise KeyboardInterrupt()\n'
                      'signal.signal(signal.SIGTERM, stop)\n'
                      + 'run_native(Path(' + repr(sys.executable) + '), [' + repr(str(child)) + '], Path('
                      + repr(str(self.root / 'native-log')) + '), lambda _:None)\n')
        process = subprocess.Popen([sys.executable, '-B', '-c', supervisor], start_new_session=True,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 5
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(marker.exists())
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=5)
            self.assertTrue(cleaned.exists(), 'native helper must receive SIGINT to clean its Wine prefix')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    def test_changed_source_and_incomplete_cleanup_rejected(self):
        self.prepared()
        (self.doctor_output / 'retry-0/cleanup.json').write_text('{"complete":false}')
        with self.assertRaises(ValueError):
            promote(self.bottle, self.result, self.doctor_output)
        (self.doctor_output / 'retry-0/cleanup.json').write_text('{"complete":true,"remaining":{}}')
        (self.bottle / 'prefix/drive_c/original').write_text('concurrent change')
        with self.assertRaises(ValueError):
            promote(self.bottle, self.result, self.doctor_output)

    def test_game_identity_cannot_be_rebound_to_other_input(self):
        self.ordinary_success = True
        self.run_product()
        self.exe = self.app / 'Other.exe'
        self.exe.write_bytes(b'MZ other')
        with self.assertRaises(ValueError):
            self.run_product('other')

    def test_import_refuses_host_symlinks(self):
        (self.app / 'host-link').symlink_to(Path.home())
        with self.assertRaises(ValueError):
            self.run_product()

    def test_failed_import_can_be_retried_without_overwriting_existing_data(self):
        self.ordinary_success = True
        with patch('launcher.product.sanitize', side_effect=OSError('injected import failure')):
            with self.assertRaises(OSError):
                self.run_product()
        self.assertFalse((self.bottle / 'product.json').exists())
        self.assertEqual(self.run_product('recovered')['status'], 'launched')

    def test_import_cannot_recursively_copy_its_own_bottle_storage(self):
        self.exe = self.root / 'TopLevel.exe'
        self.exe.write_bytes(b'MZ synthetic')
        with self.assertRaises(ValueError):
            self.run_product()

    def test_new_prefix_is_stopped_before_import_or_sanitization(self):
        stopped = []
        self.ordinary_success = True
        launch(self.root, Path('/synthetic/awiline'), self.id, self.exe, self.root / 'stopping',
               native=self.native, diagnose=self.doctor,
               quiesce=lambda bottle, root: stopped.append((bottle / 'product.json').exists()))
        self.assertEqual(stopped, [False])

    def test_failed_initial_creation_is_retained_outside_the_live_bottle(self):
        native = self.native
        def failed_create(cli, args, directory, emit):
            code = native(cli, args, directory, emit)
            if args[:2] == ['bottle', 'create']:
                (self.bottle / 'state').write_text('broken\n')
                return 5
            return code
        with patch.object(self, 'native', side_effect=failed_create):
            with self.assertRaises(RuntimeError):
                self.run_product()
        self.assertFalse(self.bottle.exists())
        retained = list((self.root / '.awiline-dev/state/failed-initializations').glob('*/prefix/drive_c/original'))
        self.assertEqual(len(retained), 1)
        self.ordinary_success = True
        self.assertEqual(self.run_product('after-bootstrap-failure')['status'], 'launched')


    def test_running_session_nonzero_exit_is_not_compatibility_failure(self):
        native = self.native

        def running_then_exit(cli, args, directory, emit):
            if args[:2] == ['bottle', 'create']:
                return native(cli, args, directory, emit)

            self.calls.append(args)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / 'stdout.log').write_text('')
            (directory / 'stderr.log').write_text('')
            emit('running')
            return 255

        with patch.object(self, 'native', side_effect=running_then_exit):
            result = self.run_product()

        self.assertEqual(result['status'], 'launched')
        self.assertEqual(result['exit_code'], 255)
        self.assertTrue(result['session_reached_running'])
        self.assertEqual(self.diagnoses, 0)

    def test_running_session_with_mono_failure_still_runs_doctor(self):
        native = self.native

        def running_then_mono_failure(cli, args, directory, emit):
            code = native(cli, args, directory, emit)
            if directory.name == 'ordinary':
                emit('running')
            return code

        with patch.object(self, 'native', side_effect=running_then_mono_failure):
            result = self.run_product()

        self.assertEqual(result['status'], 'repaired_progressed')
        self.assertEqual(self.diagnoses, 1)

    def test_running_session_with_wined3d_probe_warning_skips_doctor(self):
        native = self.native

        def running_with_probe_warning(cli, args, directory, emit):
            if args[:2] == ['bottle', 'create']:
                return native(cli, args, directory, emit)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / 'stdout.log').write_text('')
            (directory / 'stderr.log').write_text(
                '0020:0024:fixme:winediag:wined3d_select_feature_level '
                'None of the requested D3D feature levels is supported on this GPU '
                'with the current shader backend.\n')
            emit('running')
            return 255

        with patch.object(self, 'native', side_effect=running_with_probe_warning):
            result = self.run_product()

        self.assertEqual(result['status'], 'launched')
        self.assertEqual(self.diagnoses, 0)

    def test_repaired_running_session_nonzero_exit_remains_successful_repair(self):
        native = self.native
        promoted_calls = 0

        def repair_then_running_exit(cli, args, directory, emit):
            nonlocal promoted_calls

            if args[:2] == ['bottle', 'create']:
                return native(cli, args, directory, emit)

            if directory.name == 'ordinary':
                return native(cli, args, directory, emit)

            if directory.name == 'promoted':
                promoted_calls += 1
                directory.mkdir(parents=True, exist_ok=True)
                (directory / 'stdout.log').write_text('')
                (directory / 'stderr.log').write_text('')
                emit('running')
                return 255

            return native(cli, args, directory, emit)

        with patch.object(self, 'native', side_effect=repair_then_running_exit):
            result = self.run_product()

        self.assertEqual(result['status'], 'repaired_progressed')
        self.assertEqual(result['exit_code'], 255)
        self.assertEqual(promoted_calls, 1)
        self.assertEqual(self.diagnoses, 1)

    def test_promoted_launch_keeps_cancel_and_infrastructure_distinct(self):
        native = self.native
        def cancelled(cli, args, directory, emit):
            code = native(cli, args, directory, emit)
            return 130 if directory.name == 'promoted' else code
        with patch.object(self, 'native', side_effect=cancelled):
            self.assertEqual(self.run_product()['status'], 'cancelled')

    def test_failure_detection_keeps_infrastructure_separate(self):
        folder = self.root / 'logs'
        folder.mkdir()
        (folder / 'stderr.log').write_text('error[BottleNotReady]: not ready\nWine Mono is not installed')
        (folder / 'stdout.log').write_text('')
        self.assertFalse(compatibility_failure(folder))
        (folder / 'stderr.log').write_text('Wine Mono is not installed')
        self.assertTrue(compatibility_failure(folder))
        (folder / 'stderr.log').write_text('arbitrary app error')
        self.assertFalse(compatibility_failure(folder))

    def test_game_log_error_token_does_not_hide_direct_graphics_failure(self):
        folder = self.root / 'logs-with-game'
        folder.mkdir()
        (folder / 'stdout.log').write_text('')
        (folder / 'stderr.log').write_text('')
        source = {'path':'game.log', 'text': 'error[game]: graphics startup\n'
                  'd3d11: failed to create device and context (80004005).\n'
                  'Failed to initialize graphics.\n', 'ownership':'FRESH_SCOPED_FILE',
                  'origin':'fresh_artifact', 'freshness':'NEW'}
        self.assertTrue(compatibility_failure(folder, [source]))


if __name__ == '__main__':
    unittest.main()
