"""Owned DLL installation only; no Steam, accounts, or user prefixes."""
from pathlib import Path
import tempfile
import unittest
from launcher.steam_webhelper import prepare_quit_hook, QUIT_HOOK_NAME

class QuitHookTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.wrapper=root/'bundle/support/wrapper.exe';self.wrapper.parent.mkdir(parents=True);self.wrapper.write_bytes(b'wrapper')
        self.source=self.wrapper.with_name(QUIT_HOOK_NAME);self.source.write_bytes(b'MZ own hook v1')
        self.helper=root/'prefix/cef/helper.exe';self.helper.parent.mkdir(parents=True);self.helper.write_bytes(b'official helper')
        self.target=self.helper.with_name(QUIT_HOOK_NAME)
        self.receipt=root/'state/webhelper.json';self.receipt.parent.mkdir()
    def install(self):return prepare_quit_hook(self.helper,self.wrapper,self.receipt)
    def test_install_idempotence_and_owned_upgrade(self):
        self.assertTrue(self.install());self.assertEqual(self.source.read_bytes(),self.target.read_bytes())
        self.assertFalse(self.install())
        self.source.write_bytes(b'MZ own hook v2');self.assertTrue(self.install())
        self.assertEqual(self.target.read_bytes(),b'MZ own hook v2')
        self.assertEqual(self.helper.read_bytes(),b'official helper')
    def test_foreign_file_is_never_replaced(self):
        self.target.write_bytes(b'foreign data')
        with self.assertRaisesRegex(ValueError,'unowned'):self.install()
        self.assertEqual(self.target.read_bytes(),b'foreign data')
        self.assertFalse(self.receipt.with_name('webhelper-hook.json').exists())
    def test_modified_owned_file_is_not_adopted(self):
        self.install();self.target.write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'unowned'):self.install()
    def test_malformed_receipt_is_rejected(self):
        self.receipt.with_name('webhelper-hook.json').write_text('[]')
        with self.assertRaisesRegex(ValueError,'receipt'):self.install()
    def test_symlink_destination_is_not_followed(self):
        outside=self.target.parent/'other';outside.write_bytes(b'other data');self.target.symlink_to(outside)
        with self.assertRaises(ValueError):self.install()
        self.assertEqual(outside.read_bytes(),b'other data')
    def test_legacy_wrapper_without_hook_preserves_files(self):
        self.source.unlink();self.assertFalse(self.install());self.assertFalse(self.target.exists())

if __name__=='__main__':unittest.main()
