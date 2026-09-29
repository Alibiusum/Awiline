"""Capability-only managed provider gates; never application identities."""
import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from doctor.engine import candidate_gate
from doctor.models import RunRecord, EnvironmentFingerprint, FailureEvidence, Incident, Candidate


def baseline():
    incident = Incident('clr', 'MANAGED_BOOTSTRAP', 'wine.log', 'wine.log:1', 1,
                        'mscoree.dll not found, IL-only binary cannot be loaded',
                        causal_role='PRIMARY', required_capability='CLR_BOOTSTRAP',
                        disposition='TERMINAL', capability_inference='KNOWN_REQUIRED',
                        ownership='PROCESS_ATTRIBUTED', target_scope='TARGET')
    return RunRecord('baseline', {'architecture':'x86','clr_header':True,
                     'clr_metadata':{'il_only':True,'requires_32bit':True}}, {},
                     EnvironmentFingerprint('opaque','inventory.json'),
                     failure=FailureEvidence('MANAGED_BOOTSTRAP'), exit_code=53,
                     incidents=[incident], primary_incident='clr',
                     effective_capabilities={'CLR_BOOTSTRAP':{'state':'DISABLED','file_present':True}})


class ManagedGateTests(unittest.TestCase):
    def test_direct_required_clr_can_enter_existing_gate(self):
        self.assertTrue(candidate_gate(baseline()))

    def test_unresolved_or_secondary_managed_failure_cannot_enter_gate(self):
        for change,value in [('capability_inference','UNKNOWN'),('capability_inference','SUSPECTED'),
                             ('causal_role','SECONDARY'),('disposition','UNKNOWN')]:
            with self.subTest(change=change,value=value):
                b=baseline();setattr(b.incidents[0],change,value)
                self.assertFalse(candidate_gate(b))

    def test_unvalidated_managed_candidate_is_rejected(self):
        c=Candidate('mono','managed_provider','observed CLR requirement',
                    {'CLR_BOOTSTRAP':{'before':'DISABLED','planned':'AVAILABLE'}},{})
        self.assertFalse(candidate_gate(baseline(),c))


