import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

class LayoutTests(unittest.TestCase):
    def module(self):
        path = Path(__file__).resolve().parents[2] / 'launcher/layout.py'
        self.assertTrue(path.is_file(), 'shared standalone layout is missing')
        spec = importlib.util.spec_from_file_location('layout_test', path)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        return module

    def test_dev_and_packaged_roots(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            dev = module.Layout(root, anchor=root/'launcher/layout.py')
            self.assertEqual(dev.dev_root, root/'.awiline-dev')
            contents = root/'Awiline.app/Contents'
            anchor = contents/'Resources/app/launcher/layout.py'
            anchor.parent.mkdir(parents=True); anchor.touch()
            (contents/'Resources/standalone-layout').write_bytes(b'awiline-standalone-v1\n')
            data = root/'data'; data.mkdir()
            layout = module.Layout(data, anchor=anchor)
            self.assertEqual(layout.dev_root, data)
            self.assertEqual(layout.runtime_root, contents/'Frameworks/Wine')
            self.assertEqual(layout.code_root, contents/'Resources/app')
            self.assertEqual(layout.contents, contents)
            with self.assertRaises(ValueError): layout.bundle_path('../escape')

    def test_missing_or_wrong_marker_never_falls_back(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve(); anchor=root/'Awiline.app/Contents/Resources/app/launcher/layout.py'
            anchor.parent.mkdir(parents=True); anchor.touch()
            with self.assertRaises(ValueError): module.Layout(root/'data', anchor=anchor)
            (anchor.parents[2]/'standalone-layout').write_bytes(b'awiline-standalone-v1')
            with self.assertRaises(ValueError): module.Layout(root/'data', anchor=anchor)

    def test_data_override_must_be_absolute_owned_and_outside_bundle(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); anchor=root/'Awiline.app/Contents/Resources/app/launcher/layout.py'
            anchor.parent.mkdir(parents=True); anchor.touch()
            (anchor.parents[2]/'standalone-layout').write_bytes(b'awiline-standalone-v1\n')
            with patch.dict(os.environ, {'AWILINE_DATA_ROOT':'relative'}):
                with self.assertRaises(ValueError): module.Layout(anchor=anchor)
            with self.assertRaises(ValueError): module.Layout(anchor.parents[2],anchor=anchor)

    def test_marker_validation_bounds_reads_before_loading_contents(self):
        module=self.module()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve();anchor=root/'Awiline.app/Contents/Resources/app/launcher/layout.py'
            anchor.parent.mkdir(parents=True);anchor.touch()
            marker=anchor.parents[2]/'standalone-layout';marker.write_bytes(b'x'*1048576)
            with patch.object(Path,'read_bytes',side_effect=AssertionError('unbounded marker read')):
                with self.assertRaises(ValueError):module.Layout(root/'data',anchor=anchor)

if __name__ == '__main__': unittest.main()
