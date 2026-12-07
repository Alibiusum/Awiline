"""Unregistered input must never enter the persistent repair pipeline."""
from contextlib import redirect_stdout
import inspect
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from doctor.engine import run_program
from launcher import product


class BaselineLaunchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.app = self.root / 'input'
        self.app.mkdir()
        self.exe = self.app / 'program.exe'
        self.exe.write_bytes(b'MZ synthetic; never executed')
        self.game = 'game-12345678-1234-1234-1234-123456789abc'

    def invoke(self, result):
        stream = io.StringIO()
        with patch('launcher.product.launch', side_effect=AssertionError('unknown input entered persistent repair')), \
             patch('doctor.engine.run_program', return_value=result) as diagnose, \
             redirect_stdout(stream):
            code = product.main(['--repository-root', str(self.root), '--cli', '/unused/awiline',
                                 '--bottle', self.game, str(self.exe), '--', 'literal argument'])
        return code, json.loads(stream.getvalue().splitlines()[-1]), diagnose

    def test_doctor_exposes_explicit_one_baseline_mode(self):
        self.assertIn('baseline_only', inspect.signature(run_program).parameters)

    def test_unregistered_exit_zero_stays_unverified_and_does_not_create_bottle(self):
        result = {'completed': True, 'errors': [], 'outcome': 'UNKNOWN',
                  'baseline': {'failure': {'failure_class': 'UNKNOWN'}, 'exit_code': 0,
                               'timed_out': False, 'verification': {'status': 'UNAVAILABLE'}}}
        code, event, diagnose = self.invoke(result)
        self.assertEqual(code, 0)
        self.assertEqual(event['status'], 'launch_unverified')
        self.assertEqual(event['outcome'], 'UNKNOWN')
        diagnose.assert_called_once()
        self.assertTrue(diagnose.call_args.kwargs['baseline_only'])
        self.assertEqual(diagnose.call_args.kwargs['arguments'], ['literal argument'])
        self.assertEqual(diagnose.call_args.kwargs['app_root'], self.app)
        self.assertFalse((self.root / '.awiline-dev/state/bottles').exists())
        self.assertEqual(self.exe.read_bytes(), b'MZ synthetic; never executed')

    def test_cancelled_diagnostic_is_not_an_internal_failure(self):
        code, event, _ = self.invoke({'completed': False, 'errors': ['Cancelled; cleanup requested.'],
                                     'outcome': 'UNKNOWN', 'baseline': None})
        self.assertEqual(code, 130)
        self.assertEqual(event['status'], 'cancelled')

    def test_terminal_evidence_is_not_verified_or_universally_unsupported(self):
        code, event, _ = self.invoke({'completed': True, 'errors': [], 'outcome': 'UNKNOWN',
            'baseline': {'failure': {'failure_class': 'MISSING_DEPENDENCY'}, 'exit_code': 53,
                         'timed_out': False, 'verification': {'status': 'UNAVAILABLE'}}})
        self.assertEqual(code, 20)
        self.assertEqual(event['status'], 'compatibility_problem')
        self.assertEqual(event['outcome'], 'UNKNOWN')

    def test_linked_companion_is_refused_without_execution(self):
        (self.app / 'outside').symlink_to(self.root)
        code, event, diagnose = self.invoke({})
        self.assertEqual(code, 23)
        self.assertEqual(event['status'], 'needs_user')
        diagnose.assert_not_called()

    def test_fifo_input_is_refused_without_execution(self):
        import os
        self.exe.unlink()
        os.mkfifo(self.exe)
        code, event, diagnose = self.invoke({})
        self.assertEqual(code, 23)
        self.assertEqual(event['status'], 'needs_user')
        diagnose.assert_not_called()

    def test_incomplete_diagnostic_is_infrastructure_failure(self):
        code, event, _ = self.invoke({'completed': False, 'errors': ['RuntimeError: cleanup failed'],
                                     'outcome': 'UNKNOWN', 'baseline': None})
        self.assertEqual(code, 21)
        self.assertEqual(event['status'], 'internal_failure')

    def test_scan_byte_and_entry_budgets_refuse_before_execution(self):
        for name, limit in [('MAX_BYTES', 1), ('MAX_ENTRIES', 0), ('MAX_EXE_BYTES', 1)]:
            with self.subTest(budget=name), patch('launcher.baseline.' + name, limit):
                code, event, diagnose = self.invoke({})
                self.assertEqual(code, 23)
                self.assertEqual(event['status'], 'needs_user')
                self.assertIsNone(event['report'])
                diagnose.assert_not_called()

    def test_repeat_keeps_prior_evidence_and_new_input_unregistered(self):
        result = {'completed': True, 'errors': [], 'outcome': 'UNKNOWN',
                  'baseline': {'failure': {'failure_class': 'UNKNOWN'}, 'exit_code': 0}}
        _, first, _ = self.invoke(result)
        previous = Path(first['report']).read_bytes()
        _, second, _ = self.invoke(result)
        self.assertNotEqual(first['report'], second['report'])
        self.assertEqual(Path(first['report']).read_bytes(), previous)
        self.assertFalse((self.root / '.awiline-dev/state/bottles').exists())


