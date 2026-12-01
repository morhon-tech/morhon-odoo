"""Backup namespace checks must fail before any stop, exec or export."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_backup import installer


class BackupScope(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.meta = {'project': 'scope1130', 'files': {}}
        self.config = {'name': 'scope1130', 'services': {}, 'volumes': {'pg': {'name': 'scope1130_pg'}}}
        self.rows = {}
        for role, target in [('db', '/var/lib/postgresql/data'), ('web', '/var/lib/odoo')]:
            source = str(self.root / role)
            self.config['services'][role] = {'image': role + '-image', 'volumes': [{'type': 'bind', 'source': source, 'target': target}]}
            self.rows[role] = {'Id': role + '-container', 'Image': role + '-image-id',
                               'State': {'Running': True}, 'Config': {'Labels': {
                                   'com.docker.compose.project': 'scope1130',
                                   'com.docker.compose.service': role,
                                   'com.docker.compose.project.working_dir': str(self.root),
                                   'com.docker.compose.project.config_files': str(self.root / 'compose.json')}},
                               'Mounts': [{'Type': 'bind', 'Source': source, 'Destination': target, 'RW': True}]}
        self.ids = {'db': ['db-container'], 'web': ['web-container']}
        self.calls = []
        self.write_files()

    def write_files(self):
        (self.root / 'compose.json').write_text(json.dumps(self.config))
        (self.root / 'installation.json').write_text(json.dumps(self.meta))

    def fake_run(self, args, **kwargs):
        self.calls.append(args)
        if args[:2] == ['docker', 'compose']:
            self.assertEqual(args[args.index('--project-name') + 1], self.meta['project'])
            self.assertEqual(args[args.index('--env-file') + 1], '/dev/null')
            if 'config' in args:
                value = json.dumps(self.config)
            elif 'ps' in args:
                value = '\n'.join(self.ids[args[-1]])
            else:
                raise AssertionError('Unexpected mutating Compose call')
        elif args[:3] == ['docker', 'image', 'inspect']:
            role = args[-1].split('-')[0]
            value = json.dumps([{'Id': role + '-image-id', 'Os': 'linux', 'Architecture': 'amd64'}])
        elif args[:2] == ['docker', 'inspect']:
            role = args[-1].split('-')[0]
            value = json.dumps([self.rows[role]])
        else:
            raise AssertionError('Unexpected mutating Docker call')
        return subprocess.CompletedProcess(args, 0, value, '')

    def reject_before_actions(self):
        with patch.object(installer, 'run', self.fake_run):
            self.assertRaises(AssertionError, installer._backup_locked, self.root, self.meta)
        self.assertFalse((self.root / 'backups').exists())
        self.assertTrue(all(a[:2] not in [['docker', 'stop'], ['docker', 'start'], ['docker', 'exec']]
                            and not (a[:2] == ['docker', 'compose'] and 'run' in a) for a in self.calls))

    def test_positive_bound_project_and_bind_mounts(self):
        with patch.object(installer, 'run', self.fake_run):
            rows = installer._backup_scope(self.root, self.meta, False)
        self.assertEqual(rows['db']['Id'], 'db-container')

    def test_positive_named_volume(self):
        self.config['services']['db']['volumes'][0] = {'type': 'volume', 'source': 'pg', 'target': '/var/lib/postgresql/data'}
        self.rows['db']['Mounts'][0].update(Type='volume', Name='scope1130_pg')
        self.write_files()
        with patch.object(installer, 'run', self.fake_run):
            self.assertIn('db', installer._backup_scope(self.root, self.meta, False))

    def test_missing_web_allowed_for_data_rescue(self):
        self.ids['web'] = []
        with patch.object(installer, 'run', self.fake_run):
            self.assertEqual(set(installer._backup_scope(self.root, self.meta, False)), {'db'})

    def test_foreign_project(self):
        self.rows['db']['Config']['Labels']['com.docker.compose.project'] = 'other'
        self.reject_before_actions()

    def test_foreign_working_directory(self):
        self.rows['db']['Config']['Labels']['com.docker.compose.project.working_dir'] = '/another-installation'
        self.reject_before_actions()

    def test_foreign_service(self):
        self.rows['db']['Config']['Labels']['com.docker.compose.service'] = 'web'
        self.reject_before_actions()

    def test_unknown_live_override(self):
        self.rows['db']['Config']['Labels']['com.docker.compose.project.config_files'] += ',/unknown.json'
        self.reject_before_actions()

    def test_foreign_image(self):
        self.rows['db']['Image'] = 'another-image'
        self.reject_before_actions()

    def test_foreign_data_mount(self):
        self.rows['db']['Mounts'][0]['Source'] = '/other-data'
        self.reject_before_actions()

    def test_mount_mode_changed(self):
        self.rows['db']['Mounts'][0]['RW'] = False
        self.reject_before_actions()

    def test_unexpected_mount(self):
        self.rows['web']['Mounts'].append({'Type': 'bind', 'Source': '/other', 'Destination': '/mnt/custom', 'RW': False})
        self.reject_before_actions()

    def test_wrong_named_volume(self):
        self.config['services']['db']['volumes'][0] = {'type': 'volume', 'source': 'pg', 'target': '/var/lib/postgresql/data'}
        self.rows['db']['Mounts'][0].update(Type='volume', Name='other_pg')
        self.write_files()
        self.reject_before_actions()

    def test_stopped_database(self):
        self.rows['db']['State']['Running'] = False
        self.reject_before_actions()

    def test_multiple_database_containers(self):
        self.ids['db'] = ['db-container', 'another-container']
        self.reject_before_actions()


if __name__ == '__main__':
    unittest.main(verbosity=2)
