import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "awiline-doctor-v0.py"
spec = importlib.util.spec_from_file_location("awiline_doctor_v0", SCRIPT)
doctor = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = doctor
spec.loader.exec_module(doctor)


class DoctorTests(unittest.TestCase):
    def manifest(self, name, **features):
        return doctor.CapabilityManifest(name, "wine-11.0", Path("/tmp/wine"), features)

    def test_exit_zero_with_new_crash_is_failure(self):
        record = doctor.RunRecord("opaque.exe", "old", 0, None, 3.0, [{"path": "LogCrash.txt", "signature": "gdi32!ScriptString_pSize:access_violation"}], False)
        self.assertTrue(record.failed)

    def test_capability_diff_and_ranking_are_general(self):
        old = self.manifest("old", freetype=False, vulkan=False, wined3d=True)
        one = self.manifest("one", freetype=True, vulkan=False, wined3d=True)
        two = self.manifest("two", freetype=True, vulkan=True, wined3d=True)
        self.assertEqual(doctor.capability_diff(old, one), {"freetype": [False, True]})
        ranked = doctor.rank_candidates(old, [two, one], "TEXT_FONT")
        self.assertEqual([entry["runtime_id"] for entry in ranked], ["one", "two"])
        self.assertIn("TEXT_FONT", ranked[0]["reason"])

    def test_subsystem_classification(self):
        self.assertEqual(doctor.classify_subsystem("gdi32", "ScriptString_pSize"), "TEXT_FONT")
        self.assertEqual(doctor.classify_subsystem("d3d9", "CreateDevice"), "GRAPHICS")
        self.assertEqual(doctor.classify_subsystem("wow64cpu", "unix_call_32to64"), "ARCH_EXECUTION")
        self.assertEqual(doctor.classify_subsystem("unknown", "unknown"), "UNKNOWN")

    def test_filename_does_not_affect_candidate(self):
        old = self.manifest("old", freetype=False, vulkan=False)
        candidates = [self.manifest("font", freetype=True, vulkan=False), self.manifest("gpu", freetype=False, vulkan=True)]
        for filename in ("TmForever.exe", "renamed.exe", "opaque.exe"):
            record = doctor.RunRecord(filename, "old", 0, None, 2.0, [{"signature": "gdi32!ScriptString_pSize:access_violation"}], False)
            chosen = doctor.rank_candidates(old, candidates, doctor.classify_subsystem("gdi32", "ScriptString_pSize"))[0]
            self.assertTrue(record.failed)
            self.assertEqual(chosen["runtime_id"], "font")

    def test_progress_comparator(self):
        old = doctor.RunRecord("x.exe", "old", 0, None, 2.0, [{"signature": "gdi32!x:access_violation"}], False)
        improved = doctor.RunRecord("x.exe", "new", None, None, 20.0, [], True)
        same = doctor.RunRecord("x.exe", "new", 0, None, 2.0, [{"signature": "gdi32!x:access_violation"}], False)
        different = doctor.RunRecord("x.exe", "new", 1, None, 5.0, [{"signature": "d3d9!y:access_violation"}], False)
        self.assertEqual(doctor.compare_progress(old, improved), "PROGRESSED")
        self.assertEqual(doctor.compare_progress(old, same), "SAME_FAILURE")
        self.assertEqual(doctor.compare_progress(old, different), "DIFFERENT_FAILURE")

    def test_negative_control_does_not_rank_freetype_for_other_subsystem(self):
        old = self.manifest("old", freetype=False, vulkan=False)
        only_font = self.manifest("font", freetype=True, vulkan=False)
        self.assertEqual(doctor.rank_candidates(old, [only_font], "GRAPHICS"), [])

    def test_artifact_snapshot_detects_overwritten_crash_log(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / "Documents" / "LogCrash_123.txt"
            file.parent.mkdir()
            file.write_text("old")
            before = doctor.artifact_snapshot([root])
            file.write_text("Win32 Exception : Access violation\n")
            changed = doctor.changed_artifacts(before, doctor.artifact_snapshot([root]))
            self.assertEqual(changed, [file])

    def test_clone_redirects_external_user_data_and_removes_host_drive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            data = root / "userdata"
            data.mkdir()
            (data / "LogCrash.txt").write_text("old")
            (source / "Documents").symlink_to(data)
            (source / "z:").symlink_to(Path("/"))
            copy = doctor.clone_isolated_prefix(source, root / "experiment" / "prefix")
            self.assertFalse((copy / "z:").exists())
            self.assertNotEqual((copy / "Documents").resolve(), data)
            (copy / "Documents" / "LogCrash.txt").write_text("new")
            self.assertEqual((data / "LogCrash.txt").read_text(), "old")

    def test_crash_parser_normalizes_module_and_address(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "LogCrash.txt"
            path.write_text("Win32 Exception : Access violation\n"
                            "=>Occured at address 0x7A76B5FB\n"
                            "7A730000-7A968000: gdi32.dll\n")
            parsed = doctor.parse_crash_artifact(path, Path(directory))
            self.assertEqual(parsed["module"], "gdi32.dll")
            self.assertEqual(parsed["subsystem"], "TEXT_FONT")
            self.assertIn("+0x3b5fb", parsed["signature"])


if __name__ == "__main__":
    unittest.main()