class BaselineEngineTests(unittest.TestCase):
    def test_one_baseline_never_loads_or_selects_repair_providers(self):
        from doctor.manifests import DEFAULT_POLICY
        from doctor.models import RunRecord, EnvironmentFingerprint, FailureEvidence, Outcome
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / 'input'
            folder.mkdir()
            exe = folder / 'app.exe'
            exe.write_bytes(b'never executed')
            output = root / 'result'
            catalog = {'policy': DEFAULT_POLICY, 'default_runtime': 'baseline',
                       'runtimes': [{'id': 'baseline'}, {'id': 'unavailable-alternative'}],
                       'providers_root': '/missing/providers', 'graphics_catalog': '/missing/graphics',
                       'graphics_provider': '/missing/provider', 'managed_provider': '/missing/mono'}
            manifest = SimpleNamespace(runtime_id='baseline', features={'x64': True})
            record = RunRecord('baseline', {}, {}, EnvironmentFingerprint('a', 'inventory.json'),
                failure=FailureEvidence('MISSING_DEPENDENCY', missing_components=['fixture.dll']), exit_code=53)
            v1 = Mock()
            v1.analyze_pe.return_value = {'architecture': 'x64'}
            v1.load_providers.side_effect = AssertionError('repair provider was loaded')

            def seed(*args):
                prefix = output / 'seed/prefix'
                prefix.mkdir(parents=True)
                return prefix, prefix / 'app.exe', []

            def clone(source, destination):
                prefix = destination / 'prefix'
                prefix.mkdir(parents=True)
                return prefix

            v1.clone_prefix.side_effect = clone
            with patch('doctor.engine.infer_source', side_effect=AssertionError('standalone input inherited an enclosing prefix')), \
                 patch('doctor.engine.load_catalog', return_value=catalog), \
                 patch('doctor.engine.runtime_manifests', return_value=[manifest]) as manifests, \
                 patch('doctor.engine.runtime_record', return_value={'wine_path': '/unused/wine'}), \
                 patch('doctor.engine.legacy', return_value=v1), \
                 patch('doctor.engine.code_identity', return_value={}), \
                 patch('doctor.engine.symbol_tools', return_value={}), \
                 patch('doctor.engine.make_seed', side_effect=seed), \
                 patch('doctor.engine.normalized', return_value=record), \
                 patch('doctor.engine.reap_detached', return_value={'complete': True, 'remaining': {}}), \
                 patch('doctor.engine.load_eligible_graphics_provider', side_effect=AssertionError('graphics acquisition called')), \
                 patch('doctor.engine.candidates_for', side_effect=AssertionError('candidate selection called')):
                result = run_program(exe, repository_root=root, output=output, app_root=folder, baseline_only=True)
            self.assertTrue(result.completed, result.errors)
            self.assertEqual(result.outcome, Outcome.UNKNOWN)
            self.assertEqual(result.candidate_status, 'BASELINE_ONLY')
            self.assertEqual(result.registration['execution_mode'], 'BASELINE_ONLY')
            self.assertEqual(manifests.call_args.args[0]['runtimes'], [{'id': 'baseline'}])
            v1.execute.assert_called_once()
            v1.load_providers.assert_not_called()
            self.assertEqual(result.retries, [])
            self.assertIsNone(result.selected)


if __name__ == '__main__':
    unittest.main()
