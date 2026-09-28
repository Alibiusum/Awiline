#!/usr/bin/env python3
"""Isolated graphics-output experiments; no application-specific selection rules."""
import argparse
import importlib.util
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from PIL import Image

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from doctor.evidence import bounded_text
import awiline_doctor_graphics as graphics
_spec=importlib.util.spec_from_file_location('doctor_v1_graphics_base',Path(__file__).with_name('awiline-doctor-v1.py'))
v1=importlib.util.module_from_spec(_spec);sys.modules[_spec.name]=v1;_spec.loader.exec_module(v1)


def load_catalog(path):
    catalog=json.loads(Path(path).read_text())
    if len({c['id'] for c in catalog}) != len(catalog):raise ValueError('duplicate backend identity')
    for c in catalog:
        validate_environment(c)
        if not c.get('source') or not c.get('license'):raise ValueError('backend provenance required')
        for f in c['required_files']:
            if v1.sha256_file(f['path'])!=f['sha256']:raise ValueError('backend artifact changed')
        if not set(c.get('registry',{})).issubset({'renderer'}):raise ValueError('unsupported graphics registry mutation')
        for f in c.get('install_files',[]):
            if Path(f['name']).name!=f['name'] or not f['name'].lower().endswith('.dll'):raise ValueError('invalid app-local DLL target')
            if v1.sha256_file(f['path'])!=f['sha256']:raise ValueError('backend payload changed')
    return catalog


def validate_environment(backend):
    if not set(backend.get('environment',{})).issubset({'WINEDLLOVERRIDES'}):
        raise ValueError('only graphics DLL overrides are permitted; isolation environment is reserved')


def select_improvement(baseline, candidates, oracle):
    winner=graphics.select_best([baseline,*candidates])
    if winner is None or winner['id']==baseline['id']:return None
    progress=graphics.graphics_progress(baseline['score'],winner['score'],oracle)
    return winner if progress in {'PROGRESSED','FUNCTIONAL_SUCCESS'} else None


def stop_server(build,env):
    for flag in ('-k','-w'):
        result=subprocess.run([str(Path(build)/'server/wineserver'),flag],env=env,capture_output=True,timeout=15)
        # Wine returns 1 for -k when no lock owner exists; -w still verifies shutdown.
        if result.returncode not in ((0,1) if flag=='-k' else (0,)):result.check_returncode()


def apply_backend(backend,prefix,executable,sandbox,env):
    for item in backend.get('install_files',[]):
        dest=executable.parent/item['name']
        if dest.exists() or dest.is_symlink():raise ValueError('refusing to overwrite DLL')
        if v1.sha256_file(item['path'])!=item['sha256']:raise ValueError('DLL changed after registration')
        shutil.copyfile(item['path'],dest)
    with (sandbox/'configuration.log').open('wb') as log:
        for key,value in backend.get('registry',{}).items():
            subprocess.run([str(Path(backend['build'])/'wine'),'reg.exe','add',r'HKCU\Software\Wine\Direct3D',
                            '/v',key,'/t','REG_SZ','/d',value,'/f'],env=env,stdout=log,stderr=log,check=True,timeout=30)
    stop_server(backend['build'],env)


def capture(capture_tool,pid,path,oracle,reference):
    try:result=subprocess.run([str(capture_tool),str(pid),str(path)],capture_output=True,text=True,timeout=15)
    except subprocess.TimeoutExpired:return {'capture_available':False,'error':'capture timeout after 15 seconds'}
    except OSError as error:return {'capture_available':False,'error':str(error)}
    try:meta=json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError,IndexError):return {'capture_available':False,'error':result.stderr[-2000:]}
    if result.returncode or not meta.get('capture_available'):return meta
    try:
        with Image.open(path) as image:normalized=graphics.normalize_image(image,oracle)
        normalized_path=path.with_name(path.stem+'-normalized.png');Image.fromarray(normalized).save(normalized_path)
        return {**meta,'capture_path':str(path),'capture_hash':v1.sha256_file(path),
                'normalized_path':str(normalized_path),'metrics':graphics.render_score(normalized,reference,oracle)}
    except (ValueError,OSError) as e:return {**meta,'capture_available':False,'error':str(e)}


