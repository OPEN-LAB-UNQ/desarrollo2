import importlib.util
import json
import sqlite3
import tempfile
import unittest
import fcntl
from pathlib import Path
from unittest.mock import patch, Mock

spec = importlib.util.spec_from_file_location('backup', Path(__file__).with_name('backup_desarrollo2.py'))
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class RotationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.automatic = self.root / 'backups' / 'automatico'
        self.automatic.mkdir(parents=True)
        for key, value in [('APP_DIR', self.root), ('BACKUP_DIR', self.automatic), ('DATABASE', self.root / 'source.db'), ('DEPLOYMENT_PATHS', ())]:
            patcher = patch.object(backup, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.old = self.make('20260929T120000000000Z')
        self.new = self.make('20260930T120000000000Z')

    def make(self, name):
        dest = self.automatic / name
        dest.mkdir()
        db = dest / 'test.db'
        with sqlite3.connect(db) as conn:
            conn.execute('CREATE TABLE sample (id INTEGER)')
        (dest / 'manifest.json').write_text(json.dumps({'database': 'test.db', 'database_engine': 'sqlite',
            'database_bytes': db.stat().st_size, 'database_sha256': backup.sha256(db)}))
        return dest

    def test_keeps_only_latest_verified(self):
        with backup.backup_lock():
            self.assertEqual(backup.remove_expired_backups(self.new), [self.old.name])
        self.assertTrue(self.new.exists())
        self.assertFalse(self.old.exists())

    def test_checksum_failure_keeps_old(self):
        with (self.new / 'test.db').open('ab') as stream:
            stream.write(b'corrupt')
        with self.assertRaises(RuntimeError):
            backup.remove_expired_backups(self.new)
        self.assertTrue(self.old.exists())

    def test_incomplete_backup_keeps_old(self):
        (self.new / 'manifest.json').unlink()
        with self.assertRaises(FileNotFoundError):
            backup.remove_expired_backups(self.new)
        self.assertTrue(self.old.exists())

    def test_older_current_refused(self):
        with self.assertRaises(RuntimeError):
            backup.remove_expired_backups(self.old)
        self.assertTrue(self.new.exists())
        self.assertTrue(self.old.exists())

    def test_foreign_and_symlink_not_deleted(self):
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'marker').write_text('synthetic')
        link = self.automatic / '20260928T120000000000Z'
        link.symlink_to(outside, target_is_directory=True)
        foreign = self.automatic / 'not-a-backup'
        foreign.mkdir()
        backup.remove_expired_backups(self.new)
        self.assertTrue(link.is_symlink())
        self.assertTrue(foreign.exists())
        self.assertTrue((outside / 'marker').exists())

    def test_manifest_path_escape_refused(self):
        path = self.new / 'manifest.json'
        value = json.loads(path.read_text())
        value['database'] = '../test.db'
        path.write_text(json.dumps(value))
        with self.assertRaises(RuntimeError):
            backup.remove_expired_backups(self.new)
        self.assertTrue(self.old.exists())

    def test_lock_excludes_parallel_writer(self):
        with backup.backup_lock():
            with (self.automatic.parent / '.automatico.lock').open('a') as stream:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_full_generation_rotates_after_success(self):
        (self.root / '.lti_private_key.pem').write_text('synthetic-key')
        (self.root / 'app.py').write_text('# synthetic source')
        with sqlite3.connect(backup.DATABASE) as conn:
            conn.execute('CREATE TABLE sample (id INTEGER)')
        with patch.dict('os.environ', {'DATABASE_URL': ''}), patch.object(backup.subprocess, 'run', return_value=Mock(stdout='fakecommit')):
            backup.main()
        dirs = [p for p in self.automatic.iterdir() if p.is_dir()]
        self.assertEqual(len(dirs), 1)
        backup.validate_recovery(dirs[0])
        self.assertEqual((dirs[0] / '.lti_private_key.pem').read_text(), 'synthetic-key')
        with backup.tarfile.open(dirs[0] / 'source.tar.gz') as archive:
            self.assertIn('app.py', archive.getnames())
            self.assertNotIn('.lti_private_key.pem', archive.getnames())

    def test_bad_source_archive_does_not_prune(self):
        path = self.new / 'manifest.json'
        manifest = json.loads(path.read_text())
        manifest['artifacts'] = {'source.tar.gz': 'incorrect-checksum'}
        path.write_text(json.dumps(manifest))
        (self.new / 'source.tar.gz').write_text('corrupt')
        with self.assertRaises(RuntimeError):
            backup.remove_expired_backups(self.new)
        self.assertTrue(self.old.exists())

    def test_dump_failure_does_not_prune(self):
        with patch.dict('os.environ', {'DATABASE_URL': 'postgresql://synthetic'}), patch.object(backup.subprocess, 'run', side_effect=RuntimeError('simulated failure')):
            with self.assertRaises(RuntimeError):
                backup.main()
        self.assertTrue(self.old.exists())
        self.assertTrue(self.new.exists())


if __name__ == '__main__':
    unittest.main()
