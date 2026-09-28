"""Benchmark infrastructure only; never executes held-out applications."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PIL import Image, ImageDraw


def frame(path, color=None):
    image=Image.new('RGBA',(320,240),color or (255,255,255,255))
    if color is None:
        draw=ImageDraw.Draw(image)
        for box,c in [((0,0,159,119),'red'),((160,0,319,119),'lime'),((0,120,159,239),'blue')]:draw.rectangle(box,fill=c)
    image.save(path)


def metadata():
    return {'capture_available':True,'pid':123,'on_screen':True,'window_points':[320,240],
            'width':320,'height':240,'point_pixel_scale':1}


class FrameTests(unittest.TestCase):
    def test_frame_validation(self):
        from doctor.benchmark_capture import validate_frame
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'frame.png'
            self.assertFalse(validate_frame(p,metadata(),123)['passed'])
            p.write_bytes(b'');self.assertFalse(validate_frame(p,metadata(),123)['passed'])
            for color in ('black',(255,0,0,0)):
                frame(p,color);self.assertFalse(validate_frame(p,metadata(),123)['passed'])
            frame(p);self.assertTrue(validate_frame(p,metadata(),123)['passed'])
            for update in ({'pid':124},{'on_screen':False},{'window_points':[100,100]},{'width':1}):
                self.assertFalse(validate_frame(p,{**metadata(),**update},123)['passed'])
            frame(p,'gray');self.assertFalse(validate_frame(p,metadata(),123)['passed'])


class PreflightTests(unittest.TestCase):
    def test_permission_or_framework_failure_never_opens_control(self):
        from doctor.benchmark_capture import preflight
        for status in ({'screen_recording':False,'screen_capture_kit':True},
                       {'screen_recording':True,'screen_capture_kit':False}):
            with tempfile.TemporaryDirectory() as tmp, patch('doctor.benchmark_capture.invoke_json',return_value=status), patch('doctor.benchmark_capture.subprocess.Popen') as launch:
                r=preflight({'control_tool':'control','capture_tool':'capture'},Path(tmp)/'check')
                self.assertEqual(r['status'],'FAIL');launch.assert_not_called()
                self.assertEqual(r['held_out_launches'],0)
                self.assertTrue((Path(tmp)/'check/result.json').exists())

    def test_missing_control_fails(self):
        from doctor.benchmark_capture import preflight
        with tempfile.TemporaryDirectory() as tmp, patch('doctor.benchmark_capture.invoke_json',return_value={'screen_recording':True,'screen_capture_kit':True}), patch('doctor.benchmark_capture.subprocess.Popen',side_effect=OSError('control unavailable')):
            r=preflight({'control_tool':'missing','capture_tool':'capture'},Path(tmp)/'check')
            self.assertEqual(r['status'],'FAIL');self.assertIn('control unavailable',r['error'])


class HarnessTests(unittest.TestCase):
    def setup_suite(self, tmp):
        from doctor.benchmark import seal
        root=Path(tmp);oracle=root/'oracle.json';oracle.write_text('{}')
        lock={'repository_root':str(root),'catalog':{'path':'catalog','policy':{}},'inventory':{},
              'visual_preflight':{'control_tool':'control','capture_tool':'capture'}}
        registration={'lock_seal':'digest','inputs':{},'prefix_inputs':{},
                      'suite':{'cases':[{'id':'case','executable':'never-run.exe','oracle_path':str(oracle)}]}}
        return root,lock,registration,seal(registration)

    def test_failed_preflight_does_not_consume_sample(self):
        from doctor.benchmark import run_suite
        with tempfile.TemporaryDirectory() as tmp:
            root,lock,reg,digest=self.setup_suite(tmp)
            with patch('doctor.benchmark.verify'),patch('doctor.benchmark.assert_inventory'),patch('doctor.benchmark.validate_output'),patch('doctor.benchmark.load_oracle',return_value={'kind':'window_image'}),patch('doctor.benchmark.preflight',return_value={'status':'FAIL','reason':'INFRASTRUCTURE_FAILURE'}),patch('doctor.benchmark.run_program') as launch:
                r=run_suite(lock,'digest',reg,digest,root/'result')
                launch.assert_not_called();self.assertFalse(r['completed'])
                self.assertEqual(r['sample_launch_attempts'],0)
                self.assertFalse(r['results'])
                self.assertIn('INFRASTRUCTURE_FAILURE',str(r['errors']))
                self.assertFalse((root/'result/case').exists())

    def test_target_capture_failure_is_used_and_does_not_rewrite_diagnosis(self):
        from doctor.benchmark import run_suite
        from doctor.models import ExperimentResult,RunRecord,EnvironmentFingerprint
        baseline=RunRecord('baseline',{}, {},EnvironmentFingerprint('x','x'),
                           verification={'kind':'window_image','status':'UNAVAILABLE','captures':[{'capture_available':False,'error':'target hidden'}]})
        result=ExperimentResult(baseline=baseline,completed=True)
        with tempfile.TemporaryDirectory() as tmp:
            root,lock,reg,digest=self.setup_suite(tmp)
            with patch('doctor.benchmark.verify'),patch('doctor.benchmark.assert_inventory'),patch('doctor.benchmark.validate_output'),patch('doctor.benchmark.load_oracle',return_value={'kind':'window_image'}),patch('doctor.benchmark.preflight',return_value={'status':'PASS'}),patch('doctor.benchmark.run_program',return_value=result) as launch:
                r=run_suite(lock,'digest',reg,digest,root/'result')
                launch.assert_called_once();self.assertTrue(r['completed'])
                self.assertTrue(r['results'][0]['sample_used'])
                self.assertEqual(r['sample_launch_attempts'],1)
                self.assertEqual(r['results'][0]['assessment'],'CAPTURE_INFRASTRUCTURE_LIMITATION')
                self.assertEqual(baseline.failure.failure_class,'UNKNOWN')
                self.assertEqual(baseline.verification['status'],'UNAVAILABLE')

if __name__=='__main__':unittest.main()
