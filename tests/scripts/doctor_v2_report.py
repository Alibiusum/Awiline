#!/usr/bin/env python3
"""Archive actual v2 results; assertions prevent incomplete controls becoming G5."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode=True
REPO=Path(__file__).resolve().parents[2]
ROOT=REPO/'.awiline-dev/doctor-v2'
OUT=REPO/'docs/research/doctor-v2-artifacts'
sys.path.insert(0,str(REPO/'scripts'))
import awiline_doctor_graphics as graphics


def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def export():
    names=['final-cold-1','final-cold-2-renamed','confirmed-fresh']
    reports={name:read(ROOT/name/'report.json') for name in names}
    oracle=read(ROOT/'oracle-triangle.json')
    repeated={}
    for profile in ('opengl','vulkan','d9vk'):
        scores=[]
        for report in reports.values():
            record=next(r for r in [report['baseline'],*report['candidates']] if r['runtime']['graphics_backend']['changes']['renderer']==profile)
            assert record['exit_code']==0 and record['source_unchanged'] and record['graphics']['capture_available'] and record['graphics']['visible_window']
            assert len(record['within_run_scores'])==3 and record['within_run_spread']<=oracle['max_score_spread']
            scores.append(record['score'])
        repeated[profile]=graphics.validate_repeats(scores,oracle)
    assert all(x<oracle['threshold'] for x in repeated['opengl']['scores'])
    assert repeated['d9vk']['reliable_success'] and repeated['vulkan']['reliable_success']
    for report in reports.values():assert report['outcome']=='FUNCTIONAL_SUCCESS'
    fresh=reports['confirmed-fresh']
    assert fresh['selected']=='z-path' and fresh['candidates'][-1]['id']=='z-path'
    controls={name:read(ROOT/name/'report.json') for name in ('confirmed-negative','confirmed-second')}
    for control in controls.values():
        assert control['outcome']=='NO_GRAPHICS_FAILURE' and control['selected'] is None and control['candidates']==[]
    native=read(ROOT/'confirmed-native/report.json')
    assert native['exit_code']==0 and len(native['captures'])==3
    assert all(c['capture_available'] and c['metrics']['score']>=oracle['threshold'] for c in native['captures'])
    fp=read(ROOT/'false-positive-controls.json')
    assert all(c['score']>=oracle['threshold'] for c in fp['controls'].values())
    OUT.mkdir(parents=True,exist_ok=True)
    copies={
        'reference.png':ROOT/'reference-triangle.png',
        'baseline-opengl.png':ROOT/'final-cold-1/baseline/capture-0-normalized.png',
        'candidate-d9vk.png':ROOT/'final-cold-1/candidate-0/capture-0-normalized.png',
        'candidate-wined3d-vulkan.png':ROOT/'final-cold-1/candidate-1/capture-0-normalized.png',
        'fresh-baseline.png':ROOT/'confirmed-fresh/baseline/capture-0-normalized.png',
        'second-clear.png':ROOT/'confirmed-second/baseline/capture-0-normalized.png',
        'native-calibration.png':ROOT/'confirmed-native/capture-0-normalized.png',
        'oracle.json':ROOT/'oracle-triangle.json',
        'oracle-clear.json':ROOT/'oracle-clear.json',
        'catalog.json':ROOT/'catalog.json',
        'setup-registration.json':ROOT/'setup-registration.json',
        'clear-registration.json':ROOT/'clear-registration.json',
        'incidents.json':ROOT/'research-incidents.json',
        'LICENSE-Microsoft':ROOT/'sources/LICENSE-Microsoft',
    }
    for name,path in copies.items():shutil.copyfile(path,OUT/name)
    # Preserve the exact compiled source bytes (including upstream whitespace).
    for name in ('Vertices-observed.cpp','CreateDevice-observed.cpp'):
        with gzip.GzipFile(str(OUT/(name+'.gz')),'wb',mtime=0) as out:out.write((ROOT/'sources'/name).read_bytes())
    raw=[];registrations=[];logs=[]
    invalid={'final-fresh-all-spaces','negative-all-spaces','second-clear-all-spaces'}
    for path in sorted(ROOT.glob('*/*/run.json')):
        record=read(path);trial=path.parent.parent.name
        raw.append({'trial':trial,'path':str(path),'record_sha256':sha(path),'excluded_from_efficacy':trial in invalid,'record':record})
        log=Path(record['wine_log'])
        if log.exists():logs.append({'path':str(log),'sha256':sha(log),'text':log.read_text(errors='replace')})
    for path in sorted(ROOT.glob('*/before-diagnosis.json')):
        registrations.append({'path':str(path),'sha256':sha(path),'registration':read(path)})
    with gzip.GzipFile(str(OUT/'raw-run-records.json.gz'),'wb',mtime=0) as out:
        out.write(json.dumps({'runs':raw,'registrations':registrations,'logs':logs},sort_keys=True).encode())
    inventories=[]
    for name in [*names,*controls]:
        for path in sorted((ROOT/name).glob('*/environment-before.json')):
            inventories.append({'path':str(path),'sha256':sha(path),'inventory':read(path)})
    with gzip.GzipFile(str(OUT/'environment-inventories.json.gz'),'wb',mtime=0) as out:
        out.write(json.dumps(inventories,sort_keys=True).encode())
    engine=[REPO/'scripts'/name for name in ('awiline-doctor-v2.py','awiline_doctor_graphics.py','doctor-capture-window.swift')]
    banned=['BasicHLSL','Vertices','CreateDevice.cpp','subject.exe','ae07dffb','wined3d-opengl','d9vk-vulkan','z-path']
    hits=[{'file':str(path),'term':term} for path in engine for term in banned if term in path.read_text()]
    assert not hits
    evidence={'schema_version':1,'status':'G5','verdict':'PROMISING EVIDENCE','failure_class':'GRAPHICS_OUTPUT',
        'oracle':oracle,'oracle_registration_sha256':sha(ROOT/'oracle-triangle.json'),
        'repeats':repeated,'final_reports':reports,'negative_and_generalization':controls,
        'native_calibration':native,'false_positive_controls':fp,'incidents':read(ROOT/'research-incidents.json'),
        'app_identity_used_for_decisions':False,'llm_vision_in_runtime':False,'hardcode_audit':{'terms':banned,'hits':hits},
        'code_sha256':{p.name:sha(p) for p in engine},'runtime_catalog':read(ROOT/'catalog.json'),
        'host':{'macos':'26.6.2','build':'25G83','architecture':'arm64','gpu':'Apple M2','python':'3.9.6','swift':'6.3.2','mingw_gcc':'16.1.0','pillow':'11.3.0','numpy':'2.0.2'},
        'artifacts':{p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(OUT.iterdir()) if p.is_file()}}
    (REPO/'docs/research/doctor-v2-evidence.json').write_text(json.dumps(evidence,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':evidence['status'],'repeats':repeated,'hardcode_hits':hits,'archived_runs':len(raw)},indent=2))


if __name__=='__main__':export()
