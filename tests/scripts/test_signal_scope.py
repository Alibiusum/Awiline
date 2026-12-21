"""CLI calls must not change the signal policy of their caller."""
import signal
import unittest
import tempfile
from unittest.mock import patch
from launcher import product
from doctor import cli

class SignalScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
    def test_doctor_benchmark_restores_handlers(self):
        before = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
        try:
            with patch('doctor.benchmark.main', return_value=0):
                cli.main(['--repository-root', self.tmp.name, 'benchmark'])
            self.assertEqual({s: signal.getsignal(s) for s in before}, before)
        finally:
            for s, handler in before.items(): signal.signal(s, handler)

    def test_product_restores_handlers_after_cancellation(self):
        before = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
        def cancel(*args):
            signal.raise_signal(signal.SIGINT)
        try:
            with patch('launcher.steam_environment.SteamEnvironment.stop', side_effect=cancel):
                product.main(['--repository-root', self.tmp.name, '--cli', '/tmp/awiline', '--bottle', 'steam', '--stop-steam'])
            self.assertEqual({s: signal.getsignal(s) for s in before}, before)
        finally:
            for s, handler in before.items(): signal.signal(s, handler)
