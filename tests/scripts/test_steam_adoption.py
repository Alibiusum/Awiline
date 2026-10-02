import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from launcher.steam_adoption import adopt

class AdoptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve(); self.old=self.root/'verified'
        for name in ('prefix','runtime','libraries','home','temp'): (self.old/name).mkdir(parents=True)
        self.module=self.old/'runtime/dlls/bcrypt/bcrypt.so'; self.module.parent.mkdir(parents=True); self.module.write_bytes(b'proven')
        self.anchor={'runtime_binaries':{str(self.module):{'sha256':hashlib.sha256(b'proven').hexdigest()}},'versions':{},'Wine_version':'11.0'}

    def run_adopt(self):
        with patch('launcher.steam_adoption.owned_processes', return_value={}):
            return adopt(self.root,self.old/'prefix',self.old/'runtime',self.old/'libraries',self.old/'home',self.old/'temp',self.anchor)

    def test_atomic_adoption_preserves_inode_and_opaque_steam_state(self):
        prefix=self.old/'prefix'; inode=prefix.stat().st_ino
        secret=prefix/'opaque-valve-owned'; secret.write_bytes(b'opaque never inspected')
        result=self.run_adopt(); target=Path(result['prefix'])
        self.assertEqual(target.stat().st_ino,inode); self.assertTrue(prefix.is_symlink())
        text=(self.root/'.awiline-dev/state/steam/environment.json').read_text()
        self.assertNotIn('opaque never inspected',text); self.assertNotIn(str(self.old),text)
        self.assertTrue((target/'opaque-valve-owned').exists())

    def test_changed_runtime_refuses_before_move(self):
        self.module.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.run_adopt()
        self.assertFalse((self.old/'prefix').is_symlink())

    def test_existing_destination_refuses_without_overwrite(self):
        target=self.root/'.awiline-dev/state/steam/prefix'; target.mkdir(parents=True)
        with self.assertRaises(ValueError): self.run_adopt()
        self.assertTrue((self.old/'prefix').is_dir())

if __name__=='__main__': unittest.main()
