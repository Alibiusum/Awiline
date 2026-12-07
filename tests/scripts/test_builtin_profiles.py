"""Exact publisher-profile policy; synthetic files here never reach Wine."""
import base64
from contextlib import redirect_stdout
import copy
from datetime import datetime, timezone
import hashlib
import importlib
import io
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


class BuiltinProfileTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('launcher.profiles'), 'built-in resolver is missing')
        self.p = importlib.import_module('launcher.profiles')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.folder = self.root / 'app'
        self.folder.mkdir()
        self.exe = self.folder / 'hello.exe'
        self.exe.write_bytes(b'opaque fixture, not executed')
        (self.folder / 'data.bin').write_bytes(b'launch-critical sibling')
        self.host = {'architecture': 'arm64', 'macos': '26.6.2', 'os_build': '25G83', 'hardware_model': 'Mac14,2'}
        self.profile = {'id': 'hello-x64-v1', 'kind': 'baseline_stdout',
            'entrypoint': 'hello.exe', 'arguments': [], 'input_sha256': self.p.tree_identity(self.folder),
            'runtime': {'id': 'wine-11.0-rosetta', 'version': 'wine-11.0', 'tree_sha256': 'a' * 64},
            'host': self.host, 'timeout_seconds': 12,
            'oracle': {'schema_version': 1, 'kind': 'stdout_bytes', 'expected_base64': base64.b64encode(b'expected\r\n').decode()},
            'verification': {'verified_at': '2026-11-06T00:00:00+00:00', 'evidence_sha256': 'b' * 64,
                'source': 'tests/pe-smoke/hello.c', 'source_sha256': 'c' * 64,
                'scope': 'exact stdout of the harmless console fixture',
                'limitations': ['No GUI or game compatibility claim'], 'license': 'not declared in repository'}}
        self.catalog = {'schema_version': 1, 'revision': '2026-11-06.1', 'profiles': [self.profile]}

    def resolve(self, catalog=None, arguments=()):
        with patch.object(self.p, 'host_identity', return_value=self.host), \
             patch.object(self.p, 'runtime_identity', return_value={'id': 'wine-11.0-rosetta', 'tree_sha256': 'a' * 64}), \
             patch.object(self.p, 'utc_now', return_value=datetime(2026, 11, 6, 12, tzinfo=timezone.utc)):
            return self.p.resolve(self.catalog if catalog is None else catalog, self.root, self.folder, self.exe, arguments)

    def test_exact_match_and_evidence_age(self):
        profile, receipt = self.resolve()
        self.assertEqual(profile['id'], self.profile['id'])
        self.assertEqual(receipt['status'], 'EXACT_MATCH')
        self.assertEqual(receipt['evidence_age_seconds'], 43200)

    def test_sibling_bytes_and_membership_mismatch(self):
        (self.folder / 'data.bin').write_bytes(b'updated')
        self.assertIsNone(self.resolve()[0])
        (self.folder / 'data.bin').write_bytes(b'launch-critical sibling')
        (self.folder / 'extra.dll').write_bytes(b'new')
        self.assertIsNone(self.resolve()[0])

    def test_runtime_host_entrypoint_and_arguments_are_exact(self):
        for change in [lambda p: p['runtime'].update(tree_sha256='d' * 64),
                       lambda p: p['host'].update(os_build='other'),
                       lambda p: p.update(entrypoint='launcher.exe'),
                       lambda p: p.update(arguments=['--different'])]:
            catalog = copy.deepcopy(self.catalog)
            change(catalog['profiles'][0])
            self.assertIsNone(self.resolve(catalog)[0])
        self.assertIsNone(self.resolve(arguments=['--extra'])[0])

    def test_ambiguous_match_is_not_applied(self):
        second = copy.deepcopy(self.profile)
        second['id'] = 'another-id'
        self.catalog['profiles'].append(second)
        self.assertIsNone(self.resolve()[0])

    def test_future_verification_is_unknown(self):
        self.profile['verification']['verified_at'] = '2027-01-01T00:00:00+00:00'
        profile, receipt = self.resolve()
        self.assertIsNone(profile)
        self.assertEqual(receipt['status'], 'CLOCK_UNCERTAIN')

    def test_catalog_cannot_express_commands_or_path_escape(self):
        for mutate in [lambda p: p.update(command='touch /tmp/no'),
                       lambda p: p.update(entrypoint='../outside.exe'),
                       lambda p: p.update(kind='shell'),
                       lambda p: p['oracle'].update(command='script'),
                       lambda p: p['runtime'].update(build='/arbitrary/runtime')]:
            data = copy.deepcopy(self.catalog)
            mutate(data['profiles'][0])
            with self.assertRaises(ValueError):
                self.p.validate_catalog(data)

    def test_links_and_identity_budget_are_refused(self):
        (self.folder / 'escape').symlink_to(self.root)
        with self.assertRaises(ValueError): self.p.tree_identity(self.folder)
        (self.folder / 'escape').unlink()
        with self.assertRaises(ValueError): self.p.tree_identity(self.folder, max_bytes=1)

    def test_builtin_resource_is_digest_pinned(self):
        catalog = self.root / 'builtin-profiles.json'
        catalog.write_text(json.dumps(self.catalog))
        with patch.object(self.p, 'RESOURCE', catalog):
            with self.assertRaises(ValueError): self.p.load_builtin()
            with patch.object(self.p, 'CATALOG_SHA256', hashlib.sha256(catalog.read_bytes()).hexdigest()):
                self.assertEqual(self.p.load_builtin()['revision'], '2026-11-06.1')
                catalog.write_text(catalog.read_text() + ' ')
                with self.assertRaises(ValueError): self.p.load_builtin()

    def test_packaged_resource_does_not_fall_back_to_checkout(self):
        cli = self.root / 'Awiline.app/Contents/Resources/awiline'
        cli.parent.mkdir(parents=True)
        cli.touch()
        with self.assertRaises(OSError): self.p.load_builtin(cli)

    def test_packaged_resource_uses_only_the_adjacent_catalog(self):
        cli = self.root / 'Awiline.app/Contents/Resources/awiline'
        cli.parent.mkdir(parents=True)
        cli.touch()
        target = cli.parent / 'builtin-profiles.json'
        target.write_text(json.dumps(self.catalog))
        with patch.object(self.p, 'CATALOG_SHA256', hashlib.sha256(target.read_bytes()).hexdigest()):
            self.assertEqual(self.p.load_builtin(cli)['revision'], self.catalog['revision'])

    def test_product_only_reports_verified_after_current_oracle_and_guards(self):
        from launcher.product import main
        for outcome, expected in [('VERIFIED_SUCCESS', 'verified_launch'), ('UNKNOWN', 'launch_unverified')]:
            result = {'completed': True, 'errors': [], 'outcome': outcome,
                'registration': {'profile_precheck': 'MATCHED', 'profile_postcheck': 'MATCHED'},
                'baseline': {'failure': {'failure_class': 'UNKNOWN'}, 'exit_code': 0, 'timed_out': False}}
            stream = io.StringIO()
            with patch.object(self.p, 'resolve', return_value=(self.profile, {'status': 'EXACT_MATCH'})), \
                 patch('doctor.engine.run_program', return_value=result) as execute, redirect_stdout(stream):
                code = main(['--repository-root', str(self.root), '--cli', '/unused/awiline',
                             '--bottle', 'game-12345678-1234-1234-1234-123456789abc', str(self.exe)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(stream.getvalue().splitlines()[-1])['status'], expected)
            self.assertEqual(execute.call_args.kwargs['builtin_profile']['id'], self.profile['id'])

    def test_engine_guard_mismatch_never_uses_the_profile_oracle_or_retries(self):
        result, executions = self.guarded_run([False])
        self.assertTrue(result.completed, result.errors)
        self.assertEqual(result.outcome.value, 'UNKNOWN')
        self.assertEqual(result.baseline.verification['status'], 'UNAVAILABLE')
        self.assertEqual(executions, 1)

    def test_post_execution_drift_invalidates_passing_oracle(self):
        result, executions = self.guarded_run([True, False])
        self.assertEqual(result.outcome.value, 'UNKNOWN')
        self.assertEqual(result.baseline.verification['status'], 'UNAVAILABLE')
        self.assertEqual(executions, 1)

    def test_selected_wine_path_must_be_the_hashed_build(self):
        runtime = {'runtime_id': 'wine-11.0-rosetta', 'wine_version': 'wine-11.0', 'wine_path': '/other-build/wine'}
        with patch.object(self.p, 'resolve', return_value=(self.profile, {})):
            self.assertFalse(self.p.matches_run(self.profile, self.root, self.folder, self.exe, [], runtime))

    def test_lookup_inspection_timeout_falls_back_once(self):
        from launcher.product import main
        result = {'completed': True, 'errors': [], 'outcome': 'UNKNOWN',
                  'baseline': {'failure': {'failure_class': 'UNKNOWN'}, 'exit_code': 0}}
        stream = io.StringIO()
        with patch.object(self.p, 'resolve', side_effect=subprocess.TimeoutExpired('inspection', 5)), \
             patch('doctor.engine.run_program', return_value=result) as execute, redirect_stdout(stream):
            code = main(['--repository-root', str(self.root), '--cli', '/unused/awiline',
                         '--bottle', 'game-12345678-1234-1234-1234-123456789abc', str(self.exe)])
        self.assertEqual(code, 0)
        event = json.loads(stream.getvalue().splitlines()[-1])
        self.assertEqual(event['profile_resolution']['status'], 'UNAVAILABLE')
        self.assertEqual(event['status'], 'launch_unverified')
        execute.assert_called_once()

    def test_guard_inspection_timeout_withholds_oracle_and_executes_once(self):
        result, executions = self.guarded_run([subprocess.TimeoutExpired('inspection', 5)])
        self.assertTrue(result.completed, result.errors)
        self.assertEqual(result.outcome.value, 'UNKNOWN')
        self.assertEqual(executions, 1)

    def test_post_guard_timeout_invalidates_oracle_without_retry(self):
        result, executions = self.guarded_run([True, subprocess.TimeoutExpired('inspection', 5)])
        self.assertTrue(result.completed, result.errors)
        self.assertEqual(result.outcome.value, 'UNKNOWN')
        self.assertEqual(executions, 1)

    def test_runtime_native_inspection_receives_aggregate_budgets(self):
        with patch.object(self.p, 'tree_identity', return_value='a' * 64), \
             patch('doctor.benchmark.runtime_dependencies', return_value=[]) as inspect:
            self.p.runtime_identity(self.root, 'wine-11.0-rosetta')
        self.assertIn('deadline', inspect.call_args.kwargs)
        self.assertEqual(inspect.call_args.kwargs['max_entries'], 30000)

    def test_empty_stdout_cannot_be_a_readiness_oracle(self):
        self.profile['oracle']['expected_base64'] = ''
        with self.assertRaises(ValueError): self.p.validate_catalog(self.catalog)

    def test_native_inspection_stops_before_tool_call_when_budget_is_exhausted(self):
        from doctor.benchmark import runtime_dependencies
        build = self.root / 'runtime'
        build.mkdir()
        (build / 'wine').write_bytes(b'not executed or inspected')
        for limits in [{'deadline': time.monotonic() - 1}, {'max_entries': 0}, {'max_binaries': 0}]:
            with patch('doctor.benchmark.subprocess.run') as tool, self.assertRaises(ValueError):
                runtime_dependencies([build], **limits)
            tool.assert_not_called()

    def test_profile_guard_and_oracle_allow_scoped_verified_success(self):
        result, executions = self.guarded_run([True, True])
        self.assertTrue(result.completed, result.errors)
        self.assertEqual(result.outcome.value, 'VERIFIED_SUCCESS')
        self.assertEqual(result.registration['profile_postcheck'], 'MATCHED')
        self.assertEqual(executions, 1)

    def guarded_run(self, observations):
        from doctor.engine import run_program
        from doctor.manifests import DEFAULT_POLICY
        from doctor.models import RunRecord, EnvironmentFingerprint
        output = self.root / 'guarded'
        runtime = {'runtime_id': 'wine-11.0-rosetta', 'wine_version': 'wine-11.0', 'wine_path': '/unused/wine'}
        manifest = SimpleNamespace(runtime_id='wine-11.0-rosetta', features={'x64': True})
        catalog = {'default_runtime': 'wine-11.0-rosetta', 'policy': DEFAULT_POLICY,
                   'runtimes': [{'id': 'wine-11.0-rosetta'}]}
        legacy = Mock()
        legacy.analyze_pe.return_value = {'architecture': 'x64'}

        def seed(*args):
            prefix = output / 'seed/prefix'
            app = prefix / 'drive_c/doctor-input'
            app.mkdir(parents=True)
            return prefix, app / 'hello.exe', []

        def clone(source, destination):
            prefix = destination / 'prefix'
            (prefix / 'drive_c/doctor-input').mkdir(parents=True)
            return prefix

        def normalized(raw, directory, oracle, *args):
            verification = {'status': 'PASS', 'kind': 'stdout_bytes'} if oracle else {'status': 'UNAVAILABLE'}
            return RunRecord('baseline', {}, runtime, EnvironmentFingerprint('a', 'unused'), exit_code=0,
                             verification=verification)

        legacy.clone_prefix.side_effect = clone
        with patch('doctor.engine.load_catalog', return_value=catalog), \
             patch('doctor.engine.runtime_manifests', return_value=[manifest]), \
             patch('doctor.engine.runtime_record', return_value=runtime), \
             patch('doctor.engine.legacy', return_value=legacy), \
             patch('doctor.engine.code_identity', return_value={}), \
             patch('doctor.engine.symbol_tools', return_value={}), \
             patch('doctor.engine.make_seed', side_effect=seed), \
             patch('doctor.engine.normalized', side_effect=normalized), \
             patch('doctor.engine.reap_detached', return_value={'complete': True, 'remaining': {}}), \
             patch.object(self.p, 'matches_run', side_effect=observations):
            result = run_program(self.exe, repository_root=self.root, output=output, app_root=self.folder,
                                 baseline_only=True, builtin_profile=self.profile)
        self.assertEqual(result.retries, [])
        return result, legacy.execute.call_count


if __name__ == '__main__':
    unittest.main()
