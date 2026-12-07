"""Output backpressure when a launcher hands off to a real child process."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from launcher.steam_environment import run_game

class GameLifecycleTests(unittest.TestCase):
    def test_slow_descendant_discovery_does_not_block_live_child_output(self):
        with tempfile.TemporaryDirectory() as directory:
            view = Path(directory)
            metrics = view / 'metrics.json'
            child = '''import json,os,sys,time
from pathlib import Path
time.sleep(.35)
end=time.monotonic()+1.6
maximum=0
writes=0
while time.monotonic()<end:
 start=time.monotonic();os.write(1,b'ordinary game network state '+b'x'*16000+b'\\n')
 maximum=max(maximum,time.monotonic()-start);writes+=1;time.sleep(.002)
Path(sys.argv[1]).write_text(json.dumps({'max_write_ms':maximum*1000,'writes':writes}))
'''
            parent = 'import subprocess,sys;subprocess.Popen([sys.executable,"-c",sys.argv[1],sys.argv[2]])'
            scans=[]
            def slow_owned(path):
                scans.append(None)
                time.sleep(.65)
                return {} if metrics.exists() else {123:{'command':'HandedOffGame.exe'}}
            with patch('launcher.steam_environment.owned_processes',side_effect=slow_owned):
                result=run_game([sys.executable,'-c',parent,child,str(metrics)],{},view,lambda event:None)
            report=json.loads(metrics.read_text())
            self.assertEqual(result['status'],'launched')
            self.assertGreater(report['writes'],100)
            self.assertLess(report['max_write_ms'],200,report)
            self.assertTrue(scans)
            self.assertFalse(any(t.name.startswith('awiline-game-lifecycle') for t in threading.enumerate()))

if __name__=='__main__': unittest.main()
