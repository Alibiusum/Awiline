import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert (ROOT/'doctor/models.py').exists(), 'common Doctor contract is missing'
        from doctor import models
        cls.m=models

    def run_record(self, **changes):
        m=self.m
        data=dict(id='run',executable={'sha256':'opaque'},runtime={},
                  environment_before=m.EnvironmentFingerprint('abc','inventory.json'),
                  failure=m.FailureEvidence(),exit_code=0)
        data.update(changes)
        return m.RunRecord(**data)

    def test_exit_zero_and_unknown_stay_unknown(self):
        old=self.run_record();new=self.run_record()
        self.assertEqual(self.m.compare(old,new),self.m.Outcome.UNKNOWN)
        self.assertFalse(old.verified)

    def test_oracle_requires_healthy_process(self):
        old=self.run_record(exit_code=53,failure=self.m.FailureEvidence('MISSING_DEPENDENCY',missing_components=['a.dll']))
        new=self.run_record(verification={'status':'PASS','kind':'stdout_bytes'})
        self.assertEqual(self.m.compare(old,new),self.m.Outcome.VERIFIED_SUCCESS)
        new.timed_out=True
        self.assertFalse(new.verified)
        self.assertNotEqual(self.m.compare(old,new),self.m.Outcome.VERIFIED_SUCCESS)
        new.timed_out=False;new.failure=old.failure
        self.assertFalse(new.verified)

    def test_blocker_removed_is_progress_without_oracle(self):
        old=self.run_record(exit_code=0,duration_seconds=2,failure=self.m.FailureEvidence('TEXT_FONT',signatures=['gdi32!failure']))
        new=self.run_record(exit_code=None,timed_out=True,duration_seconds=24)
        self.assertEqual(self.m.compare(old,new),self.m.Outcome.PROGRESSED)

    def test_same_different_and_regression(self):
        m=self.m
        old=self.run_record(exit_code=53,failure=m.FailureEvidence('MISSING_DEPENDENCY',missing_components=['a.dll']))
        self.assertEqual(m.compare(old,old),m.Outcome.SAME_FAILURE)
        other=self.run_record(exit_code=1,failure=m.FailureEvidence('TEXT_FONT',signatures=['gdi32!other']))
        self.assertEqual(m.compare(old,other),m.Outcome.DIFFERENT_FAILURE)
        self.assertEqual(m.compare(self.run_record(),other),m.Outcome.REGRESSED)

    def test_graphics_measured_progress_and_invalid_capture(self):
        m=self.m
        old=self.run_record(failure=m.FailureEvidence('GRAPHICS_OUTPUT'),graphics={'score':.7})
        new=self.run_record(failure=m.FailureEvidence('GRAPHICS_OUTPUT'),graphics={'score':.8})
        self.assertEqual(m.compare(old,new),m.Outcome.PROGRESSED)
        new.graphics={'score':.6}
        self.assertEqual(m.compare(old,new),m.Outcome.REGRESSED)
        new.failure=m.FailureEvidence();new.graphics={};new.verification={'status':'UNAVAILABLE'}
        self.assertEqual(m.compare(old,new),m.Outcome.UNKNOWN)

    def test_schema_serialization_round_trip(self):
        m=self.m
        result=m.ExperimentResult(baseline=self.run_record(),outcome=m.Outcome.UNKNOWN)
        serialized=json.loads(json.dumps(m.to_dict(result)))
        self.assertEqual(serialized['schema_version'],2)
        self.assertEqual(serialized['outcome'],'UNKNOWN')
        self.assertEqual(serialized['baseline']['environment_before']['sha256'],'abc')


class IsolationTests(unittest.TestCase):
    def test_stage_rebases_and_disconnects_without_touching_host(self):
        import tempfile
        from doctor.isolation import stage_source, fingerprint
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'original'/'prefix'
            (source/'drive_c').mkdir(parents=True)
            (source/'dosdevices').mkdir()
            (source/'drive_c'/'file').write_text('unchanged')
            host=root/'private';host.mkdir();(host/'secret').write_text('private')
            (source/'drive_c'/'Documents').symlink_to(host)
            (source/'drive_c'/'internal').symlink_to(source/'drive_c'/'file')
            (source/'dosdevices'/'z:').symlink_to('/')
            out=root/'result';out.mkdir()
            before=fingerprint(source,out/'before.json')
            seed,excluded=stage_source(source,out)
            self.assertEqual((seed/'drive_c'/'internal').read_text(),'unchanged')
            self.assertTrue((seed/'drive_c'/'internal').resolve().is_relative_to(seed))
            self.assertFalse((seed/'drive_c'/'Documents'/'secret').exists())
            self.assertFalse((seed/'dosdevices'/'z:').exists())
            self.assertEqual(len(excluded),2)
            self.assertEqual(before.sha256,fingerprint(source,out/'after.json').sha256)
            self.assertEqual((host/'secret').read_text(),'private')

    def test_prior_clone_external_data_is_retained_inside_drive_c(self):
        import tempfile
        from doctor.isolation import stage_source
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'original'/'prefix'
            (source/'drive_c').mkdir(parents=True)
            external=source.parent/'external'/'1';external.mkdir(parents=True)
            (external/'profile.txt').write_text('retained')
            (source/'drive_c'/'Documents').symlink_to(external)
            out=root/'result';out.mkdir()
            seed,excluded=stage_source(source,out)
            self.assertEqual((seed/'drive_c'/'Documents'/'profile.txt').read_text(),'retained')
            self.assertTrue((seed/'drive_c'/'Documents').resolve().is_relative_to(seed/'drive_c'))
            self.assertFalse(excluded)

