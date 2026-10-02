import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from doctor import graphics_provider
from doctor.models import Candidate, FailureEvidence, Incident, RunRecord, EnvironmentFingerprint, compare
from doctor.incidents import normalize_sources, primary_failure
from doctor.models import Outcome
from doctor.engine import candidates_for, candidate_gate, needs_graphics_provider, load_eligible_graphics_provider


class GraphicsProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.arch_patch = patch('doctor.graphics_provider.binary_architectures', return_value={'x86_64', 'arm64'})
        self.arch_patch.start()
        self.addCleanup(self.arch_patch.stop)
        self.manifest_path = self.root / 'provider.json'
        self.mvk = self.root / 'libMoltenVK.dylib'
        self.dxvk = self.root / 'dxvk'
        self.dxvk.mkdir()
        self.mvk.write_bytes(b'verified moltenvk')
        for architecture in ('x64', 'x86'):
            folder = self.dxvk / architecture
            folder.mkdir()
            for name in ('d3d11.dll', 'd3d10core.dll'):
                (folder / name).write_bytes((architecture + name).encode())
        self.manifest = {
            'schema_version': 1, 'provider_id': 'graphics:dxvk-macos-moltenvk',
            'dxvk_version': '1.10.3-20230507-async',
            'dxvk_source': 'https://github.com/Gcenx/DXVK-macOS/releases/tag/v1.10.3-20230507-repack',
            'dxvk_license': 'zlib/libpng',
            'dxvk_license_source': 'https://github.com/doitsujin/dxvk/blob/v1.10.3/LICENSE',
            'moltenvk_version': '1.4.2', 'moltenvk_source': 'https://github.com/KhronosGroup/MoltenVK/tree/v1.4.2',
            'moltenvk_license': 'Apache-2.0',
            'moltenvk_license_source': 'https://github.com/KhronosGroup/MoltenVK/blob/v1.4.2/LICENSE',
            'moltenvk_path': self.mvk.name,
            'moltenvk_sha256': self.sha(self.mvk),
            'host_architectures': ['x86_64', 'arm64'],
            'dxvk_files': [{'path': f'dxvk/{architecture}/{name}', 'name': name,
                            'architecture': architecture, 'sha256': self.sha(self.dxvk / architecture / name)}
                           for architecture in ('x64', 'x86')
                           for name in ('d3d11.dll', 'd3d10core.dll')],
            'dll_overrides': 'd3d11=n;d3d10core=n',
        }
        self.write_manifest()

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def sha(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def write_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest))

    def test_load_pins_hashes_provenance_and_dll_overrides(self):
        provider = graphics_provider.load(self.manifest_path)
        provider['guest_architecture'] = 'x64'
        self.assertEqual(provider['provider_id'], 'graphics:dxvk-macos-moltenvk')
        self.assertEqual(provider['moltenvk_sha256'], self.sha(self.mvk))
        self.assertEqual(provider['dll_overrides'], 'd3d11=n;d3d10core=n')
        self.assertTrue(provider['validated'])

    def test_load_rejects_changed_moltenvk_and_unsafe_override(self):
        self.mvk.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'MoltenVK.*SHA-256'):
            graphics_provider.load(self.manifest_path)
        self.manifest['moltenvk_sha256'] = self.sha(self.mvk)
        self.manifest['dll_overrides'] = 'd3d11=n;DYLD_LIBRARY_PATH=/tmp'
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'override'):
            graphics_provider.load(self.manifest_path)

    def test_load_rejects_artifact_missing_required_host_architecture(self):
        with patch('doctor.graphics_provider.binary_architectures', return_value={'arm64'}):
            with self.assertRaisesRegex(ValueError, 'x86_64 and arm64'):
                graphics_provider.load(self.manifest_path)

    def test_load_rejects_symlinked_manifest_and_payload(self):
        symlinked_manifest = self.root / 'provider-link.json'
        symlinked_manifest.symlink_to(self.manifest_path)
        with self.assertRaisesRegex(ValueError, 'manifest.*symlink'):
            graphics_provider.load(symlinked_manifest)
        entry = self.manifest['dxvk_files'][0]
        payload = self.manifest_path.parent / entry['path']
        linked_payload = payload.with_name('linked-' + payload.name)
        linked_payload.symlink_to(payload)
        entry['path'] = str(linked_payload)
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'non-symlink'):
            graphics_provider.load(self.manifest_path)

    def test_candidate_requires_direct_known_d3d11_capability_failure(self):
        incident = Incident('i0', 'GRAPHICS_INIT', 'log', 'log:1', 1, 'D3D11 device creation failed',
                            terminal=True, required_capability='D3D11_FEATURE_LEVEL_11_0',
            evidence={'direct': True}, ownership='CAPTURED_STREAM')
        incident.causal_role = 'PRIMARY'
        baseline = RunRecord('baseline', {'architecture': 'x64'}, {'features': {'vulkan': True}}, EnvironmentFingerprint('a', 'a'),
                             FailureEvidence('GRAPHICS_INIT'), incidents=[incident], primary_incident='i0')
        provider = graphics_provider.load(self.manifest_path)
        provider['guest_architecture'] = 'x64'
        runtime = {'id': 'wine-11.0-ft-vulkan', 'features': {'vulkan': True, 'x64': True, 'rosetta': True}}
        self.assertEqual(graphics_provider.candidate_for(baseline, provider, [runtime]).id,
                         'graphics:dxvk-macos-moltenvk')
        self.assertIsNone(graphics_provider.candidate_for(baseline, provider, []))
        incident.capability_inference = 'UNKNOWN'
        self.assertIsNone(graphics_provider.candidate_for(baseline, provider, [runtime]))

    def test_explicit_user_graphics_report_keeps_unknown_evidence_separate(self):
        baseline = RunRecord('baseline', {'architecture': 'x64'}, {}, EnvironmentFingerprint('a', 'a'),
                             FailureEvidence('UNKNOWN'), timed_out=True, duration_seconds=25)
        provider = graphics_provider.load(self.manifest_path)
        runtime = {'id': 'wine-11.0-ft-vulkan', 'features': {'vulkan': True, 'x64': True, 'rosetta': True}}
        report = {'attribution': 'USER', 'kind': 'graphics_output_broken'}
        self.assertIsNone(graphics_provider.candidate_for(baseline, provider, [runtime]))
        self.assertIsNone(graphics_provider.candidate_for(baseline, provider, [runtime],
                                                           {'attribution': 'AUTOMATIC', 'kind': 'graphics_output_broken'}))
        candidate = graphics_provider.candidate_for(baseline, provider, [runtime], report)
        self.assertEqual(candidate.kind, 'graphics_provider')
        self.assertEqual(baseline.failure.failure_class, 'UNKNOWN')
        self.assertIsNone(baseline.primary_incident)
        self.assertTrue(candidate_gate(baseline, candidate, user_report=report))
        self.assertFalse(candidate_gate(baseline, candidate))
        baseline.incidents.append(Incident('fatal', 'APPLICATION_FATAL', 'log', 'log:1', 1, 'fatal', terminal=True))
        self.assertIsNone(graphics_provider.candidate_for(baseline, provider, [runtime], report))

    def test_acquisition_waits_for_an_actionable_graphics_baseline(self):
        baseline = RunRecord('baseline', {'architecture': 'x64'}, {}, EnvironmentFingerprint('a', 'a'),
                             FailureEvidence('UNKNOWN'), timed_out=True, duration_seconds=25)
        report = graphics_provider.USER_GRAPHICS_REPORT
        self.assertFalse(needs_graphics_provider(baseline, None))
        self.assertTrue(needs_graphics_provider(baseline, report))
        baseline.verification = {'status': 'PASS'}
        baseline.exit_code = 0
        baseline.timed_out = False
        self.assertFalse(needs_graphics_provider(baseline, report))
        baseline.verification = {'status': 'UNAVAILABLE'}
        baseline.failure.failure_class = 'MISSING_DEPENDENCY'
        self.assertFalse(needs_graphics_provider(baseline, report))
        baseline.failure.failure_class = 'GRAPHICS_INIT'
        incident = Incident('graphics', 'GRAPHICS_INIT', 'wine.log', 'wine.log:1', 1,
                            'D3D11 device creation failed', terminal=True,
                            required_capability='D3D11_FEATURE_LEVEL_11_0', causal_role='PRIMARY')
        baseline.incidents = [incident]
        baseline.primary_incident = 'graphics'
        self.assertTrue(needs_graphics_provider(baseline, None))

    def test_orchestrator_skips_graphics_load_for_unrelated_and_unattributed_unknown(self):
        baseline = RunRecord('baseline', {'architecture': 'x64'}, {}, EnvironmentFingerprint('a', 'a'),
                             FailureEvidence('MISSING_DEPENDENCY'), timed_out=True, duration_seconds=25)
        catalog = {'graphics_provider': '/pinned/provider.json'}
        with patch('doctor.engine.graphics_provider_module.load', return_value={'validated': True}) as load:
            self.assertEqual(load_eligible_graphics_provider(catalog, baseline, None), (None, None))
            baseline.failure.failure_class = 'UNKNOWN'
            self.assertEqual(load_eligible_graphics_provider(catalog, baseline, None), (None, None))
            load.assert_not_called()
            self.assertEqual(load_eligible_graphics_provider(catalog, baseline,
                             graphics_provider.USER_GRAPHICS_REPORT)[0], {'validated': True})
            self.assertEqual(load.call_count, 1)
            incident = Incident('graphics', 'GRAPHICS_INIT', 'wine.log', 'wine.log:1', 1,
                                'D3D11 device creation failed', terminal=True,
                                required_capability='D3D11_FEATURE_LEVEL_11_0', causal_role='PRIMARY')
            baseline.failure.failure_class = 'GRAPHICS_INIT'
            baseline.incidents = [incident]
            baseline.primary_incident = 'graphics'
            self.assertEqual(load_eligible_graphics_provider(catalog, baseline, None)[0], {'validated': True})
            self.assertEqual(load.call_count, 2)

    def test_user_graphics_report_progress_needs_capability_and_sustained_retry(self):
        baseline = RunRecord('baseline', {'architecture': 'x64'}, {}, EnvironmentFingerprint('a', 'a'),
                             FailureEvidence('UNKNOWN'), timed_out=True, duration_seconds=25)
        retry = RunRecord('retry-0', {}, {}, EnvironmentFingerprint('b', 'b'),
                          FailureEvidence('UNKNOWN'), timed_out=True, duration_seconds=25)
        self.assertEqual(graphics_provider.user_report_progress(baseline, retry, 5), Outcome.UNKNOWN)
        retry.graphics['d3d11_feature_level'] = '11_0'
        self.assertEqual(graphics_provider.user_report_progress(baseline, retry, 5), Outcome.PROGRESSED)
        retry.duration_seconds = 2
        self.assertEqual(graphics_provider.user_report_progress(baseline, retry, 5), Outcome.UNKNOWN)
        retry.duration_seconds = 25
        retry.incidents.append(Incident('fatal', 'APPLICATION_FATAL', 'log', 'log:1', 1, 'fatal', terminal=True))
        self.assertEqual(graphics_provider.user_report_progress(baseline, retry, 5), Outcome.UNKNOWN)

    def test_d3d11_failure_is_direct_and_success_level_is_observed(self):
        source = {'path': 'wine.log', 'text': 'fatal: A D3D11-compatible GPU (Feature Level 11.0) is required',
                  'ownership': 'CAPTURED_STREAM'}
        incidents = normalize_sources([source], failed=True)
        primary = primary_failure(incidents)
        self.assertEqual(primary.category, 'GRAPHICS_INIT')
        self.assertEqual(primary.required_capability, 'D3D11_FEATURE_LEVEL_11_0')
        self.assertTrue(primary.terminal)
        observed = graphics_provider.observe_capability([{
            'path': 'd3d11.log', 'text': 'info: D3D11CoreCreateDevice: Using feature level D3D_FEATURE_LEVEL_11_0'}])
        self.assertEqual(observed['d3d11_feature_level'], '11_0')
        wined3d = normalize_sources([{'path':'wine.log', 'ownership':'CAPTURED_STREAM',
            'text':'0020:0024:fixme:dxgi:DXGID3D10CreateDevice Ignoring flags 0x21.\n'
                  '0020:0024:fixme:winediag:wined3d_select_feature_level None of the requested D3D feature levels is supported on this GPU with the current shader backend.'}],
            failed=True)
        self.assertTrue(any(i.category == 'GRAPHICS_INIT' and not i.terminal for i in wined3d))
        self.assertIsNone(primary_failure(wined3d))

    def test_d3d11_device_context_failure_requires_terminal_graphics_evidence(self):
        text = ('d3d11: failed to create device and context (80004005).\n'
                'Failed to initialize graphics.\n'
                'InitializeEngineGraphics failed\n')
        incidents = normalize_sources([{'path':'game.log', 'text':text,
                                        'ownership':'FRESH_SCOPED_FILE', 'origin':'fresh_artifact',
                                        'freshness':'NEW'}], failed=True)
        primary = primary_failure(incidents)
        self.assertIsNotNone(primary)
        self.assertEqual(primary.category, 'GRAPHICS_INIT')
        self.assertEqual(primary.required_capability, 'D3D11_FEATURE_LEVEL_11_0')
        self.assertIsNone(primary_failure(normalize_sources([{'path':'probe.log',
            'text':'d3d11: failed to create device and context (80004005).\nRenderer init OK\n',
            'ownership':'CAPTURED_STREAM'}], failed=False)))

    def test_graphics_progress_requires_observed_feature_level(self):
        old = RunRecord('baseline', {}, {}, EnvironmentFingerprint('a', 'a'),
                        FailureEvidence('GRAPHICS_INIT'), timed_out=False, duration_seconds=3)
        new = RunRecord('retry-0', {}, {}, EnvironmentFingerprint('b', 'b'),
                        FailureEvidence('UNKNOWN'), timed_out=True, duration_seconds=24)
        self.assertEqual(compare(old, new), Outcome.UNKNOWN)
        new.graphics['d3d11_feature_level'] = '11_0'
        self.assertEqual(compare(old, new), Outcome.PROGRESSED)
        new.incidents.append(Incident('i1', 'APPLICATION_FATAL', 'log', 'log:1', 1, 'fatal', terminal=True))
        self.assertEqual(compare(old, new), Outcome.UNKNOWN)

    def test_install_only_mutates_retry_and_sets_retry_scoped_environment(self):
        output = self.root / 'run'; retry = output / 'retry-0'; prefix = retry / 'prefix'
        seed = output / 'seed' / 'prefix'
        (seed / 'drive_c/app').mkdir(parents=True)
        (prefix / 'drive_c/app').mkdir(parents=True)
        executable = prefix / 'drive_c/app/game.exe'; executable.write_bytes(b'MZ')
        child = prefix / 'drive_c/app/Binaries/Win64/game-child.exe'
        child.parent.mkdir(parents=True)
        child.write_bytes(b'MZ child')
        build = self.root / 'wine-build'
        build.mkdir()
        (build / 'tools/wine').mkdir(parents=True)
        (build / 'tools/wine/wine').write_bytes(b'Wine executable')
        (build / 'wine').symlink_to('tools/wine/wine')
        for architecture, windows in (('x64', 'system32'), ('x86', 'syswow64')):
            wine_arch = 'x86_64-windows' if architecture == 'x64' else 'i386-windows'
            for name in ('d3d11.dll', 'd3d10core.dll'):
                builtin = build / 'dlls' / name[:-4] / wine_arch / name
                builtin.parent.mkdir(parents=True, exist_ok=True)
                builtin.write_bytes(('wine builtin ' + architecture + name).encode())
                for base in (seed, prefix):
                    target = base / 'drive_c/windows' / windows / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(builtin.read_bytes())
        provider = graphics_provider.load(self.manifest_path)
        provider['guest_architecture'] = 'x64'
        env, receipt = graphics_provider.install(provider, prefix, executable, retry,
                                                 baseline_wine_path=build / 'wine')
        self.assertEqual(Path(env['DYLD_LIBRARY_PATH']),
                         (retry / 'awiline-support/graphics/moltenvk').resolve())
        self.assertEqual(env['WINEDLLOVERRIDES'], 'd3d11=n;d3d10core=n')
        self.assertTrue((retry / 'awiline-support/graphics/moltenvk/libMoltenVK.dylib').is_file())
        self.assertIn('Apache License', (retry / 'awiline-support/graphics/licenses/MoltenVK-LICENSE').read_text())
        self.assertIn('zlib/libpng license', (retry / 'awiline-support/graphics/licenses/DXVK-LICENSE').read_text())
        self.assertEqual(len(receipt['dxvk_files']), 4)
        self.assertEqual((prefix / 'drive_c/windows/system32/d3d11.dll').read_bytes(),
                         (self.dxvk / 'x64/d3d11.dll').read_bytes())
        self.assertEqual((prefix / 'drive_c/windows/syswow64/d3d11.dll').read_bytes(),
                         (self.dxvk / 'x86/d3d11.dll').read_bytes())
        self.assertFalse((executable.parent / 'd3d11.dll').exists())
        self.assertEqual(receipt['moltenvk_sha256'], provider['moltenvk_sha256'])
        self.assertEqual((seed / 'drive_c/windows/system32/d3d11.dll').read_bytes(),
                         (build / 'dlls/d3d11/x86_64-windows/d3d11.dll').read_bytes())
        self.assertFalse((seed / 'awiline-support').exists())

    def test_install_refuses_non_retry_targets_and_existing_files(self):
        prefix = self.root / 'retry-0/prefix'; (prefix / 'drive_c/app').mkdir(parents=True)
        executable = prefix / 'drive_c/app/game.exe'; executable.write_bytes(b'MZ')
        provider = graphics_provider.load(self.manifest_path)
        with self.assertRaises(ValueError):
            graphics_provider.install(provider, prefix, executable, self.root / 'not-a-retry',
                                      baseline_wine_path=self.root / 'wine-build/wine')
        retry = self.root / 'retry-0'; seed = self.root / 'seed/prefix'; seed.mkdir(parents=True)
        (executable.parent / 'd3d11.dll').write_bytes(b'existing')
        with self.assertRaises(ValueError):
            graphics_provider.install(provider, prefix, executable, retry,
                                      baseline_wine_path=self.root / 'wine-build/wine')

    def test_install_refuses_to_replace_custom_system_dll(self):
        retry = self.root / 'run/retry-0'; prefix = retry / 'prefix'
        seed = self.root / 'run/seed/prefix'; seed.mkdir(parents=True)
        executable = prefix / 'drive_c/app/game.exe'
        executable.parent.mkdir(parents=True)
        executable.write_bytes(b'MZ')
        build = self.root / 'wine-build'
        build.mkdir()
        (build / 'wine').write_bytes(b'Wine executable')
        for architecture, windows in (('x64', 'system32'), ('x86', 'syswow64')):
            wine_arch = 'x86_64-windows' if architecture == 'x64' else 'i386-windows'
            for name in ('d3d11.dll', 'd3d10core.dll'):
                builtin = build / 'dlls' / name[:-4] / wine_arch / name
                builtin.parent.mkdir(parents=True, exist_ok=True)
                builtin.write_bytes(b'Wine builtin')
                target = prefix / 'drive_c/windows' / windows / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'custom replacement' if name == 'd3d11.dll' and architecture == 'x64'
                                   else b'Wine builtin')
        provider = graphics_provider.load(self.manifest_path)
        provider['guest_architecture'] = 'x64'
        with self.assertRaisesRegex(ValueError, 'verified Wine builtin'):
            graphics_provider.install(provider, prefix, executable, retry,
                                      baseline_wine_path=build / 'wine')
        self.assertEqual((prefix / 'drive_c/windows/system32/d3d11.dll').read_bytes(), b'custom replacement')


if __name__ == '__main__':
    unittest.main()