class ProviderTests(unittest.TestCase):
    def setUp(self):
        import tempfile, json, hashlib
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.prefix=self.root/'prefix';self.prefix.mkdir()
        self.manifest=Path(__file__).resolve().parents[2]/'doctor/wine-mono.json'
        self.spec=json.loads(self.manifest.read_text());self.spec['host_architecture']=__import__('platform').machine()
        package=self.root/'package.msi';package.write_bytes(bytes.fromhex('d0cf11e0a1b11ae1')+b'synthetic')
        self.spec['package']='package.msi';self.spec['sha256']=hashlib.sha256(package.read_bytes()).hexdigest()
        self.path=self.root/'provider.json';self.path.write_text(json.dumps(self.spec))
        self.b=baseline();self.b.runtime={**self.spec['runtime'],'features':{'x86':True}}
        self.b.effective_capabilities['CLR_BOOTSTRAP'].update(environment_override='',registry_override=None)

    def choices(self):
        from doctor.managed import candidate_for
        return candidate_for(self.b,self.prefix,str(self.path))[0]

    def test_capability_candidate_and_renaming_invariance(self):
        first=self.choices();self.assertEqual(len(first),1)
        self.assertEqual(first[0].kind,'managed_provider')
        first[0].payload['validated']=True
        self.assertTrue(candidate_gate(self.b,first[0]))
        for identity in ['renamed.exe','totally-unrelated.exe']:
            self.b.executable.update(name=identity,sha256=identity,path='/opaque/'+identity)
            self.assertEqual(self.choices()[0].changes,first[0].changes)

    def test_reject_missing_tampered_payload(self):
        (self.root/'package.msi').write_bytes(b'tampered');self.assertEqual(self.choices(),[])
        (self.root/'package.msi').unlink();self.assertEqual(self.choices(),[])

    def test_reject_runtime_architecture_and_native_targets(self):
        original=copy.deepcopy(self.b)
        mutations=[lambda b:b.runtime.update(wine_sha256='0'*64),
                   lambda b:b.runtime.update(config_sha256='0'*64),
                   lambda b:b.executable.update(architecture='x64'),
                   lambda b:b.executable.update(clr_header=False),
                   lambda b:b.executable['clr_metadata'].update(il_only=False),
                   lambda b:b.executable['clr_metadata'].update(requires_32bit=False),
                   lambda b:b.effective_capabilities['CLR_BOOTSTRAP'].update(state='AVAILABLE'),
                   lambda b:b.effective_capabilities['CLR_BOOTSTRAP'].update(registry_override='native'),
                   lambda b:setattr(b.incidents[0],'capability_inference','UNKNOWN')]
        for change in mutations:
            self.b=copy.deepcopy(original);change(self.b);self.assertEqual(self.choices(),[])

    def test_existing_runtime_is_not_overwritten(self):
        (self.prefix/'drive_c/windows/mono').mkdir(parents=True);self.assertEqual(self.choices(),[])

    def test_path_traversal_manifest_rejected(self):
        import json
        self.spec['installed_files']['../outside']='a'*64;self.path.write_text(json.dumps(self.spec));self.assertEqual(self.choices(),[])

    def test_install_refuses_non_retry_or_external_prefix_before_process(self):
        from doctor.managed import install
        plan=self.choices()[0].payload
        with self.assertRaises(ValueError):install(plan,self.b.runtime,self.prefix,self.root)

    def test_blocker_removal_never_verifies_success_without_oracle(self):
        from doctor.models import compare,Outcome
        old=baseline();new=copy.deepcopy(old);new.failure=FailureEvidence();new.incidents=[];new.primary_incident=None;new.exit_code=None;new.timed_out=True;new.duration_seconds=24
        self.assertEqual(compare(old,new),Outcome.PROGRESSED);self.assertFalse(new.verified)

    def test_install_failure_preserves_receipt_and_cleans_only_retry(self):
        import json,hashlib,subprocess
        from unittest.mock import patch
        from doctor.managed import install
        wine=self.root/'wine';wine.write_bytes(b'synthetic runtime')
        self.spec['runtime']['wine_sha256']=hashlib.sha256(wine.read_bytes()).hexdigest()
        self.path.write_text(json.dumps(self.spec));self.b.runtime.update(self.spec['runtime']);self.b.runtime['wine_path']=str(wine)
        plan=self.choices()[0].payload
        (self.root/'experiment/seed/prefix').mkdir(parents=True)
        box=self.root/'experiment/retry-0';prefix=box/'prefix';(prefix/'drive_c').mkdir(parents=True)
        with patch('doctor.managed.subprocess.run',return_value=subprocess.CompletedProcess([],1603)) as run, patch('doctor.managed.engine') as adapter:
            from doctor.legacy import engine
            real=engine(1);adapter.return_value=real
            with patch.object(real,'stop_prefix_server') as stop:
                with self.assertRaises(subprocess.CalledProcessError):install(plan,self.b.runtime,prefix,box)
                self.assertEqual(stop.call_args.args[1]['WINEPREFIX'],str(prefix.resolve()))
            self.assertEqual(run.call_args.kwargs['env']['WINEPREFIX'],str(prefix.resolve()))
        self.assertEqual(json.loads((box/'managed-install.json').read_text())['status'],'FAILED')
        self.assertFalse((prefix/'.doctor-managed.json').exists())

    def test_known_required_without_validated_payload_has_no_candidate(self):
        from doctor.engine import candidates_for,candidate_status
        self.path.unlink()
        choices,notes=candidates_for(self.b,self.prefix,Path('opaque.exe'),{'managed_provider':str(self.path)},[],[],[],None)
        self.assertEqual(choices,[]);self.assertEqual(candidate_status(self.b,choices),'DIAGNOSED_NO_CANDIDATE')
        self.assertTrue(any('unavailable' in n.get('reason','') for n in notes))


if __name__=='__main__':unittest.main()
