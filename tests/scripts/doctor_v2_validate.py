#!/usr/bin/env python3
"""Reproduce v2 controls after final-cold-1. Research names stay outside Doctor."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import numpy as np
from PIL import Image

sys.dont_write_bytecode=True
REPO=Path(__file__).resolve().parents[2]
ROOT=REPO/'.awiline-dev/doctor-v2'
spec=importlib.util.spec_from_file_location('v2_validation',REPO/'scripts/awiline-doctor-v2.py')
d=importlib.util.module_from_spec(spec);sys.modules[spec.name]=d;spec.loader.exec_module(d)
BUILD=REPO/'.awiline-dev/build/wine-11.0-ft-vulkan'


def fresh_seed():
    seed=ROOT/'fresh-clean';seed.mkdir();prefix=seed/'prefix';prefix.mkdir()
    env={**d.v1.isolated_env(seed),'WINEDEBUG':'-all'}
    command=[str(BUILD/'wine'),'wineboot','--init']
    with (seed/'wineboot.log').open('wb') as log:
        result=subprocess.run(command,env=env,stdout=log,stderr=log,timeout=60)
    d.stop_server(BUILD,env)
    redirected=[]
    for directory,dirs,files in os.walk(prefix,followlinks=False):
        for name in dirs+files:
            path=Path(directory)/name
            if path.is_symlink() and seed not in path.resolve().parents:
                target=os.readlink(path);path.unlink()
                if target!='/':
                    replacement=prefix/'drive_c/isolated-user-data'/str(len(redirected))
                    replacement.mkdir(parents=True);path.symlink_to(replacement)
                redirected.append({'link':str(path),'old_target':target})
    d.v1.write_json(seed/'creation.json',{'command':command,'wineboot_exit':result.returncode,'redirected_links':redirected})
    if result.returncode:raise RuntimeError('fresh wineboot failed')
    shutil.copytree(ROOT/'seed/prefix/drive_c/subject',prefix/'drive_c/subject')
    return prefix


def native_calibration(name='native-calibration'):
    output=ROOT/name;output.mkdir()
    oracle=json.loads((ROOT/'oracle-triangle.json').read_text())
    with Image.open(oracle['reference']) as image:reference=d.graphics.normalize_image(image,oracle)
    command=[str(ROOT/'reference-window'),oracle['reference']]
    d.v1.write_json(output/'before.json',{'command':command,'executable_sha256':d.v1.sha256_file(command[0]),'reference_sha256':oracle['reference_sha256']})
    proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    captures=[]
    try:
        time.sleep(3)
        for i in range(3):
            captures.append(d.capture(ROOT/'capture-window',proc.pid,output/f'capture-{i}.png',oracle,reference))
            time.sleep(1)
        stdout,stderr=proc.communicate(timeout=15)
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(timeout=3)
    result={'exit_code':proc.returncode,'captures':captures,'stderr':stderr.decode(errors='replace')}
    d.v1.write_json(output/'report.json',result)
    print(json.dumps({'native_calibration':[c.get('metrics',{}).get('score') for c in captures]}),flush=True)


def validate():
    assert (ROOT/'final-cold-1/report.json').exists(), 'finish first run before validation'
    prefix=d.v1.clone_prefix(ROOT/'seed/prefix',ROOT/'renamed-seed')
    old=prefix/'drive_c/subject';moved=prefix/'drive_c/varied path/nested';moved.parent.mkdir()
    old.rename(moved);(moved/'subject.exe').rename(moved/'unlabelled.exe')
    d.experiment(prefix,moved/'unlabelled.exe',ROOT/'catalog-reversed.json','wined3d-opengl',ROOT/'oracle-triangle.json',ROOT/'final-cold-2-renamed',ROOT/'capture-window')
    prefix=fresh_seed()
    # Aliases additionally make the best measured candidate execute LAST.
    catalog=json.loads((ROOT/'catalog-reversed.json').read_text())
    alias={'wined3d-opengl':'baseline','wined3d-vulkan':'a-path','d9vk-vulkan':'z-path'}
    for item in catalog:item['id']=alias[item['id']]
    d.v1.write_json(ROOT/'catalog-aliased.json',catalog)
    d.v1.write_json(ROOT/'alias-provenance.json',alias)
    d.experiment(prefix,prefix/'drive_c/subject/subject.exe',ROOT/'catalog-aliased.json','baseline',ROOT/'oracle-triangle.json',ROOT/'final-fresh',ROOT/'capture-window')
    d.experiment(ROOT/'seed/prefix',ROOT/'seed/prefix/drive_c/subject/subject.exe',ROOT/'catalog.json','d9vk-vulkan',ROOT/'oracle-triangle.json',ROOT/'negative-baseline-good',ROOT/'capture-window')
    d.experiment(ROOT/'clear-seed/prefix',ROOT/'clear-seed/prefix/drive_c/second/other.exe',ROOT/'catalog.json','wined3d-opengl',ROOT/'oracle-clear.json',ROOT/'second-executable-clear',ROOT/'capture-window')
    native_calibration()
    oracle=json.loads((ROOT/'oracle-triangle.json').read_text())
    with Image.open(oracle['reference']) as image:ref=d.graphics.normalize_image(image,oracle)
    colors=np.clip(ref.astype(int)+2,0,255).astype(np.uint8)
    aa=ref.copy();aa[250]=(ref[250].astype(int)+ref[251])//2
    controls={name:d.graphics.render_score(value,ref,oracle) for name,value in [('color_plus_2',colors),('one_edge_row_antialias',aa),('identical_time_invariant',ref)]}
    for name,value in [('color_plus_2',colors),('one_edge_row_antialias',aa)]:Image.fromarray(value).save(ROOT/(name+'.png'))
    d.v1.write_json(ROOT/'false-positive-controls.json',{'threshold':oracle['threshold'],'controls':controls,'synthetic_perturbations':True})
    print(json.dumps({'false_positive_controls':controls}),flush=True)


if __name__=='__main__':
    if sys.argv[1:]==['confirmed-controls']:
        prefix=ROOT/'fresh-clean/prefix'
        d.experiment(prefix,prefix/'drive_c/subject/subject.exe',ROOT/'catalog-aliased.json','baseline',ROOT/'oracle-triangle.json',ROOT/'confirmed-fresh',ROOT/'capture-window')
        d.experiment(ROOT/'seed/prefix',ROOT/'seed/prefix/drive_c/subject/subject.exe',ROOT/'catalog.json','d9vk-vulkan',ROOT/'oracle-triangle.json',ROOT/'confirmed-negative',ROOT/'capture-window')
        d.experiment(ROOT/'clear-seed/prefix',ROOT/'clear-seed/prefix/drive_c/second/other.exe',ROOT/'catalog.json','wined3d-opengl',ROOT/'oracle-clear.json',ROOT/'confirmed-second',ROOT/'capture-window')
        native_calibration('confirmed-native')
    elif sys.argv[1:]==['resume-controls']:
        native_calibration('native-calibration-retry')
        prefix=ROOT/'fresh-clean/prefix'
        d.experiment(prefix,prefix/'drive_c/subject/subject.exe',ROOT/'catalog-aliased.json','baseline',ROOT/'oracle-triangle.json',ROOT/'final-fresh-retry',ROOT/'capture-window')
        d.experiment(ROOT/'seed/prefix',ROOT/'seed/prefix/drive_c/subject/subject.exe',ROOT/'catalog.json','d9vk-vulkan',ROOT/'oracle-triangle.json',ROOT/'negative-baseline-good-retry',ROOT/'capture-window')
        d.experiment(ROOT/'clear-seed/prefix',ROOT/'clear-seed/prefix/drive_c/second/other.exe',ROOT/'catalog.json','wined3d-opengl',ROOT/'oracle-clear.json',ROOT/'second-executable-clear-retry',ROOT/'capture-window')
    else:validate()
