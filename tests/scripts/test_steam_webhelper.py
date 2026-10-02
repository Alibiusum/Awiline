"""Synthetic helper files only; never opens or starts an installed Steam client."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
if importlib.util.find_spec('launcher.steam_webhelper'):
    from launcher import steam_webhelper
else:
    steam_webhelper = None


def digest(data):
    return hashlib.sha256(data).hexdigest()


class SteamWebHelperTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(steam_webhelper, 'WebHelper preparation API must exist')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.helper = self.root / 'steamwebhelper.exe'
        self.wrapper = self.root / 'wrapper.exe'
        self.receipt = self.root / 'webhelper.json'
        self.backup = self.root / 'steamwebhelper_valve_original.exe'
        self.helper.write_bytes(b'MZ official v1')
        self.helper.chmod(0o755)
        self.wrapper.write_bytes(b'MZ wrapper')
        self.wrapper.chmod(0o755)

    def prepare(self, verified=True):
        return steam_webhelper.prepare_wrapper(self.helper, self.wrapper, self.receipt, verified=verified)

    def restore(self):
        return steam_webhelper.restore_for_verification(self.helper, self.wrapper, self.receipt)

    def snapshot(self):
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_ino)
                for p in self.root.iterdir() if p.is_file() and not p.is_symlink()}

    def test_initial_prepare_preserves_original_bytes_and_only_hash_metadata(self):
        result = self.prepare()
        self.assertEqual(self.helper.read_bytes(), b'MZ wrapper')
        self.assertEqual(self.backup.read_bytes(), b'MZ official v1')
        self.assertEqual(result, {'original_sha256': digest(b'MZ official v1'),
                                  'wrapper_sha256': digest(b'MZ wrapper')})
        self.assertEqual(json.loads(self.receipt.read_text()), result)
        self.assertEqual({p.name for p in self.root.iterdir()},
                         {self.helper.name, self.wrapper.name, self.backup.name, self.receipt.name})
        self.assertEqual(self.helper.stat().st_mode & 0o777, 0o755)

    def test_idempotent_prepare_does_not_rewrite_any_file(self):
        first = self.prepare()
        snapshot = self.snapshot()
        self.assertEqual(self.prepare(), first)
        self.assertEqual(self.snapshot(), snapshot)

    def test_restore_returns_official_helper_before_startup(self):
        receipt = self.prepare()
        self.assertEqual(self.restore(), receipt)
        self.assertEqual(self.helper.read_bytes(), b'MZ official v1')
        self.assertEqual(self.backup.read_bytes(), b'MZ official v1')
        snapshot = self.snapshot()
        self.assertEqual(self.restore(), receipt)
        self.assertEqual(self.snapshot(), snapshot)
        self.prepare()
        self.assertEqual(self.helper.read_bytes(), b'MZ wrapper')

    def test_unmanaged_official_helper_is_left_untouched(self):
        snapshot = self.snapshot()
        self.assertIsNone(self.restore())
        self.assertEqual(self.snapshot(), snapshot)

    def test_verified_official_update_archives_previous_original(self):
        self.prepare()
        self.restore()
        self.helper.write_bytes(b'MZ official v2')
        snapshot = self.snapshot()
        self.restore()
        self.assertEqual(self.snapshot(), snapshot)
        result = self.prepare()
        archive = self.root / ('steamwebhelper_valve_original.' + digest(b'MZ official v1') + '.exe')
        self.assertEqual(archive.read_bytes(), b'MZ official v1')
        self.assertEqual(self.backup.read_bytes(), b'MZ official v2')
        self.assertEqual(self.helper.read_bytes(), b'MZ wrapper')
        self.assertEqual(result['original_sha256'], digest(b'MZ official v2'))
        snapshot = self.snapshot()
        self.prepare()
        self.assertEqual(self.snapshot(), snapshot)

    def test_missing_verification_refuses_all_mutation(self):
        for verified in (False, None, 1):
            snapshot = self.snapshot()
            with self.assertRaises(ValueError):
                self.prepare(verified)
            self.assertEqual(self.snapshot(), snapshot)

    def test_missing_or_tampered_managed_backup_fails_without_overwrite(self):
        self.prepare()
        for state in ('missing', 'tampered'):
            with self.subTest(state=state):
                if state == 'missing':
                    self.backup.unlink()
                else:
                    self.backup.write_bytes(b'changed backup')
                snapshot = self.snapshot()
                for operation in (self.restore, self.prepare):
                    with self.assertRaises(ValueError):
                        operation()
                    self.assertEqual(self.snapshot(), snapshot)

    def test_unreceipted_backup_or_wrapper_is_never_adopted(self):
        self.backup.write_bytes(b'unknown')
        snapshot = self.snapshot()
        for operation in (self.restore, self.prepare):
            with self.assertRaises(ValueError):
                operation()
            self.assertEqual(self.snapshot(), snapshot)
        self.backup.unlink()
        self.helper.write_bytes(b'MZ wrapper')
        for operation in (self.restore, self.prepare):
            with self.assertRaises(ValueError):
                operation()

    def test_each_existing_file_must_be_regular_and_not_a_symlink(self):
        for path in (self.helper, self.wrapper, self.backup, self.receipt):
            for kind in ('symlink', 'directory'):
                with self.subTest(path=path.name, kind=kind):
                    saved = path.read_bytes() if path.exists() else None
                    if path.exists():
                        path.unlink()
                    if kind == 'symlink':
                        path.symlink_to(self.root / 'absent')
                    else:
                        path.mkdir()
                    for operation in (self.restore, self.prepare):
                        with self.assertRaises(ValueError):
                            operation()
                    if kind == 'directory':
                        path.rmdir()
                    else:
                        path.unlink()
                    if saved is not None:
                        path.write_bytes(saved)

    def test_conflicting_archive_is_never_overwritten(self):
        self.prepare()
        self.restore()
        self.helper.write_bytes(b'MZ official v2')
        archive = self.root / ('steamwebhelper_valve_original.' + digest(b'MZ official v1') + '.exe')
        archive.write_bytes(b'other content')
        snapshot = self.snapshot()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(self.snapshot(), snapshot)

    def test_malformed_receipt_fails_closed(self):
        for data in ({}, {'original_sha256':'invalid', 'wrapper_sha256':digest(b'MZ wrapper')}, []):
            self.receipt.write_text(json.dumps(data))
            snapshot = self.snapshot()
            for operation in (self.restore, self.prepare):
                with self.assertRaises(ValueError):
                    operation()
                self.assertEqual(self.snapshot(), snapshot)

    def test_wrapper_upgrade_keeps_official_backup(self):
        self.prepare()
        self.restore()
        self.wrapper.write_bytes(b'MZ wrapper v2')
        result = self.prepare()
        self.assertEqual(self.helper.read_bytes(), b'MZ wrapper v2')
        self.assertEqual(self.backup.read_bytes(), b'MZ official v1')
        self.assertEqual(result['wrapper_sha256'], digest(b'MZ wrapper v2'))

    def test_wrapper_upgrade_requires_restore_before_installation(self):
        self.prepare()
        self.wrapper.write_bytes(b'MZ wrapper v2')
        snapshot = self.snapshot()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(self.snapshot(), snapshot)
        self.restore()
        self.assertEqual(self.helper.read_bytes(), b'MZ official v1')

    def test_interrupted_installation_restores_contents_and_cleans_staging(self):
        snapshot = self.snapshot()
        replace = steam_webhelper.os.replace
        calls = 0

        def interrupted(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError('synthetic interrupted replacement')
            replace(source, target)

        with patch.object(steam_webhelper.os, 'replace', side_effect=interrupted):
            with self.assertRaises(OSError):
                self.prepare()
        self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()},
                         {name: state[0] for name, state in snapshot.items()})

    def test_symlink_update_archive_is_rejected_without_mutation(self):
        self.prepare()
        self.restore()
        self.helper.write_bytes(b'MZ official v2')
        archive = self.root / ('steamwebhelper_valve_original.' + digest(b'MZ official v1') + '.exe')
        archive.symlink_to(self.backup)
        snapshot = self.snapshot()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(self.snapshot(), snapshot)
        self.assertTrue(archive.is_symlink())


if __name__ == '__main__':
    unittest.main()