def run_graphics(backend,source,executable,oracle,output,capture_tool,arguments=()):
    validate_environment(backend)
    source=Path(source).resolve(); executable=Path(executable).resolve();output=Path(output).resolve()
    if source==output or source in output.parents:raise ValueError('output inside source')
    relative=executable.relative_to(source)
    runtime=v1.v0.read_manifest(Path(backend['build']),output.parent/'version-probe-prefix').serializable()
    runtime['graphics_backend']=backend
    source_before=v1.environment_fingerprint(source,runtime,backend.get('environment',{}))
    prefix=v1.clone_prefix(source,output);target=prefix/relative
    env={**v1.isolated_env(output),**backend.get('environment',{})}
    apply_backend(backend,prefix,target,output,env)
    telemetry=target.parent/'graphics-signals.json'
    if telemetry.exists():telemetry.unlink() # A cloned prior run cannot supply fresh frame evidence.
    before=v1.environment_fingerprint(prefix,runtime,backend.get('environment',{}))
    v1.write_json(output/'environment-before.json',before)
    if v1.sha256_file(oracle['reference'])!=oracle['reference_sha256']:raise ValueError('oracle image changed')
    # The oracle itself is not cropped: crop describes raw captures only.
    with Image.open(oracle['reference']) as image:reference=graphics.normalize_image(image,{**oracle,'crop':None})
    captures=[];capture_attempts=[];signals={};timed_out=False;observed={}
    start=time.monotonic();deadline=start+60;next_capture=start+4
    stdout=output/'stdout.txt';log=output/'wine.log'
    with stdout.open('wb') as out,log.open('wb') as err:
        process=subprocess.Popen([str(Path(backend['build'])/'wine'),str(target),*arguments],cwd=target.parent,env=env,
                                 stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
        try:
            while process.poll() is None and time.monotonic()<deadline:
                try:
                    if telemetry.exists():signals=json.loads(telemetry.read_text())
                except (OSError,ValueError):pass
                v1.process_observation(process.pid,observed)
                ready=signals.get('frames_presented',0)>=oracle['capture_trigger']['minimum_frames']
                if time.monotonic()>=next_capture and ready and len(captures)<oracle['capture_trigger']['samples']:
                    attempt=capture(capture_tool,process.pid,output/f'capture-{len(capture_attempts)}.png',oracle,reference)
                    capture_attempts.append(attempt)
                    if attempt.get('capture_available'):captures.append(attempt)
                    next_capture=time.monotonic()+oracle['capture_trigger']['interval_seconds']
                try:process.wait(timeout=.2)
                except subprocess.TimeoutExpired:pass
            timed_out=process.poll() is None
        finally:
            if process.poll() is None:
                try:os.killpg(process.pid,signal.SIGTERM)
                except ProcessLookupError:pass
                try:process.wait(timeout=3)
                except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
            stop_server(backend['build'],env)
    code=None if timed_out else process.returncode
    try:
        if telemetry.exists():signals=json.loads(telemetry.read_text())
    except (OSError,ValueError):pass
    good=[c for c in captures if c.get('capture_available') and 'metrics' in c]
    scores=[c['metrics']['score'] for c in good]
    score=min(scores) if len(scores)==oracle['capture_trigger']['samples'] else None
    signals.update(capture_available=score is not None,visible_window=any(c.get('on_screen',True) for c in good),capture_count=len(good))
    classification=graphics.classify_graphics(signals,score,oracle)
    if scores and max(scores)-min(scores)>oracle['max_score_spread']:classification='UNRELIABLE_CAPTURE'
    failure=v1.diagnose(bounded_text(log),v1.analyze_pe(target))
    if failure['failure_class']=='MISSING_DEPENDENCY':classification='MISSING_DEPENDENCY'
    elif code not in (0,None) or v1.v0.UNHANDLED_WINE_TEXT.search(bounded_text(log)):classification='PROCESS_FAILURE'
    if timed_out:classification='PROCESS_TIMEOUT'
    record={'id':backend['id'],'score':score,'classification':classification,'graphics':signals,'captures':captures,'capture_attempts':capture_attempts,
            'within_run_scores':scores,'within_run_spread':max(scores)-min(scores) if scores else None,
            'exit_code':code,'timed_out':timed_out,'duration_seconds':round(time.monotonic()-start,3),
            'executable':v1.analyze_pe(target),'environment_before':before['sha256'],'runtime':runtime,
            'loader_failure':failure,'processes':list(observed.values()),'wine_log':str(log),'stdout':str(stdout),
            'source_unchanged':source_before==v1.environment_fingerprint(source,runtime,backend.get('environment',{}))}
    v1.write_json(output/'run.json',record)
    print(json.dumps({'directory':str(output),'backend':backend['id'],'exit':code,'classification':classification,'scores':scores}),flush=True)
    if not record['source_unchanged']:raise RuntimeError('source changed')
    return record


def experiment(source,executable,catalog_path,baseline_id,oracle_path,output,capture_tool,arguments=(),probe_all=False):
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    catalog=load_catalog(catalog_path);oracle=json.loads(Path(oracle_path).read_text())
    baseline=next(c for c in catalog if c['id']==baseline_id)
    pe=v1.analyze_pe(executable)
    registration={'created_at':v1.datetime.now(v1.timezone.utc).isoformat(),'executable':pe,'runtime_catalog':catalog,
                  'oracle':oracle,'oracle_sha256':v1.sha256_file(oracle_path),'capture_tool_sha256':v1.sha256_file(capture_tool),
                  'source':str(Path(source).resolve()),'arguments':list(arguments),'baseline_id':baseline_id,'probe_all':probe_all,
                  'engine_sha256':{p.name:v1.sha256_file(p) for p in [Path(__file__),Path(graphics.__file__),Path(v1.__file__)]},
                  'host':{'architecture':platform.machine(),'macos':platform.mac_ver()[0]},
                  'candidate_selection_inputs':'API, architecture, host, available metadata and measured scores; no app identity'}
    v1.write_json(output/'before-diagnosis.json',registration)
    snapshot=output/'engine-snapshot';snapshot.mkdir()
    for path in [Path(__file__),Path(graphics.__file__),Path(v1.__file__),Path(capture_tool)]:
        shutil.copyfile(path,snapshot/path.name)
    old=run_graphics(baseline,source,executable,oracle,output/'baseline',capture_tool,arguments)
    results=[]
    # A separate research probe may measure all configs to establish actual availability;
    # ordinary Doctor never switches a baseline which already satisfies the oracle.
    if old['classification']=='GRAPHICS_OUTPUT' or probe_all:
        api=old['graphics'].get('api_detected')
        if api:
            for candidate in graphics.rank_graphics_candidates(baseline,catalog,api,pe['architecture'],platform.machine()):
                result=run_graphics(candidate,source,executable,oracle,output/f'candidate-{len(results)}',capture_tool,arguments)
                result['progress']=graphics.graphics_progress(old['score'],result['score'],oracle) if result['classification'] in {'GRAPHICS_OUTPUT','NO_GRAPHICS_FAILURE'} and old['score'] is not None else 'DIFFERENT_FAILURE'
                results.append(result)
    winner=select_improvement(old,results,oracle) if old['classification']=='GRAPHICS_OUTPUT' else None
    outcome='NO_GRAPHICS_FAILURE' if old['classification']=='NO_GRAPHICS_FAILURE' else old['classification']
    if old['classification']=='GRAPHICS_OUTPUT' and winner:outcome=graphics.graphics_progress(old['score'],winner['score'],oracle)
    report={'baseline':old,'candidates':results,'selected':winner['id'] if winner and old['classification']=='GRAPHICS_OUTPUT' else None,
            'outcome':outcome,'probe_all':probe_all}
    v1.write_json(output/'report.json',report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source-prefix','executable','catalog','oracle','output','capture-tool'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--baseline',required=True);p.add_argument('--probe-all',action='store_true')
    args=p.parse_args()
    experiment(args.source_prefix,args.executable,args.catalog,args.baseline,args.oracle,args.output,args.capture_tool,probe_all=args.probe_all)


if __name__=='__main__':main()
