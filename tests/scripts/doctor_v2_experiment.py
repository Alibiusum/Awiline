#!/usr/bin/env python3
"""Research setup/oracles, separate from Doctor selection; no automatic downloads."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image

sys.dont_write_bytecode = True
REPO=Path(__file__).resolve().parents[2]
ROOT=REPO/'.awiline-dev/doctor-v2'
BUILD=REPO/'.awiline-dev/build/wine-11.0-ft-vulkan'
spec=importlib.util.spec_from_file_location('doctor_v1',REPO/'scripts/awiline-doctor-v1.py')
v1=importlib.util.module_from_spec(spec);sys.modules[spec.name]=v1;spec.loader.exec_module(v1)


def prepare():
    source=ROOT/'sources/Vertices.cpp'
    if v1.sha256_file(source)!='eafd032bbe86e1269b7756341998438badf56aeeca10fad190cbf48f2ff67731':raise ValueError('source hash mismatch')
    # Changes concern observability, fixed borderless client size and bounded lifetime only.
    text=source.read_text().replace('#include <d3d9.h>','#include <d3d9.h>\n#include <stdio.h>')
    text=text.replace('WS_OVERLAPPEDWINDOW, 100, 100, 300, 300','WS_POPUP, 100, 100, 300, 300')
    text=text.replace('UNREFERENCED_PARAMETER( hInst );','UNREFERENCED_PARAMETER( hInst );\n    SetProcessDPIAware();')
    text=text.replace('g_pd3dDevice->Present( NULL, NULL, NULL, NULL );', '''
    HRESULT presented = g_pd3dDevice->Present( NULL, NULL, NULL, NULL );
    static unsigned frames = 0;
    if (SUCCEEDED(presented)) ++frames;
    if (frames && frames % 30 == 0) {
        FILE *signal = fopen("graphics-signals.json", "wb");
        if(signal) { fprintf(signal, "{\\"api_detected\\":\\"d3d9\\",\\"device_created\\":true,\\"window_created\\":true,\\"frames_presented\\":%u}\\n",frames); fclose(signal); }
    }
    Sleep(16);
''')
    text=text.replace('while( msg.message != WM_QUIT )','DWORD started = GetTickCount();\n            while( msg.message != WM_QUIT )')
    text=text.replace('ZeroMemory( &msg, sizeof( msg ) );','ZeroMemory( &msg, sizeof( msg ) );')
    text=text.replace('if( PeekMessage(', 'if(GetTickCount()-started > 16000) PostMessage(hWnd, WM_CLOSE, 0, 0);\n                if( PeekMessage(')
    (ROOT/'sources/Vertices-observed.cpp').write_text(text)
    clean=v1.clone_prefix(REPO/'.awiline-dev/doctor-v1/clean-1/prefix',ROOT/'seed')
    folder=clean/'drive_c/subject';folder.mkdir()
    command=['i686-w64-mingw32-g++','-O2','-DUNICODE','-D_UNICODE','-municode','-static-libgcc','-static-libstdc++',str(ROOT/'sources/Vertices-observed.cpp'),'-ld3d9','-lgdi32','-o',str(folder/'subject.exe')]
    subprocess.run(command,check=True)
    (folder/'dxvk.conf').write_text('dxvk.enableAsync = False\n')
    # Independent CPU barycentric oracle: source vertex coordinates/colors, blue clear color.
    y,x=np.mgrid[0:300,0:300]
    a=(250-y)/200.; b=(x-50-.5*(250-y))/200.;c=1-a-b
    inside=(a>=0)&(b>=0)&(c>=0)
    rgb=np.empty((300,300,3),dtype=np.uint8);rgb[:]=[0,0,255]
    interpolated=np.stack([255*a,255*(b+c),255*c],axis=2)
    rgb[inside]=np.clip(np.rint(interpolated[inside]),0,255).astype(np.uint8)
    reference=ROOT/'reference-triangle.png';Image.fromarray(rgb).save(reference)
    oracle={'schema_version':1,'reference':str(reference),'reference_sha256':v1.sha256_file(reference),
            'source':'CPU barycentric interpolation of MIT Microsoft tutorial vertices; independent of backend execution',
            'dimensions':[300,300],'colorspace':'sRGB','crop':None,'alpha_background':[0,0,0],
            'threshold':.98,'pixel_tolerance':8,'progress_delta':.02,'max_score_spread':.01,
            'fixed_scene':True,'capture_trigger':{'minimum_frames':60,'samples':3,'interval_seconds':1},
            'created_at':v1.datetime.now(v1.timezone.utc).isoformat()}
    v1.write_json(ROOT/'oracle-triangle.json',oracle)
    v1.write_json(ROOT/'setup-registration.json',{'command':command,'executable':v1.analyze_pe(folder/'subject.exe'),
                  'source_sha256':v1.sha256_file(source),'instrumented_source_sha256':v1.sha256_file(ROOT/'sources/Vertices-observed.cpp'),
                  'license':'MIT','threshold_frozen_before_backend_runs':True,'oracle_sha256':v1.sha256_file(ROOT/'oracle-triangle.json')})


def prepare_clear():
    source=ROOT/'sources/CreateDevice.cpp'
    if v1.sha256_file(source)!='98f4342fd0668f5671df05b4c3be9e69da53addb5d301b53c4b4a1ccf221af0f':raise ValueError('source hash mismatch')
    text=source.read_text().replace('#include <d3d9.h>','#include <d3d9.h>\n#include <stdio.h>')
    text=text.replace('WS_OVERLAPPEDWINDOW, 100, 100, 300, 300','WS_POPUP, 100, 100, 300, 300')
    text=text.replace('UNREFERENCED_PARAMETER( hInst );','UNREFERENCED_PARAMETER( hInst );\n    SetProcessDPIAware();')
    # Same observability as the triangle; the Clear scene itself remains unchanged.
    instrumented=(ROOT/'sources/Vertices-observed.cpp').read_text()
    present=instrumented.split('    HRESULT presented = ')[1].split('\n}')[0]
    text=text.replace('g_pd3dDevice->Present( NULL, NULL, NULL, NULL );','HRESULT presented = '+present)
    old='''        while( GetMessage( &msg, NULL, 0, 0 ) )
        {
            TranslateMessage( &msg );
            DispatchMessage( &msg );
        }'''
    new='''        ZeroMemory(&msg,sizeof(msg));
        DWORD started=GetTickCount();
        while(msg.message != WM_QUIT) {
            if(GetTickCount()-started>16000) PostMessage(hWnd,WM_CLOSE,0,0);
            if(PeekMessage(&msg,NULL,0,0,PM_REMOVE)) { TranslateMessage(&msg); DispatchMessage(&msg); }
            else Render();
        }'''
    if old not in text:raise ValueError('upstream message loop changed')
    text=text.replace(old,new)
    observed=ROOT/'sources/CreateDevice-observed.cpp';observed.write_text(text)
    prefix=v1.clone_prefix(REPO/'.awiline-dev/doctor-v1/clean-1/prefix',ROOT/'clear-seed')
    folder=prefix/'drive_c/second';folder.mkdir()
    command=['i686-w64-mingw32-g++','-O2','-DUNICODE','-D_UNICODE','-municode','-static-libgcc','-static-libstdc++',str(observed),'-ld3d9','-lgdi32','-o',str(folder/'other.exe')]
    subprocess.run(command,check=True)
    (folder/'dxvk.conf').write_text('dxvk.enableAsync = False\n')
    reference=ROOT/'reference-clear.png';Image.new('RGB',(300,300),(0,0,255)).save(reference)
    oracle={**json.loads((ROOT/'oracle-triangle.json').read_text()),'reference':str(reference),
            'reference_sha256':v1.sha256_file(reference),'source':'D3D9 Clear(0,0,255) from Microsoft Tutorial01; constant mathematical framebuffer',
            'created_at':v1.datetime.now(v1.timezone.utc).isoformat()}
    v1.write_json(ROOT/'oracle-clear.json',oracle)
    v1.write_json(ROOT/'clear-registration.json',{'command':command,'executable':v1.analyze_pe(folder/'other.exe'),
                  'source_sha256':v1.sha256_file(source),'instrumented_source_sha256':v1.sha256_file(observed),
                  'license':'MIT','oracle_sha256':v1.sha256_file(ROOT/'oracle-clear.json')})


if __name__=='__main__':
    if sys.argv[1:]==['clear']:prepare_clear()
    else:prepare()
