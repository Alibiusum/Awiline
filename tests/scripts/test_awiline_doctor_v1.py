import importlib.util
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/awiline-doctor-v1.py"


def pe_bytes(machine=0x14c):
    data = bytearray(1536)
    data[:2] = b'MZ'
    struct.pack_into('<I', data, 0x3c, 0x80)
    data[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', data, 0x84, machine, 1, 0, 0, 0, 224, 0)
    struct.pack_into('<H', data, 0x98, 0x10b)
    struct.pack_into('<I', data, 0x98 + 28, 0x400000)
    struct.pack_into('<I', data, 0x98 + 60, 512)
    struct.pack_into('<I', data, 0x98 + 92, 16)
    for index, rva, size in [(1, 0x1000, 40), (13, 0x1100, 64), (14, 0x1200, 72)]:
        struct.pack_into('<II', data, 0x98 + 96 + index * 8, rva, size)
    section = 0x98 + 224
    struct.pack_into('<IIII', data, section + 8, 1024, 0x1000, 1024, 512)
    struct.pack_into('<IIIII', data, 512, 1, 0, 0, 0x1080, 1)
    data[640:651] = b'Engine.dll\0'
    struct.pack_into('<IIIIIIII', data, 768, 1, 0x1180, 0, 0, 0, 0, 0, 0)
    data[896:905] = b'Late.dll\0'
    return bytes(data)


def provider(name, components, arch='x86', requires=(), availability='local', version='1'):
    return {'id': name, 'architecture': arch, 'version': version, 'trusted': True,
            'availability': availability, 'source': 'https://example.org/source', 'license': 'MIT',
            'requires': list(requires), 'provides': list(components),
            'files': [{'component': c, 'path': c, 'sha256': 'a' * 64} for c in components]}


class DoctorV1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert SCRIPT.exists(), 'Doctor v1 implementation does not exist yet'
        spec = importlib.util.spec_from_file_location('doctor_v1', SCRIPT)
        cls.d = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.d
        spec.loader.exec_module(cls.d)

    def failure(self, *components):
        return {'failure_class': 'MISSING_DEPENDENCY', 'missing_components': list(components)}

    def test_pe_imports_delay_clr_arch_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'opaque.exe'
            p.write_bytes(pe_bytes())
            info = self.d.analyze_pe(p)
            self.assertEqual(info['architecture'], 'x86')
            self.assertEqual(info['imports'], ['engine.dll'])
            self.assertEqual(info['delay_imports'], ['late.dll'])
            self.assertTrue(info['clr_header'])
            p.write_bytes(b'not PE')
            with self.assertRaises(ValueError): self.d.analyze_pe(p)

    def test_loader_dependency_and_transitive_evidence(self):
        log = '00bc:err:module:import_dll Library ENGINE.dll (which is needed by L"C:\\bin\\opaque.exe") not found\n'
        log += '00c0:err:module:import_dll Library late.dll (which is needed by L"C:\\bin\\engine.dll") not found\n'
        result = self.d.diagnose(log, {'imports': ['engine.dll']})
        self.assertEqual(result['failure_class'], 'MISSING_DEPENDENCY')
        self.assertEqual(result['missing_components'], ['engine.dll', 'late.dll'])
        self.assertEqual(result['evidence'][1]['process_id'], '00c0')
        self.assertFalse(result['evidence'][1]['static_import'])

    def test_dynamic_loader_named_failure(self):
        result = self.d.diagnose('LoadLibrary("plugin.dll") failed: 126', {'imports': []})
        self.assertEqual(result['missing_components'], ['plugin.dll'])

    def test_unknown_and_static_imports_do_not_prove_absence(self):
        result = self.d.diagnose('unexplained exit 42', {'imports': ['kernel32.dll']})
        self.assertEqual(result['failure_class'], 'UNKNOWN')
        self.assertEqual(self.d.rank_provider_plans(result, 'x86', [provider('irrelevant', ['kernel32.dll'])]), [])

    def test_unnamed_dependency_failure_never_guesses_component(self):
        result = self.d.diagnose('LoadLibrary failed with 126', {'imports': ['kernel32.dll']})
        self.assertEqual(result['failure_class'], 'MISSING_DEPENDENCY')
        self.assertEqual(result['missing_components'], [])
        self.assertEqual(self.d.rank_provider_plans(result, 'x86', [provider('irrelevant', ['kernel32.dll'])]), [])

    def test_fingerprint_tracks_drive_mappings_and_wine_update_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            (prefix / 'dosdevices').mkdir()
            (prefix / 'dosdevices/c:').symlink_to('../drive_c')
            first = self.d.environment_fingerprint(prefix, {}, {})
            (prefix / '.update-timestamp').write_text('1')
            second = self.d.environment_fingerprint(prefix, {}, {})
            self.assertNotEqual(first['sha256'], second['sha256'])
            (prefix / 'dosdevices/z:').symlink_to('/')
            self.assertNotEqual(second['sha256'], self.d.environment_fingerprint(prefix, {}, {})['sha256'])

    def test_matching_architecture_and_minimal_mutation(self):
        catalog = [provider('wrong', ['engine.dll'], 'x64'),
                   provider('large', ['engine.dll', 'unrelated.dll']), provider('small', ['ENGINE.dll'])]
        plans = self.d.rank_provider_plans(self.failure('engine.dll'), 'x86', catalog)
        self.assertEqual(plans[0]['provider_ids'], ['small'])
        self.assertFalse(any('wrong' in p['provider_ids'] for p in plans))

    def test_transitive_provider_closure(self):
        catalog = [provider('engine', ['engine.dll'], requires=['base.dll']), provider('base', ['base.dll'])]
        plans = self.d.rank_provider_plans(self.failure('engine.dll'), 'x86', catalog)
        self.assertEqual(plans[0]['provider_ids'], ['base', 'engine'])

    def test_known_version_and_installed_preference(self):
        failure = {**self.failure('engine.dll'), 'required_versions': {'engine.dll': '1'}}
        catalog = [provider('new', ['engine.dll'], version='2'), provider('local', ['engine.dll']),
                   provider('installed', ['engine.dll'], availability='installed')]
        plans = self.d.rank_provider_plans(failure, 'x86', catalog)
        self.assertEqual(plans[0]['provider_ids'], ['installed'])
        self.assertFalse(any('new' in p['provider_ids'] for p in plans))

    def test_filename_and_path_independence(self):
        results = []
        for name in ['C:\\Games\\first.exe', 'C:\\elsewhere\\Opaque.exe']:
            result = self.d.diagnose(f'00bc:err:module:import_dll Library engine.dll (which is needed by L"{name}") not found', {})
            results.append(self.d.rank_provider_plans(result, 'x86', [provider('engine', ['engine.dll'])]))
        self.assertEqual(*results)

    def test_fingerprint_stable_but_state_and_overrides_matter(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            (prefix / 'system.reg').write_text('registry=old')
            (prefix / 'drive_c/app').mkdir(parents=True)
            (prefix / 'drive_c/app/test.exe').write_bytes(pe_bytes())
            first = self.d.environment_fingerprint(prefix, {'id': 'runtime'}, {'WINEDLLOVERRIDES': ''})
            self.assertEqual(first, self.d.environment_fingerprint(prefix, {'id': 'runtime'}, {'WINEDLLOVERRIDES': ''}))
            (prefix / 'system.reg').write_text('registry=new')
            self.assertNotEqual(first['sha256'], self.d.environment_fingerprint(prefix, {'id': 'runtime'}, {})['sha256'])
            a = self.d.environment_fingerprint(prefix, {}, {})
            b = self.d.environment_fingerprint(prefix, {}, {'WINEDLLOVERRIDES': 'engine=n'})
            self.assertNotEqual(a['sha256'], b['sha256'])

    def record(self, missing=(), exit_code=0, crashes=(), timeout=False):
        return {'failure': self.failure(*missing) if missing else {'failure_class': 'UNKNOWN', 'missing_components': []},
                'exit_code': exit_code, 'crash_artifacts': list(crashes), 'timed_out': timeout, 'duration_seconds': 1}

    def test_progress_and_functional_success_are_separate(self):
        result = self.d.compare_records(self.record(['engine.dll'], 53), self.record())
        self.assertEqual(result['compatibility'], 'PROGRESSED')
        self.assertEqual(result['functional'], 'UNVERIFIED')
        self.assertEqual(result['original_blocker'], 'ABSENT')

    def test_same_failure_new_blocker_and_regression(self):
        old = self.record(['engine.dll'], 53)
        self.assertEqual(self.d.compare_records(old, old)['compatibility'], 'SAME_FAILURE')
        self.assertEqual(self.d.compare_records(old, self.record(['other.dll'], 53))['compatibility'], 'PROGRESSED')
        self.assertEqual(self.d.compare_records(old, self.record([], 1, [{'signature': 'crash'}]))['compatibility'], 'DIFFERENT_FAILURE')
        self.assertEqual(self.d.compare_records(self.record(), self.record([], 1))['compatibility'], 'REGRESSED')

    def test_slow_unknown_failure_cannot_be_promoted_by_lifetime_or_window(self):
        old = self.record(['engine.dll'], 53)
        for code in (1, -11):
            candidate = {**self.record([], code), 'duration_seconds': 7, 'window_visible': True}
            self.assertEqual(self.d.compare_records(old, candidate)['compatibility'], 'DIFFERENT_FAILURE')

    def test_clone_rejects_nested_outgoing_link_in_external_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source'; source.mkdir()
            external = root / 'external'; external.mkdir()
            outside = root / 'private'; outside.mkdir()
            (source / 'userdata').symlink_to(external, target_is_directory=True)
            (external / 'nested').symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError): self.d.clone_prefix(source, root / 'sandbox')

    def test_child_provider_target_rejects_other_directory_and_architecture(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp); folder = prefix / 'drive_c/app'; folder.mkdir(parents=True)
            root = folder / 'parent.exe'; root.write_bytes(pe_bytes())
            child = folder / 'child.exe'; child.write_bytes(pe_bytes(0x8664))
            failure = {'evidence': [{'importing_module': r'C:\app\child.exe'}]}
            self.assertFalse(self.d.provider_target_eligibility(failure, prefix, root)['supported'])
            child.write_bytes(pe_bytes())
            self.assertTrue(self.d.provider_target_eligibility(failure, prefix, root)['supported'])
            (prefix / 'drive_c/other').mkdir(); child.rename(prefix / 'drive_c/other/child.exe')
            failure['evidence'][0]['importing_module'] = r'C:\other\child.exe'
            self.assertFalse(self.d.provider_target_eligibility(failure, prefix, root)['supported'])

    def test_payload_validation_rejects_hash_arch_and_path_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dll = root / 'engine.dll'; dll.write_bytes(pe_bytes())
            item = provider('valid', ['engine.dll'])
            item['files'][0]['sha256'] = self.d.sha256_file(dll)
            (root / 'provider.json').write_text(json.dumps(item))
            self.assertEqual(self.d.load_providers(root)[0]['id'], 'valid')
            item['architecture'] = 'x64'
            (root / 'provider.json').write_text(json.dumps(item))
            with self.assertRaises(ValueError): self.d.load_providers(root)
            item['architecture'] = 'x86'; item['files'][0]['path'] = '../engine.dll'
            (root / 'provider.json').write_text(json.dumps(item))
            with self.assertRaises(ValueError): self.d.load_providers(root)




class PrefixCleanupTests(unittest.TestCase):
    def test_already_stopped_prefix_is_not_an_experiment_failure(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location('doctor_v1_cleanup', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module;spec.loader.exec_module(module)
        env = {'WINEPREFIX':'/isolated/prefix'}
        with patch.object(module.subprocess, 'run', side_effect=[SimpleNamespace(returncode=1), SimpleNamespace(returncode=0)]) as run:
            module.stop_prefix_server(Path('/runtime/server/wineserver'), env)
        self.assertEqual([c.args[0][-1] for c in run.call_args_list], ['-k','-w'])
        self.assertTrue(all(c.kwargs['env'] == env for c in run.call_args_list))

    def test_wait_failure_is_not_suppressed(self):
        from unittest.mock import patch
        import subprocess
        spec = importlib.util.spec_from_file_location('doctor_v1_cleanup_failure', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module;spec.loader.exec_module(module)
        replies=[subprocess.CompletedProcess([],0),subprocess.CompletedProcess([],1)]
        with patch.object(module.subprocess,'run',side_effect=replies):
            with self.assertRaises(subprocess.CalledProcessError):
                module.stop_prefix_server(Path('/runtime/server/wineserver'), {'WINEPREFIX':'/isolated/prefix'})


if __name__ == '__main__':
    unittest.main()