class PolicyTests(unittest.TestCase):
    def test_catalog_rejects_unknown_policy_and_unattributed_runtime(self):
        import tempfile
        from doctor.manifests import load_catalog
        data=json.loads((ROOT/'doctor/catalog.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'catalog.json'
            data['policy']['application_fix']=True;path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):load_catalog(path)
            del data['policy']['application_fix'];data['runtimes'][0]['license']='';path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):load_catalog(path)

    def test_oracle_does_not_override_frozen_threshold(self):
        import tempfile
        from doctor.manifests import load_oracle, DEFAULT_POLICY
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'oracle.json'
            path.write_text(json.dumps({'schema_version':1,'kind':'stdout_bytes','expected_base64':'QkVUQQo='}))
            self.assertEqual(load_oracle(path,DEFAULT_POLICY)['kind'],'stdout_bytes')
            path.write_text(json.dumps({'schema_version':1,'kind':'shell','command':'exit 0'}))
            with self.assertRaises(ValueError):load_oracle(path,DEFAULT_POLICY)

class EngineTests(unittest.TestCase):
    def test_unknown_does_not_select_catalog_candidates(self):
        from doctor.engine import candidates_for
        from doctor.models import RunRecord, EnvironmentFingerprint
        record=RunRecord('baseline',{'architecture':'x86'},{},EnvironmentFingerprint('x','x'))
        candidates,notes=candidates_for(record,Path('/unused'),Path('unknown.exe'),{},[],[{'id':'tempting'}],[],None)
        self.assertEqual(candidates,[])

    def test_infrastructure_error_is_saved_as_unknown(self):
        import tempfile
        from doctor.engine import run_program
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exe=root/'invalid.exe';exe.write_bytes(b'not a PE')
            result=run_program(exe,repository_root=ROOT,output=root/'run',catalog_path=root/'missing.json')
            report=json.loads((root/'run/report.json').read_text())
            self.assertEqual(report['outcome'],'UNKNOWN')
            self.assertFalse(report['completed'])
            self.assertTrue(report['errors'])
            self.assertFalse((root/'run/baseline').exists())

    def test_invalid_graphics_process_never_verifies(self):
        import tempfile
        from doctor.engine import normalized
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'prefix').mkdir()
            raw={'loader_failure':{},'classification':'PROCESS_FAILURE','executable':{},'runtime':{},
                 'environment_before':'before','exit_code':1,'timed_out':False,'duration_seconds':10,
                 'stdout':'out','wine_log':'log','score':1.,'graphics':{},'captures':[],
                 'within_run_scores':[1.,1.,1.],'within_run_spread':0}
            record=normalized(raw,root,{'sha256':'oracle'},True)
            self.assertFalse(record.verified)
            self.assertEqual(record.failure.failure_class,'UNKNOWN')
            self.assertEqual(record.verification['status'],'UNAVAILABLE')

class FreezeTests(unittest.TestCase):
    def test_manifest_seal_and_directory_membership_detect_drift(self):
        import tempfile
        from doctor.benchmark import inventory, seal, assert_inventory, verify_seal
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'payload').write_text('one')
            snapshot=inventory([root]);digest=seal(snapshot)
            verify_seal(snapshot,digest);assert_inventory(snapshot)
            (root/'new.dll').write_text('two')
            with self.assertRaises(ValueError):assert_inventory(snapshot)
            with self.assertRaises(ValueError):verify_seal(snapshot,'0'*64)

    def test_freeze_follows_symlink_payload_changes(self):
        import tempfile
        from doctor.benchmark import inventory, assert_inventory
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();payload=root/'real';payload.write_text('one')
            link=root/'link';link.symlink_to(payload)
            snapshot=inventory([link]);payload.write_text('two')
            with self.assertRaises(ValueError):assert_inventory(snapshot)

