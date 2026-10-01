"""Safety checks for rebuilding a development app bundle."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/build-macos-app.sh"


class BuildMacOSAppSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "scripts").mkdir()
        shutil.copy2(SCRIPT, self.root / "scripts/build-macos-app.sh")
        cli = self.root / ".awiline-dev/build/awiline-mvp/awiline"
        cli.parent.mkdir(parents=True)
        shutil.copyfile("/bin/sleep", cli)
        cli.chmod(0o755)
        self.app_executable = self.root / "dist/Awiline.app/Contents/MacOS/Awiline"
        self.app_executable.parent.mkdir(parents=True)
        subprocess.run(["/usr/bin/clang", "-x", "c", "-", "-o", str(self.app_executable)],
                       input="#include <unistd.h>\nint main(void) { sleep(30); return 0; }\n",
                       text=True, check=True, capture_output=True)

    def run_build(self, identity):
        environment = os.environ.copy()
        if identity is None:
            environment.pop("AWILINE_SIGNING_IDENTITY", None)
        else:
            environment["AWILINE_SIGNING_IDENTITY"] = identity
        return subprocess.run([str(self.root / "scripts/build-macos-app.sh")],
                              capture_output=True, text=True, timeout=15, env=environment)

    def test_missing_signing_identity_preserves_existing_bundle(self):
        result = self.run_build(None)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AWILINE_SIGNING_IDENTITY", result.stderr)
        self.assertTrue(self.app_executable.is_file())

    def test_running_app_preserves_existing_bundle(self):
        process = subprocess.Popen([str(self.app_executable)])
        def stop_process():
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=3)
        self.addCleanup(stop_process)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            current = subprocess.run(["/usr/sbin/lsof", "-t", str(self.app_executable)],
                                     capture_output=True, text=True)
            if str(process.pid) in current.stdout.split():
                break
            time.sleep(0.05)
        else:
            self.fail("test app did not begin running")
        self.assertIsNone(process.poll())
        result = self.run_build("development-signing-test")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("running", result.stderr.lower())
        self.assertTrue(self.app_executable.is_file())


if __name__ == "__main__":
    unittest.main()
