"""Focused backup integrity and old-installation boundary regression only."""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('backup_installer', ROOT / 'installer.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class BackupIntegrity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.archive = self.directory / 'file.tar'

    def fixture(self, extra=None):
        with tarfile.open(self.archive, 'w', format=tarfile.GNU_FORMAT) as archive:
            root = tarfile.TarInfo('filestore')
            root.type = tarfile.DIRTYPE
            archive.addfile(root)
            member = tarfile.TarInfo('filestore/test/a')
            payload = b'MORHON synthetic bytes\x00\xff' * 300
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))
            if extra is not None:
                archive.addfile(extra)

    def test_complete_archive(self):
        self.fixture()
        self.assertEqual(installer.validate_filestore_archive(self.archive)['files'], 1)

    def test_partial_member(self):
        self.fixture()
        self.archive.write_bytes(self.archive.read_bytes()[:1400])
        self.assertRaises(Exception, installer.validate_filestore_archive, self.archive)

    def test_missing_terminator(self):
        self.fixture()
        end = 1024 + ((len(b'MORHON synthetic bytes\x00\xff' * 300) + 511) // 512) * 512
        self.archive.write_bytes(self.archive.read_bytes()[:end])
        self.assertRaises(Exception, installer.validate_filestore_archive, self.archive)

    def test_trailing_garbage(self):
        self.fixture()
        self.archive.write_bytes(self.archive.read_bytes() + b'wrong')
        self.assertRaises(Exception, installer.validate_filestore_archive, self.archive)

    def test_symlink_member_refused(self):
        extra = tarfile.TarInfo('filestore/link')
        extra.type, extra.linkname = tarfile.SYMTYPE, '/etc/passwd'
        self.fixture(extra)
        self.assertRaises(AssertionError, installer.validate_filestore_archive, self.archive)

    def test_parent_traversal_refused(self):
        self.fixture(tarfile.TarInfo('filestore/../../outside'))
        self.assertRaises(AssertionError, installer.validate_filestore_archive, self.archive)

    def test_duplicate_name_refused(self):
        self.fixture(tarfile.TarInfo('filestore/test/a'))
        self.assertRaises(AssertionError, installer.validate_filestore_archive, self.archive)

    def prepared_old_root(self):
        root = self.directory / 'instance'
        subprocess.run(['bash', str(ROOT / 'morhon-odoo19.sh'), 'prepare', '--root', str(root)],
                       check=True, capture_output=True)
        meta = json.loads((root / 'installation.json').read_text())
        meta['installer_version'] = '8.4'
        (root / 'installation.json').write_text(json.dumps(meta))
        return root

    def test_old84_allowed_only_for_backup_without_metadata_rewrite(self):
        root = self.prepared_old_root()
        before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}
        self.assertEqual(installer.load(root, compatible_backup=True)['installer_version'], '8.4')
        self.assertRaises(AssertionError, installer.load, root)
        self.assertEqual(before, {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_old84_hash_guards_remain(self):
        root = self.prepared_old_root()
        (root / 'odoo.conf').write_text('tampered')
        self.assertRaises(AssertionError, installer.load, root, compatible_backup=True)

    def test_unsupported_old_version_refused(self):
        root = self.prepared_old_root()
        meta = json.loads((root / 'installation.json').read_text())
        meta['installer_version'] = '8.3'
        (root / 'installation.json').write_text(json.dumps(meta))
        self.assertRaises(AssertionError, installer.load, root, compatible_backup=True)


import tarfile

if __name__ == '__main__':
    unittest.main(verbosity=2)