class ReviewRegressionTests(unittest.TestCase):
    def test_graphics_prefers_higher_score_within_same_outcome(self):
        from doctor.engine import prefer_retry
        from doctor.models import RunRecord, EnvironmentFingerprint, Outcome
        a=RunRecord('a',{},{},EnvironmentFingerprint('a','a'),graphics={'score':.98})
        b=RunRecord('b',{},{},EnvironmentFingerprint('b','b'),graphics={'score':.999})
        for outcome in (Outcome.VERIFIED_SUCCESS,Outcome.PROGRESSED):
            self.assertTrue(prefer_retry(outcome,outcome,b,a,'graphics'))
            self.assertFalse(prefer_retry(outcome,outcome,a,b,'graphics'))
            self.assertFalse(prefer_retry(outcome,outcome,a,a,'graphics'))

    def test_text_runtime_must_support_observed_guest_architecture(self):
        from doctor.engine import candidates_for
        from doctor.legacy import engine
        from doctor.models import RunRecord, EnvironmentFingerprint, FailureEvidence
        cls=engine(1).v0.CapabilityManifest
        baseline=cls('base','wine-11.0',Path('/base/wine'),{'x86':True,'freetype':False})
        wrong=cls('wrong','wine-11.0',Path('/wrong/wine'),{'x86':False,'x64':True,'freetype':True})
        right=cls('right','wine-11.0',Path('/right/wine'),{'x86':True,'freetype':True})
        record=RunRecord('baseline',{'architecture':'x86'},baseline.serializable(),EnvironmentFingerprint('x','x'),failure=FailureEvidence('TEXT_FONT'))
        from doctor.models import Incident
        record.incidents=[Incident('font','TEXT_FONT','wine.log','wine.log:1',1,'direct font fault',terminal=True,required_capability='TEXT_RASTERIZER',causal_role='PRIMARY')]
        record.primary_incident='font'
        choices,_=candidates_for(record,Path('/unused'),Path('x.exe'),{},[baseline,wrong,right],[],[],None)
        self.assertEqual([c.id for c in choices],['right'])

    def test_registration_freezes_inferred_prefix_and_metadata_but_not_host(self):
        import tempfile
        from unittest.mock import patch
        from doctor.benchmark import register, inventory, assert_inventory
        from doctor.manifests import DEFAULT_POLICY
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();prefix=root/'bottle/prefix'
            (prefix/'drive_c').mkdir(parents=True);(prefix/'dosdevices').mkdir()
            exe=prefix/'drive_c/program.exe';exe.write_text('fixture')
            registry=prefix/'user.reg';registry.write_text('original')
            (prefix.parent/'metadata.conf').write_text('runtime_id=runtime\n')
            host=root/'host';host.mkdir();(host/'private').write_text('private')
            (prefix/'dosdevices/z:').symlink_to(host)
            suite=root/'suite.json';suite.write_text(json.dumps({'schema_version':1,'sampling_protocol':'fixture only',
                'cases':[{'id':'case','executable':str(exe),'provenance':'test'}]}))
            lock={'repository_root':str(ROOT),'catalog':{'policy':DEFAULT_POLICY,'default_runtime':'default'},'inventory':inventory([])}
            out=root/'registration.json'
            with patch('doctor.benchmark.verify'):
                register(lock,'seal',suite,out)
            registered=json.loads(out.read_text())
            self.assertEqual(registered['suite']['cases'][0]['source_prefix'],str(prefix))
            self.assertEqual(registered['suite']['cases'][0]['baseline_id'],'runtime')
            self.assertNotIn(str(host/'private'),registered['prefix_inputs']['entries'])
            registry.write_text('changed')
            with self.assertRaises(ValueError):assert_inventory(registered['prefix_inputs'])
            (prefix.parent/'metadata.conf').write_text('runtime_id=other\n')
            with self.assertRaises(ValueError):assert_inventory(registered['inputs'])

    def test_output_overlap_rejected_before_any_file_is_created(self):
        import tempfile
        from doctor.benchmark import inventory,validate_output
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();source=root/'source';source.mkdir();(source/'file').write_text('one')
            snapshot=inventory([source],False)
            for out in (source/'registration.json',source/'benchmark-run'):
                with self.assertRaises(ValueError):validate_output(out,snapshot)
                self.assertFalse(out.exists())
            self.assertEqual([p.name for p in source.iterdir()],['file'])

    def test_benchmark_dispatch_installs_cleanup_signal_handler(self):
        import signal
        from unittest.mock import patch
        from doctor.cli import main
        calls=[]
        with patch('doctor.cli.signal.signal',side_effect=lambda *a:calls.append(a)), patch('doctor.benchmark.main',return_value=0) as dispatch:
            self.assertEqual(main(['--repository-root',str(ROOT),'benchmark','--help']),0)
        self.assertEqual([c[0] for c in calls],[signal.SIGTERM,signal.SIGINT,signal.SIGINT,signal.SIGTERM])
        dispatch.assert_called_once()

class TimeoutComparisonTests(unittest.TestCase):
    def test_new_timeout_after_clean_completed_run_is_regression(self):
        from doctor.models import RunRecord, EnvironmentFingerprint, Outcome, compare
        old=RunRecord('old',{},{},EnvironmentFingerprint('a','a'),exit_code=0)
        new=RunRecord('new',{},{},EnvironmentFingerprint('b','b'),timed_out=True)
        self.assertEqual(compare(old,new),Outcome.REGRESSED)
        old.verification={'status':'PASS'}
        self.assertEqual(compare(old,new),Outcome.REGRESSED)


if __name__ == '__main__':
    unittest.main()
