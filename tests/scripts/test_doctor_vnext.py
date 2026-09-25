"""Semantic contracts; executable identity never enters diagnosis."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from doctor.models import EnvironmentFingerprint, RunRecord, FailureEvidence, ExperimentResult, compare, to_dict


class IncidentsTests(unittest.TestCase):
    def diagnose(self, text, **kwargs):
        from doctor.incidents import normalize_sources, primary_failure
        incidents = normalize_sources([{'path': 'wine.log', 'text': text}], **kwargs)
        return incidents, primary_failure(incidents)

    def test_font_fault_has_module_rva_and_reference(self):
        items, primary = self.diagnose('Module: 00001000 1000 gdi32.dll\nException: C0000005 EXCEPTION_ACCESS_VIOLATION\nFaulting IP: 00001234 gdi32.dll!ScriptString_pSize')
        self.assertEqual(primary.category, 'TEXT_FONT')
        self.assertEqual(primary.rva, '0x234')
        self.assertTrue(primary.evidence_ref)

    def test_audio_precedes_debugger_font_cascade(self):
        text = ('0024:trace:mmdevapi:init_driver No driver selected\n'
                '0024:trace:xaudio2:IXAudio2Impl_CreateMasteringVoice device index 0\n'
                '0024:err:xaudio2:CreateSourceVoice failed 0x88960001\n'
                '0024:err:font:FontFamilyNotFound fatal exception\n')
        items, primary = self.diagnose(text)
        self.assertEqual(primary.category, 'AUDIO_INIT')
        self.assertEqual(next(i for i in items if i.category == 'TEXT_FONT').causal_role, 'SECONDARY')
        self.assertIsNone(primary.process_id)  # Wine's leading ID is a thread, not a PID.

    def test_shader_needs_context_and_terminal_renderer_failure(self):
        text = 'OpenGL renderer init OK\nPixel shader error: invalid operands\nRender thread init failed\nStopping engine\n'
        items, primary = self.diagnose(text)
        self.assertEqual(primary.category, 'GRAPHICS_SHADER_COMPILE')
        self.assertIsNone(self.diagnose('Pixel shader error: invalid operands')[1])
        self.assertIsNone(self.diagnose(text, oracle_passed=True)[1])

    def test_managed_bootstrap_and_missing_runtime_are_distinct(self):
        _, a = self.diagnose('err:module:fixup_imports_ilonly mscoree.dll not found, IL-only binary cannot be loaded', pe={'clr_header': True})
        _, b = self.diagnose('Wine Mono is not installed', pe={'clr_header': True})
        self.assertEqual(a.category, 'MANAGED_BOOTSTRAP')
        self.assertEqual(a.required_capability, 'CLR_BOOTSTRAP')
        self.assertEqual(b.required_capability, 'MANAGED_RUNTIME')

    def test_noisy_unknown_and_unordered_competing_failures(self):
        self.assertIsNone(self.diagnose('fixme:service optional stub\nblack window\nexit 0')[1])
        from doctor.incidents import normalize_sources, primary_failure
        items = normalize_sources([{'path': 'a.log', 'text': 'FontFamilyNotFound fatal exception'},
                                   {'path': 'b.log', 'text': 'CreateMasteringVoice failed 0x88960001'}])
        self.assertIsNone(primary_failure(items))
        self.assertTrue(any(i.contradictions for i in items))

    def test_unknown_fatal_crash_competes_with_unrelated_font_failure(self):
        from doctor.incidents import normalize_sources,primary_failure
        items=normalize_sources([{'path':'crash.log','text':'Faulting IP: 00001234 unrelated.dll'},
                                 {'path':'other.log','text':'FontFamilyNotFound fatal exception'}])
        self.assertIsNone(primary_failure(items))

    def test_module_maps_do_not_cross_source_address_spaces(self):
        from doctor.incidents import normalize_sources,primary_failure
        items=normalize_sources([{'path':'root.log','text':'Module: 00001000 1000 app.exe\nFaulting IP: 00001234 app.exe'},
                                 {'path':'child.log','text':'Module: 00001100 1000 gdi32.dll'}],runtime={'features':{'freetype':False}})
        self.assertIsNone(primary_failure(items))
        self.assertEqual(items[0].module,'app.exe')

    def test_effective_bootstrap_disabled_is_not_missing_file(self):
        from doctor.capabilities import effective_capabilities
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp); (p/'drive_c/windows/system32').mkdir(parents=True)
            (p/'drive_c/windows/system32/mscoree.dll').write_bytes(b'present')
            caps = effective_capabilities({}, p, {'architecture': 'x64', 'clr_header': True}, 'mscoree,mshtml=')
            self.assertEqual(caps['CLR_BOOTSTRAP']['state'], 'DISABLED')
            self.assertTrue(caps['CLR_BOOTSTRAP']['file_present'])

    def test_fresh_logs_only_and_bounded_reads(self):
        from doctor.incidents import collect_sources
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); (p/'prefix/drive_c').mkdir(parents=True)
            (p/'prefix/drive_c/stale.log').write_text('FontFamilyNotFound fatal exception')
            (p/'prefix/drive_c/new_log.txt').write_text('OpenGL renderer init OK')
            raw={'prefix': str(p/'prefix'), 'new_artifacts': ['new_log.txt']}
            sources, limitations = collect_sources(raw)
            self.assertEqual(len(sources), 1)
            self.assertIn('new_log.txt', sources[0]['path'])

    def test_appended_log_does_not_reuse_prior_failure(self):
        from doctor.incidents import collect_sources,normalize_sources,primary_failure
        import hashlib
        old=b'OpenGL renderer init OK\nPixel shader error: invalid operands\nRender thread init failed\n'
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'drive_c').mkdir()
            (p/'drive_c/render.log').write_bytes(old+b'OpenGL renderer init OK\nframes rendered=60\n')
            raw={'prefix':str(p),'new_artifacts':['render.log'],
                 'diagnostic_files_before':{'render.log':{'size':len(old),'sha256':hashlib.sha256(old).hexdigest()}}}
            sources,_=collect_sources(raw)
            self.assertEqual(sources[0]['byte_offset'],len(old))
            self.assertIsNone(primary_failure(normalize_sources(sources)))

    def test_debugger_console_cascade_does_not_replace_audio(self):
        _,primary=self.diagnose('0024:err:xaudio2:CreateSourceVoice failed 0x88960001\n'
            '0024:trace:seh:start_debugger Starting debugger L"winedbg --auto 32 200"\n'
            '0134:err:console:set_first_font Unable to find a valid console font\n'
            'wine: Unhandled division by zero at address 000000014000D0BC (thread 0134), starting debugger...')
        self.assertEqual(primary.category,'AUDIO_INIT')

    def test_guest_pid_and_tid_are_distinct(self):
        items,primary=self.diagnose('0020:0024:err:xaudio2:CreateSourceVoice failed 0x88960001')
        self.assertEqual(primary.process_id,'0020')
        self.assertEqual(primary.thread_id,'0024')

    def test_equal_addresses_in_distinct_processes_are_not_one_fault(self):
        from doctor.incidents import normalize_sources,primary_failure
        items=normalize_sources([{'path':'a.log','text':'Module: 00001000 1000 gdi32.dll\nFaulting IP: 00001234 gdi32.dll!ScriptString_pSize'},
                                 {'path':'b.log','text':'Module: 00001000 1000 app.exe\nFaulting IP: 00001234 app.exe'}])
        self.assertIsNone(primary_failure(items))

    def test_shader_prerequisites_must_share_process(self):
        _,primary=self.diagnose('0010:0014:OpenGL renderer init OK\n0020:0024:Pixel shader error: invalid operands\n0030:0034:Render thread init failed')
        self.assertIsNone(primary)

    def test_font_terminal_evidence_must_share_process(self):
        _,primary=self.diagnose('0010:0014:FontFamilyNotFound caught exception\n0020:0024:fatal startup failure')
        self.assertIsNone(primary)


class ResultTests(unittest.TestCase):
    def record(self, **kwargs):
        return RunRecord('r', {}, {}, EnvironmentFingerprint('x','x'), **kwargs)

    def test_exit_zero_without_oracle_and_failed_oracle(self):
        self.assertEqual(self.record(exit_code=0).functional_result['status'], 'UNKNOWN')
        r=self.record(exit_code=0, verification={'status':'FAIL'})
        self.assertFalse(r.verified)
        self.assertEqual(r.process_result['status'], 'EXITED_0')
        self.assertEqual(r.functional_result['status'], 'FAIL')

    def test_sequential_capability_blockers(self):
        a=self.record(exit_code=53, failure=FailureEvidence('MANAGED_BOOTSTRAP', signatures=['CLR_BOOTSTRAP']))
        b=self.record(exit_code=255, failure=FailureEvidence('MANAGED_BOOTSTRAP', signatures=['MANAGED_RUNTIME']))
        self.assertEqual(compare(a,b), 'DIFFERENT_FAILURE')
        self.assertEqual(b.functional_result['status'], 'UNKNOWN')

    def test_schema_serializes_independent_results(self):
        data=to_dict(ExperimentResult(baseline=self.record(exit_code=0)))
        self.assertEqual(data['schema_version'], 2)
        self.assertEqual(data['baseline']['functional_result']['status'], 'UNKNOWN')
        self.assertIn('incidents', data['baseline'])
        self.assertIn('candidate_decisions', data)
        json.dumps(data)

    def test_no_validated_audio_or_shader_repair(self):
        from doctor.engine import candidates_for
        for cls in ('AUDIO_INIT','GRAPHICS_SHADER_COMPILE','MANAGED_BOOTSTRAP'):
            r=self.record(failure=FailureEvidence(cls))
            candidates, notes=candidates_for(r,Path('/unused'),Path('any.exe'),{},[],[],[],None)
            self.assertFalse(candidates)
            self.assertTrue(any(n.get('status') == 'NO_VALIDATED_CANDIDATE' for n in notes))


class VerificationTests(unittest.TestCase):
    def test_each_region_must_pass_even_when_whole_window_is_mostly_blank(self):
        from PIL import Image
        from doctor.verification import region_scores
        reference=Image.new('RGB',(100,100),'white')
        reference.paste('black',(10,10,20,20))
        blank=Image.new('RGB',(100,100),'white')
        oracle={'regions':[{'id':'required_content','crop':[10,10,10,10]}], 'colorspace':'sRGB',
                'alpha_background':[255,255,255],'pixel_tolerance':8,'threshold':.98}
        self.assertEqual(region_scores(reference,reference,oracle)[0]['score'],1)
        self.assertLess(region_scores(blank,reference,oracle)[0]['score'],.98)

    def test_fixed_window_oracle_pass_allows_declared_observation_bound_only(self):
        r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),timed_out=True,
                    verification={'kind':'window_image','status':'PASS','observation_bound':True})
        self.assertTrue(r.verified)
        r.verification['observation_bound']=False
        self.assertFalse(r.verified)
        r.verification['observation_bound']=True
        r.failure=FailureEvidence('AUDIO_INIT')
        self.assertFalse(r.verified)


if __name__ == '__main__':
    unittest.main()
