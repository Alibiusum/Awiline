import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
import numpy as np

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/awiline_doctor_graphics.py'


class GraphicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert SCRIPT.exists(), 'graphics measurement implementation not created yet'
        spec = importlib.util.spec_from_file_location('doctor_graphics', SCRIPT)
        cls.d = importlib.util.module_from_spec(spec); sys.modules[spec.name] = cls.d; spec.loader.exec_module(cls.d)

    def oracle(self):
        return {'dimensions': [64, 64], 'crop': None, 'colorspace': 'sRGB', 'alpha_background': [0,0,0],
                'threshold': 0.98, 'pixel_tolerance': 8, 'progress_delta': 0.02, 'max_score_spread': 0.01}

    def scene(self):
        a = np.zeros((64,64,3), dtype=np.uint8)
        a[8:56,8:32] = [210,80,40]; a[8:56,32:56] = [40,130,200]
        return Image.fromarray(a)

    def test_normalization_retina_crop_alpha_and_dimensions(self):
        img = Image.new('RGBA', (132,132), (255,0,0,128))
        oracle = {**self.oracle(), 'crop':[2,2,128,128]}
        result = self.d.normalize_image(img, oracle)
        self.assertEqual(result.shape, (64,64,3))
        self.assertTrue(np.all(result[:,:,0] == 128)); self.assertTrue(np.all(result[:,:,1:] == 0))
        with self.assertRaises(ValueError): self.d.normalize_image(img, {**oracle,'crop':[130,130,128,128]})

    def test_metrics_deterministic_and_threshold(self):
        oracle = self.oracle()
        a = self.d.normalize_image(self.scene(), oracle)
        one = self.d.render_score(a,a,oracle); two = self.d.render_score(a,a,oracle)
        self.assertEqual(one,two); self.assertEqual(one['score'],1)
        wrong = np.zeros_like(a)
        self.assertLess(self.d.render_score(wrong,a,oracle)['score'], oracle['threshold'])

    def test_icc_conversion_preserves_alpha(self):
        from PIL import ImageCms
        image=Image.new('RGBA',(64,64),(255,0,0,128))
        expected=self.d.normalize_image(image,self.oracle())
        image.info['icc_profile']=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
        np.testing.assert_array_equal(self.d.normalize_image(image,self.oracle()),expected)

    def test_harmless_color_and_antialias_variation(self):
        oracle=self.oracle(); a=self.d.normalize_image(self.scene(),oracle)
        variation=np.clip(a.astype(int)+2,0,255).astype(np.uint8)
        self.assertGreaterEqual(self.d.render_score(variation,a,oracle)['score'],oracle['threshold'])
        variation=a.copy(); variation[8,:, :] = (variation[8].astype(int)+variation[7])//2
        self.assertGreaterEqual(self.d.render_score(variation,a,oracle)['score'],oracle['threshold'])

    def test_baseline_good_and_capture_unavailable(self):
        signals={'device_created':True,'window_created':True,'frames_presented':60,'capture_available':True}
        self.assertEqual(self.d.classify_graphics(signals,1,self.oracle()),'NO_GRAPHICS_FAILURE')
        self.assertEqual(self.d.classify_graphics(signals,0.4,self.oracle()),'GRAPHICS_OUTPUT')
        self.assertEqual(self.d.classify_graphics({**signals,'capture_available':False},None,self.oracle()),'UNMEASURABLE')
        self.assertEqual(self.d.classify_graphics({**signals,'device_created':False},None,self.oracle()),'GRAPHICS_INIT')
        self.assertEqual(self.d.classify_graphics({**signals,'frames_presented':None},0.4,self.oracle()),'UNMEASURABLE')
        self.assertEqual(self.d.classify_graphics({**signals,'visible_window':False},0.4,self.oracle()),'UNMEASURABLE')

    def catalog(self):
        return [dict(id='base',available=True,apis=['d3d9'],architectures=['x86'],host_architectures=['arm64'],changes={}),
                dict(id='other',available=True,apis=['d3d9'],architectures=['x86'],host_architectures=['arm64'],changes={'renderer':'value'}),
                dict(id='unrelated',available=True,apis=['d3d11'],architectures=['x86'],host_architectures=['arm64'],changes={'renderer':'another'}),
                dict(id='missing',available=False,apis=['d3d9'],architectures=['x86'],host_architectures=['arm64'],changes={'renderer':'absent'})]

    def test_rank_is_api_arch_host_compatible_order_and_name_independent(self):
        catalog=self.catalog()
        ranked=self.d.rank_graphics_candidates(catalog[0],catalog,'d3d9','x86','arm64')
        self.assertEqual([c['id'] for c in ranked],['other'])
        self.assertEqual(ranked,self.d.rank_graphics_candidates(catalog[0],list(reversed(catalog)),'d3d9','x86','arm64'))
        self.assertEqual(self.d.rank_graphics_candidates(catalog[0],catalog,'d3d9','x64','arm64'),[])
        # No executable name/hash or oracle identity is accepted by the ranking API.
        import inspect
        self.assertEqual(list(inspect.signature(self.d.rank_graphics_candidates).parameters), ['baseline','catalog','api','architecture','host'])

    def test_outcomes_and_best_candidate_depend_on_scores(self):
        o=self.oracle()
        self.assertEqual(self.d.graphics_progress(.5,.7,o),'PROGRESSED')
        self.assertEqual(self.d.graphics_progress(.5,.99,o),'FUNCTIONAL_SUCCESS')
        self.assertEqual(self.d.graphics_progress(.5,.51,o),'SAME_FAILURE')
        self.assertEqual(self.d.graphics_progress(.5,.4,o),'REGRESSED')
        records=[{'id':'z','score':.99,'classification':'NO_GRAPHICS_FAILURE'}, {'id':'a','score':.65,'classification':'GRAPHICS_OUTPUT'}]
        self.assertEqual(self.d.select_best(records)['id'],'z')
        self.assertEqual(self.d.select_best(list(reversed(records)))['id'],'z')
        records[0]['score']=.6
        self.assertEqual(self.d.select_best(records)['id'],'a')

    def test_repeat_variance_and_missing_samples(self):
        o=self.oracle()
        self.assertTrue(self.d.validate_repeats([.991,.992,.991],o)['reliable_success'])
        self.assertFalse(self.d.validate_repeats([.99,.90,.99],o)['reliable_success'])
        self.assertFalse(self.d.validate_repeats([.99],o)['reliable_success'])
        self.assertFalse(self.d.validate_repeats([.99,None,.99],o)['reliable_success'])

    def test_invalid_metric_input_cannot_pass(self):
        for shape in [(1,1,3),(0,2,3)]:
            with self.assertRaises(ValueError):self.d.render_score(np.zeros(shape),np.ones(shape),self.oracle())
        with self.assertRaises(ValueError):self.d.render_score(np.full((2,2,3),np.nan),np.zeros((2,2,3)),self.oracle())


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('doctor_graphics_runner',SCRIPT.with_name('awiline-doctor-v2.py'))
        cls.r=importlib.util.module_from_spec(spec);sys.modules[spec.name]=cls.r;spec.loader.exec_module(cls.r)

    def test_environment_cannot_escape_isolation(self):
        for key in ['WINEPREFIX','HOME','TMPDIR','PATH','LD_PRELOAD']:
            with self.assertRaises(ValueError):self.r.validate_environment({'environment':{key:'/elsewhere'}})

    def test_baseline_never_replaced_with_worse_candidate(self):
        base={'id':'a','score':.9,'classification':'GRAPHICS_OUTPUT'}
        other={'id':'b','score':.8,'classification':'GRAPHICS_OUTPUT'}
        self.assertIsNone(self.r.select_improvement(base,[other],{'threshold':.98,'progress_delta':.02}))

    def test_capture_timeout_retained_as_unmeasurable(self):
        from unittest.mock import patch
        import subprocess
        with patch.object(self.r.subprocess,'run',side_effect=subprocess.TimeoutExpired('capture',15)):
            result=self.r.capture('capture',1,Path('unused.png'),{},None)
        self.assertFalse(result['capture_available'])
        self.assertIn('timeout',result['error'].lower())

    def test_baseline_good_skips_retry_without_probe_flag(self):
        from unittest.mock import patch
        good={'id':'base','score':1.,'classification':'NO_GRAPHICS_FAILURE','graphics':{'api_detected':'d3d9'}}
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);exe=root/'a.exe';exe.write_bytes(b'unused');oracle=root/'oracle.json';oracle.write_text('{}')
            with patch.object(self.r,'load_catalog',return_value=[{'id':'base'}]),patch.object(self.r.v1,'analyze_pe',return_value={'architecture':'x86'}),patch.object(self.r,'run_graphics',return_value=good) as run:
                result=self.r.experiment(root,exe,'unused','base',oracle,root/'out',exe)
            self.assertEqual(run.call_count,1);self.assertEqual(result['candidates'],[]);self.assertIsNone(result['selected'])


if __name__=='__main__': unittest.main()
