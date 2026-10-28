import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('inventory', Path(__file__).with_name('privacy_inventory.py'))
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


class InventoryTests(unittest.TestCase):
    def test_missing_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(inventory.backup_metadata(Path(folder) / 'absent'), [])

    def test_metadata_only_and_no_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            group = root / 'backup'
            group.mkdir(mode=0o700)
            secret = group / '.env'
            secret.write_text('SYNTHETIC_SECRET=do-not-export')
            secret.chmod(0o600)
            database = group / 'sample.dump'
            database.write_bytes(b'fake')
            before = secret.stat()
            report = inventory.backup_metadata(root)[0]
            self.assertEqual(report['credential_files'], 1)
            self.assertEqual(report['database_files'], 1)
            self.assertNotIn('do-not-export', str(report))
            self.assertEqual(secret.stat().st_mtime_ns, before.st_mtime_ns)
            self.assertEqual(secret.stat().st_mode, before.st_mode)

    def test_does_not_follow_symlinks(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as outside:
            root = Path(folder)
            external = Path(outside)
            (external / 'hidden.dump').write_bytes(b'secret')
            group = root / 'backup'
            group.mkdir()
            (group / 'link').symlink_to(external, target_is_directory=True)
            (root / 'linked-group').symlink_to(external, target_is_directory=True)
            reports = inventory.backup_metadata(root)
            self.assertEqual(sum(r['files'] for r in reports), 0)
            self.assertEqual(sum(r['symlinks'] for r in reports), 2)


if __name__ == '__main__':
    unittest.main()
