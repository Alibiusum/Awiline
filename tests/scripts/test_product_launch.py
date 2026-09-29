"""Product orchestration and real filesystem promotion with synthetic games."""
import copy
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
from launcher.product import launch, compatibility_failure
from launcher.promotion import promote
from doctor.isolation import fingerprint


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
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
        self.assertEqual(args[:3], ['run', '--bottle', self.id])
        self.assertTrue(Path(args[5]).is_file())
        repaired = (self.bottle / 'prefix/.doctor-managed.json').exists()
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


if __name__ == '__main__':
    unittest.main()
