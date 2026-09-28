"""Benchmark-only control gate. Does not import or modify Doctor diagnosis."""
import json
from pathlib import Path
import subprocess
import time

GEOMETRY = [320, 240]


def invoke_json(command):
    result = subprocess.run([str(p) for p in command], capture_output=True, text=True, timeout=12)
    data = json.loads(result.stdout)
    if result.returncode:
        raise ValueError(data.get('error', 'control/capture command failed'))
    return data


def validate_frame(path, capture, pid):
    from PIL import Image
    result = {'passed': False}
    try:
        if not capture.get('capture_available') or capture.get('pid') != pid or capture.get('on_screen') is not True:
            raise ValueError('control PID/window is unavailable or not on the visible Space')
        points = capture.get('window_points', [])
        scale = capture.get('point_pixel_scale', 0)
        if len(points) != 2 or any(abs(a-b) > 2 for a,b in zip(points, GEOMETRY)) or not 0.5 <= scale <= 4:
            raise ValueError('control geometry/scale mismatch')
        with Image.open(path) as image:
            image.load()
            if list(image.size) != [capture.get('width'),capture.get('height')] or any(abs(a-b*scale) > 2 for a,b in zip(image.size, GEOMETRY)):
                raise ValueError('captured frame geometry mismatch')
            # Compare central patches, away from window edges and quadrant seams.
            rgba = image.convert('RGBA').resize((32,24))
            colors = [(255,0,0),(0,255,0),(0,0,255),(255,255,255)]
            checked = matched = opaque = nonblack = 0
            for index,color in enumerate(colors):
                x,y = (index % 2)*16+6, (index // 2)*12+4
                for dx in range(4):
                    for dy in range(4):
                        pixel = rgba.getpixel((x+dx,y+dy));checked += 1
                        opaque += pixel[3] >= 250
                        nonblack += max(pixel[:3]) > 24
                        matched += all(abs(a-b) <= 24 for a,b in zip(pixel[:3],color))
            result.update(geometry=list(image.size), opaque_fraction=opaque/checked,
                          nonblack_fraction=nonblack/checked, content_match=matched/checked)
            if min(result['opaque_fraction'],result['nonblack_fraction'],result['content_match']) < .95:
                raise ValueError('empty/black/transparent or unexpected control content')
        result['passed'] = True
    except (OSError, ValueError, TypeError) as error:
        result['error'] = str(error)
    return result


def preflight(config, output):
    """Bounded native-only probe; failure cannot consume a held-out sample."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    result = {'status':'FAIL','reason':'INFRASTRUCTURE_FAILURE','held_out_launches':0,
              'stage':'permission/framework','control_pid':None}
    process = None
    try:
        status = invoke_json([config['control_tool'], '--status'])
        result['availability'] = status
        if status.get('screen_recording') is not True or status.get('screen_capture_kit') is not True:
            raise ValueError('Screen Recording permission or ScreenCaptureKit unavailable')
        result['stage'] = 'control-window'
        ready = output / 'control.json'
        with (output/'control.stdout').open('w') as stdout, (output/'control.stderr').open('w') as stderr:
            process = subprocess.Popen([str(config['control_tool']), '--control', str(ready)], stdout=stdout, stderr=stderr)
            result['control_pid'] = process.pid
            deadline = time.monotonic()+4
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(.05)
            if not ready.exists():
                raise ValueError('synthetic control window unavailable')
            identity = json.loads(ready.read_text())
            if identity.get('pid') != process.pid or identity.get('geometry') != GEOMETRY:
                raise ValueError('synthetic control identity mismatch')
            result['stage'] = 'capture'
            capture = invoke_json([config['capture_tool'], str(process.pid), output/'control.png'])
            result['capture'] = capture
            result['frame'] = validate_frame(output/'control.png', capture, process.pid)
            if not result['frame']['passed']:
                raise ValueError(result['frame'].get('error','invalid frame'))
            result.update(status='PASS',reason=None,stage='complete')
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result['error'] = str(error)
    finally:
        if process is not None:
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill();process.wait(timeout=3)
            result['control_exit_code'] = process.returncode
        (output/'result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    return result


def capture_assessment(result):
    """An assessment overlay only. Never edits a Doctor report or refunds a launch."""
    for run in [result.baseline, *result.retries]:
        if run is None:
            continue
        captures = run.verification.get('captures', []) + run.graphics.get('captures', [])
        if any(c.get('capture_available') is False for c in captures):
            return 'CAPTURE_INFRASTRUCTURE_LIMITATION'
    return None
