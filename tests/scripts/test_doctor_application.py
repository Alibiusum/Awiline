"""Application evidence contracts; synthetic identities are intentionally arbitrary."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from doctor.incidents import collect_sources, normalize_sources, primary_failure
from doctor.models import Incident, RunRecord, EnvironmentFingerprint, FailureEvidence, to_dict


def diagnose(text, **kwargs):
    sources=[{'path':'captured.log','text':text,'origin':'wine_log','ownership':'CAPTURED_STREAM',
              'freshness':'CAPTURED','byte_offset':0}]
    items=normalize_sources(sources, **kwargs)
    return items,primary_failure(items)


class ApplicationTests(unittest.TestCase):
    def test_fatal_envelope_and_noise(self):
        for name in ('font.dll','mono audio vulkan','resource.blob'):
            items,p=diagnose('[FATAL] Unexpected exception: Could not open file '+name+': filename is illegal or insecure', failed=True)
            self.assertIsNotNone(p)
            self.assertEqual(p.category,'APPLICATION_FATAL')
            self.assertEqual(p.details['mechanism'],'RESOURCE_OR_PATH_REJECTION')
            self.assertEqual(p.capability_inference,'UNKNOWN')
        for text in ('fatal error count: 0','[WARNING] nonfatal resource missing','[FATAL] optional missing resource'):
            self.assertIsNone(diagnose(text,failed=False,oracle_passed=True)[1])

    def test_managed_unhandled_nested_and_probing(self):
        for identity in ('Some.Library.dll','Renamed.Assembly.dll'):
            text=('CoreCLR Version: 10.0\nUnhandled exception. Example.OuterException: startup failed\n'
                  ' ---> System.IO.FileNotFoundException: Could not load file or assembly '+repr(identity)+'\n'
                  '   at Example.Loader.Start()\n   --- End of inner exception stack trace ---')
            items,p=diagnose(text,failed=True)
            self.assertEqual(p.category,'MANAGED_EXCEPTION')
            self.assertEqual(p.details['inner_exceptions'][0]['exception_type'],'System.IO.FileNotFoundException')
            self.assertEqual(p.details['requested_identity'],identity)
            self.assertEqual(p.details['coreclr'],'LOADED')
            self.assertEqual(p.details['main_reached'],'UNKNOWN')
            self.assertIsNone(p.required_capability)
        self.assertIsNone(diagnose('First chance System.IO.FileNotFoundException: probing\nassembly loaded successfully',failed=False,oracle_passed=True)[1])

    def test_native_then_debugger_cascade(self):
        text=('0020:0024:trace:loaddll:build_module Loaded L"C:\\app.exe" at 140000000: native\n'
              'wine: Unhandled division by zero at address 0000000140020F3C (thread 0024), starting debugger...\n'
              '0020:0024:trace:seh:start_debugger Starting debugger\n'
              '0134:err:console:set_first_font Unable to find a valid console font\n'
              'wine: Unhandled division by zero at address 000000014000D0BC (thread 0134), starting debugger...')
        items,p=diagnose(text,failed=True)
        self.assertEqual(p.category,'NATIVE_EXCEPTION')
        self.assertEqual(p.details['exception_type'],'DIVIDE_BY_ZERO')
        self.assertTrue(any(i.causal_role=='SECONDARY' for i in items))
        self.assertIsNone(diagnose('0020:0024:Handled SEH division by zero at address 0000000140020F3C',failed=False)[1])

    def test_backend_chains(self):
        for backend in ('Vulkan','OtherGPU'):
            text=f'Initialization of {backend} failed: no device\nFalling back to OpenGL\nOpenGL renderer init OK'
            items,p=diagnose(text,failed=False,oracle_passed=True)
            self.assertIsNone(p)
            self.assertEqual(items[0].disposition,'SUPERSEDED')
            text=f'Initialization of {backend} failed: no device\nOpenGL documentation'
            items,p=diagnose(text,failed=True)
            self.assertIsNone(p)
            self.assertEqual(items[0].disposition,'UNKNOWN')
        items,p=diagnose('Initialization of Vulkan failed: no device\nFalling back to OpenGL\nInitialization of OpenGL failed: no context\nFalling back to software\nsoftware renderer init OK',failed=False)
        self.assertTrue(all(i.disposition=='SUPERSEDED' for i in items))
        items,p=diagnose('[FATAL] All rendering backends failed; terminating',failed=True)
        self.assertEqual(p.category,'APPLICATION_FATAL')

    def test_cross_process_and_file_conflicts(self):
        text='0010:0014:Unhandled division by zero at address 0000000140001000\n0020:0024:Unhandled division by zero at address 0000000140001000'
        items,p=diagnose(text,failed=True)
        self.assertEqual(len(items),2)
        self.assertIsNone(p)
        for reverse in (False,True):
            sources=[{'path':'a','text':'[FATAL] Aborting: cannot open resource','origin':'stdout'},
                     {'path':'b','text':'Unhandled access violation at address 0000000140002000','origin':'wine_log'}]
            items=normalize_sources(sources[::-1] if reverse else sources,failed=True)
            self.assertIsNone(primary_failure(items))

    def test_root_contradiction_and_child_scope(self):
        for pid,expected in [('0010',False),('0020',True)]:
            items=normalize_sources([{'path':'wine.log','text':pid+':0024:Unhandled access violation at address 0000000140001000','origin':'wine_log'}],
                                    failed=False,oracle_passed=True,target_process_id='0010')
            p=primary_failure(items)
            r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),exit_code=0,verification={'status':'PASS'},incidents=items,primary_incident=p.id if p else None)
            self.assertEqual(r.verified,expected)

    def test_disposition_is_authoritative(self):
        i=Incident('i','EXCEPTION','s','r',1,'x',terminal=True)
        self.assertEqual(i.disposition,'TERMINAL')
        i.disposition='SUPERSEDED'
        self.assertFalse(i.terminal)
        self.assertFalse(to_dict(i)['terminal'])


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.prefix=self.root/'prefix';self.c=self.prefix/'drive_c';self.c.mkdir(parents=True)
    def collect(self,name,content,before=None):
        (self.c/name).write_bytes(content)
        return collect_sources({'prefix':str(self.prefix),'new_artifacts':[name], 'diagnostic_files_before':before or {}})
    def test_new_append_rewrite_and_stale(self):
        for name in ('console.err','different.out'):
            sources,_=self.collect(name,b'[FATAL] cannot open resource')
            self.assertEqual(sources[0]['freshness'],'NEW')
            self.assertEqual(sources[0]['ownership'],'FRESH_SCOPED_FILE')
        old=b'[FATAL] previous\n';prior={'a.err':{'size':len(old),'sha256':hashlib.sha256(old).hexdigest(),'existed_before_run':True}}
        sources,_=self.collect('a.err',old+b'healthy\n',prior)
        self.assertEqual(sources[0]['text'],'healthy\n')
        sources,_=self.collect('a.err',b'[FATAL] rewritten',prior)
        self.assertEqual(sources[0]['freshness'],'REWRITTEN')
        self.assertIsNone(primary_failure(normalize_sources(sources,failed=True)))
        self.assertEqual(collect_sources({'prefix':str(self.prefix),'new_artifacts':[]})[0],[])

    def test_hashed_rewrite_in_isolated_retry_can_attribute_new_failure(self):
        old = b'old launch log\n'
        prior = {'users/test/game.log': {'size':len(old),
                 'sha256':hashlib.sha256(old).hexdigest(), 'existed_before_run':True}}
        path = self.c / 'users/test/game.log'
        path.parent.mkdir(parents=True)
        path.write_text('d3d11: failed to create device and context (80004005).\n'
                        'Failed to initialize graphics.\n')
        sources, _ = collect_sources({'prefix':str(self.prefix),
            'new_artifacts':['users/test/game.log'], 'diagnostic_files_before':prior,
            'isolated_run':True})
        self.assertEqual(sources[0]['freshness'], 'REPLACED_IN_ISOLATED_RUN')
        self.assertEqual(primary_failure(normalize_sources(sources, failed=True)).category,
                         'GRAPHICS_INIT')

    def test_new_log_copied_from_previous_run_is_not_new_failure(self):
        old = b'd3d11: failed to create device and context (80004005).\nFailed to initialize graphics.\n'
        prior = {'users/test/Player.log': {'size':len(old),
                 'sha256':hashlib.sha256(old).hexdigest(), 'existed_before_run':True}}
        path = self.c / 'users/test/Player-prev.log'
        path.parent.mkdir(parents=True)
        path.write_bytes(old)
        sources, _ = collect_sources({'prefix':str(self.prefix),
            'new_artifacts':['users/test/Player-prev.log'],
            'diagnostic_files_before':prior, 'isolated_run':True})
        self.assertEqual(sources[0]['freshness'], 'COPIED_FROM_PRIOR_RUN')
        self.assertIsNone(primary_failure(normalize_sources(sources, failed=True)))
    def test_metadata_outside_hash_budget(self):
        from doctor.evidence import diagnostic_snapshot
        for n in range(65):(self.c/f'{n:03}.err').write_text('old')
        snapshot=diagnostic_snapshot(self.prefix,[f'{n:03}.err' for n in range(65)])
        self.assertTrue(snapshot['064.err']['existed_before_run'])
        self.assertIsNone(snapshot['064.err']['sha256'])
        sources,_=self.collect('064.err',b'[FATAL] cannot open resource',snapshot)
        self.assertIsNone(primary_failure(normalize_sources(sources,failed=True)))
    def test_bounds_binary_and_symlinks(self):
        sources,notes=self.collect('huge.err',b'x'*2_000_001)
        self.assertEqual(sources[0]['byte_range'],[0,2_000_000])
        self.assertTrue(any('INCOMPLETE_EVIDENCE' in n for n in notes))
        self.assertEqual(self.collect('binary.err',b'abc\0def')[0],[])
        sentinel=self.root/'sentinel.err';sentinel.write_text('EXTERNAL SENTINEL')
        (self.c/'escape.err').symlink_to(sentinel)
        self.assertEqual(collect_sources({'prefix':str(self.prefix),'new_artifacts':['escape.err']})[0],[])
    def test_parent_symlink_race_never_reads_external(self):
        from doctor.evidence import open_regular
        directory=self.c/'logs';directory.mkdir();(directory/'x.err').write_text('internal')
        outside=self.root/'outside';outside.mkdir();(outside/'x.err').write_text('EXTERNAL SENTINEL')
        original=os.open
        def racing(path,*args,**kwargs):
            if path=='logs' and not directory.is_symlink():
                directory.rename(self.c/'oldlogs');directory.symlink_to(outside)
            return original(path,*args,**kwargs)
        with patch('doctor.evidence.os.open',side_effect=racing):
            with self.assertRaises(OSError):
                with open_regular(directory/'x.err') as f:self.fail(f.read())


class GateTests(unittest.TestCase):
    def test_gate_requires_known_primary_and_delta(self):
        from doctor.engine import candidate_gate
        from doctor.models import Candidate
        for cls,cap,kind,delta in [('TEXT_FONT','TEXT_RASTERIZER','runtime',{'freetype':[False,True]}),
                                  ('MISSING_DEPENDENCY','DLL_PROVIDER','provider',{'DLL_PROVIDER':{'before':'MISSING','planned':'AVAILABLE','components':['x.dll']}}),
                                  ('GRAPHICS_OUTPUT','GRAPHICS_RENDERER','graphics',{'renderer':['a','b']})]:
            r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),failure=FailureEvidence(cls))
            i=Incident('i',cls,'captured','captured:1',1,'direct',terminal=True,required_capability=cap,causal_role='PRIMARY')
            r.incidents=[i];r.primary_incident='i'
            c=Candidate('c',kind,'validated',delta,{'validated':True})
            i.capability_inference='SUSPECTED';self.assertFalse(candidate_gate(r,c))
            i.capability_inference='KNOWN_REQUIRED';self.assertTrue(candidate_gate(r,c))
            c.changes={};self.assertFalse(candidate_gate(r,c))
            i.category='APPLICATION_FATAL';i.details={'message':'font dll vulkan mono audio'}
            self.assertFalse(candidate_gate(r))


class SavedTraceTests(unittest.TestCase):
    def test_sealed_training_traces(self):
        import json
        from doctor.engine import candidates_for, candidate_status
        expected={'S03':'NATIVE_EXCEPTION','S05':'APPLICATION_FATAL','S06':None,'S09':'MANAGED_EXCEPTION'}
        root=Path(__file__).resolve().parents[1]/'fixtures/doctor-application'
        for sid,category in expected.items():
            with self.subTest(sample=sid):
                fixture=json.loads((root/(sid+'.json')).read_text())
                items=normalize_sources(fixture['sources'],failed=fixture['exit_code'] not in (0,None) or fixture['timed_out'])
                p=primary_failure(items)
                self.assertEqual(p.category if p else None,category)
                r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),incidents=items,primary_incident=p.id if p else None)
                choices,_=candidates_for(r,Path('/unused'),Path('renamed.exe'),{},[],[],[],None)
                self.assertEqual(choices,[])
                if p:
                    self.assertEqual(p.capability_inference,'UNKNOWN')
                    self.assertEqual(candidate_status(r,choices),'DIAGNOSED_NO_ACTIONABLE_CAPABILITY')
                if sid=='S09':
                    self.assertEqual(p.details['exception_type'],'System.IO.FileNotFoundException')
                    self.assertEqual(p.details['coreclr'],'LOADED')
                    self.assertEqual(p.details['main_reached'],'UNKNOWN')

class SafetyRegressionTests(unittest.TestCase):
    def test_fresh_direct_graphics_failure_precedes_same_target_crash_report_fault(self):
        graphics = [Incident('g'+str(n), 'GRAPHICS_INIT', 'game'+str(n)+'.log',
            'game'+str(n)+'.log:1', 1,
            'd3d11: failed to create device and context (80004005).',
            terminal=True, required_capability='D3D11_FEATURE_LEVEL_11_0',
            ownership='FRESH_SCOPED_FILE',
            evidence={'freshness':'REPLACED_IN_ISOLATED_RUN'}) for n in range(2)]
        probe = Incident('probe','GRAPHICS_INIT','wine.log','wine.log:1',1,
            'None of the requested D3D feature levels is supported',
            process_id='0020', thread_id='0024', ownership='PROCESS_ATTRIBUTED')
        font = Incident('font','TEXT_FONT','wine.log','wine.log:2',2,
            'Unhandled page fault in gdi32 ScriptString',terminal=True,
            required_capability='TEXT_RASTERIZER',process_id='0020',thread_id='0024',
            ownership='PROCESS_ATTRIBUTED')
        primary = primary_failure([*graphics, probe, font])
        self.assertIsNotNone(primary)
        self.assertEqual(primary.category, 'GRAPHICS_INIT')
        self.assertEqual(font.causal_role, 'SECONDARY')

    def test_unhashed_rewrite_cannot_activate_legacy(self):
        for text in ('FontFamilyNotFound fatal exception','CreateSourceVoice failed 0x88960001','import_dll Library x.dll not found'):
            items=normalize_sources([{'path':'rewritten.err','text':text,'origin':'fresh_artifact','freshness':'UNRESOLVED','ownership':'UNATTRIBUTED'}],failed=True)
            self.assertIsNone(primary_failure(items))
    def test_fresh_unowned_fatal_does_not_defeat_captured_crash(self):
        items=normalize_sources([{'path':'a.err','text':'[FATAL] cannot open file','origin':'fresh_artifact','freshness':'REWRITTEN','ownership':'UNATTRIBUTED'},
                                 {'path':'wine.log','text':'Unhandled division by zero at address 0000000140001000','origin':'wine_log'}],failed=True)
        self.assertEqual(primary_failure(items).category,'NATIVE_EXCEPTION')
    def test_duplicate_addresses_in_same_pid_are_corroboration_not_other_pid(self):
        items,p=diagnose('0010:0014:Unhandled access violation at address 0000000140001000\n0010:0018:Unhandled access violation at address 0000000140001000',failed=True)
        self.assertIsNotNone(p)
    def test_truncated_trace_cannot_verify_absence(self):
        r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),exit_code=0,verification={'status':'PASS'},limitations=['INCOMPLETE_EVIDENCE: tail unread'])
        self.assertFalse(r.verified)
    def test_weak_generic_preserves_all_legacy_paths(self):
        for text,category in [('FontFamilyNotFound fatal exception','TEXT_FONT'),('import_dll Library x.dll not found','MISSING_DEPENDENCY')]:
            items,p=diagnose('[WARNING] fatal font dll vulkan mono audio\n'+text,failed=True)
            self.assertEqual(p.category,category)
    def test_interleaved_fallback_does_not_cross_process(self):
        items,p=diagnose('0010:0014:Initialization of Vulkan failed: no device\n0020:0024:Falling back to OpenGL\n0020:0024:OpenGL renderer init OK',failed=True)
        self.assertEqual(items[0].disposition,'UNKNOWN')
    def test_unknown_pid_debugger_fatal_is_not_root(self):
        items,p=diagnose('0010:0014:trace:seh:start_debugger Starting debugger\n[FATAL] aborting debugger',failed=True)
        self.assertIsNone(p)

class NoiseBudgetTests(unittest.TestCase):
    def test_repeated_handled_faults_do_not_hide_terminal(self):
        text=('0010:0014:trace:seh:dispatch_exception code=c0000005 addr=0000000140001000\n'*600
              +'0010:0014:FontFamilyNotFound fatal exception')
        items,p=diagnose(text,failed=True)
        self.assertIsNotNone(p)
        self.assertEqual(p.category,'TEXT_FONT')
        self.assertLess(len(items),512)

class CorroborationTests(unittest.TestCase):
    def test_scoped_crash_report_corroborates_owned_fault_without_inventing_pid(self):
        owned=Incident('root','TEXT_FONT','wine.log','wine.log:1',1,'fault',terminal=True,required_capability='TEXT_RASTERIZER',process_id='0010',address='0x1234',module='gdi32.dll',symbol='ScriptString',ownership='PROCESS_ATTRIBUTED')
        copy=Incident('copy','TEXT_FONT','crash.txt','crash.txt:1',1,'fault',terminal=True,required_capability='TEXT_RASTERIZER',address='0x1234',module='gdi32.dll',symbol='ScriptString',ownership='FRESH_SCOPED_FILE')
        p=primary_failure([copy,owned])
        self.assertIs(p,owned)
        self.assertIsNone(copy.process_id)

class IntegratedContractTests(unittest.TestCase):
    def test_generic_primary_keeps_legacy_mapping_separate_and_blocks_action(self):
        import json
        from doctor.engine import normalized,candidate_gate
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);log=root/'wine.log';out=root/'stdout.txt';out.write_bytes(b'')
            log.write_text('Unhandled access violation at address 0000000140001000')
            raw={'failure':{'failure_class':'TEXT_FONT','evidence':[{'source':'legacy'}]},'crash_artifacts':[],
                 'executable_fingerprint':{},'runtime_capabilities':{},'environment_before':'x','environment_after':'y',
                 'exit_code':1,'timed_out':False,'duration_seconds':1,'wine_log':str(log),'stdout':str(out)}
            r=normalized(raw,root)
            self.assertEqual(r.failure.failure_class,'TEXT_FONT')
            self.assertEqual(to_dict(r)['causal_diagnosis']['category'],'NATIVE_EXCEPTION')
            self.assertFalse(candidate_gate(r))
    def test_suspected_constructor_cannot_be_promoted_by_class(self):
        i=Incident('i','TEXT_FONT','s','s:1',1,'fault',terminal=True,required_capability='TEXT_RASTERIZER',capability_inference='SUSPECTED')
        self.assertEqual(i.capability_inference,'SUSPECTED')
    def test_diagnosis_without_gate_never_enumerates_candidates(self):
        from doctor.engine import candidates_for
        for category,cap in [('TEXT_FONT','TEXT_RASTERIZER'),('MISSING_DEPENDENCY','DLL_PROVIDER'),('GRAPHICS_OUTPUT','GRAPHICS_RENDERER')]:
            for inference in ('SUSPECTED','UNKNOWN'):
                i=Incident('i',category,'s','s:1',1,'font dll vulkan mono audio',terminal=True,required_capability=cap,capability_inference=inference,causal_role='PRIMARY')
                r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),failure=FailureEvidence(category),incidents=[i],primary_incident='i')
                with patch('doctor.engine._eligible_candidates',side_effect=AssertionError('unsafe enumeration')):
                    self.assertEqual(candidates_for(r,Path('/unused'),Path('x'),{},[],[],[],None)[0],[])

class ScopeAndDeltaTests(unittest.TestCase):
    def test_files_outside_declared_diagnostic_scopes_are_not_ingested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'drive_c/unrelated').mkdir(parents=True)
            (root/'drive_c/unrelated/noise.err').write_text('[FATAL] unrelated data')
            sources,_=collect_sources({'prefix':str(root),'new_artifacts':['unrelated/noise.err'], 'diagnostic_scopes':['app','users','windows/temp']})
            self.assertEqual(sources,[])
    def test_graphics_candidate_must_change_renderer_not_an_arbitrary_setting(self):
        from doctor.engine import candidate_gate
        from doctor.models import Candidate
        i=Incident('i','GRAPHICS_OUTPUT','s','s:1',1,'measured',terminal=True,required_capability='GRAPHICS_RENDERER',causal_role='PRIMARY')
        r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),failure=FailureEvidence('GRAPHICS_OUTPUT'),incidents=[i],primary_incident='i')
        self.assertFalse(candidate_gate(r,Candidate('c','graphics','different metadata',{'label':['old','new']},{'validated':True})))


class AuditContractsTests(unittest.TestCase):
    def test_native_mechanism_uses_structural_variants_not_one_phrase(self):
        for fault in ('division by zero', 'divide-by-zero', 'exception 0xc0000094'):
            for name in ('renamed.exe', 'different-program.exe'):
                items,p=diagnose('0010:0014:Unhandled '+fault+' at address 0000000140001000 in '+name,failed=True)
                self.assertEqual(p.category,'NATIVE_EXCEPTION')
                self.assertEqual(p.details['exception_type'],'DIVIDE_BY_ZERO')

    def test_every_generic_type_and_capability_confidence_stays_without_candidates(self):
        from doctor.engine import candidates_for
        for category in ('APPLICATION_FATAL','MANAGED_EXCEPTION','NATIVE_EXCEPTION'):
            for inference in ('UNKNOWN','SUSPECTED'):
                for legacy,cap in [('TEXT_FONT','TEXT_RASTERIZER'),('MISSING_DEPENDENCY','DLL_PROVIDER'),('GRAPHICS_OUTPUT','GRAPHICS_RENDERER')]:
                    i=Incident('i',category,'s','s:1',1,'font dll vulkan mono audio',terminal=True,
                               required_capability=cap,capability_inference=inference,causal_role='PRIMARY')
                    r=RunRecord('r',{}, {},EnvironmentFingerprint('x','x'),failure=FailureEvidence(legacy),incidents=[i],primary_incident='i')
                    with patch('doctor.engine._eligible_candidates',side_effect=AssertionError('unsafe enumeration')):
                        self.assertEqual(candidates_for(r,Path('/unused'),Path('x'),{},[],[],[],None)[0],[])

    def test_unknown_file_owner_does_not_get_a_pid(self):
        items=normalize_sources([{'path':'helper.err','text':'[FATAL] failed to open resource',
                                  'origin':'fresh_artifact','freshness':'NEW','ownership':'FRESH_SCOPED_FILE'}],failed=True)
        self.assertIsNone(items[0].process_id)
        self.assertEqual(items[0].ownership,'FRESH_SCOPED_FILE')


if __name__ == "__main__":
    unittest.main()
