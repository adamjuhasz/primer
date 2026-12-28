import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compose


class CompositionTest(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        self.temp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root = self.temp / 'checkout'
        self.export = self.temp / 'export 1'
        self.projects = ['device/test', 'framework/test']
        self.files = {p: {'kept', 'old', 'new'} for p in self.projects}
        pins = {}
        for project in self.projects:
            directory = self.root / project
            directory.mkdir(parents=True)
            compose.git(directory, 'init', '-q')
            (directory / 'kept').write_text('one\n')
            (directory / 'old').write_text('two\n')
            self.commit(directory)
            pins[project] = {'revision': compose.git(directory, 'rev-parse', 'HEAD').decode().strip()}
        (self.temp / 'sources.json').write_text(json.dumps({'projects': pins}))
        stack.enter_context(patch.object(compose, 'HERE', self.temp))
        stack.enter_context(patch.object(compose, 'inputs', return_value=self.files))
        stack.enter_context(patch.object(compose, 'layers', self.layers))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def commit(self, path):
        compose.git(path, 'add', '-A')
        compose.git(path, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                    'commit', '-qm', 'test')

    def layers(self, work):
        for project in self.projects:
            directory = work / project
            (directory / 'kept').write_text('modified\n')
            (directory / 'old').unlink()
            (directory / 'new').write_text('added\n')

    def test_export_from_objects_and_verify_worktree(self):
        path = self.root / self.projects[0] / 'kept'
        path.write_text('local edit\n')
        compose.compose(self.root, self.export)
        self.assertEqual(path.read_text(), 'local edit\n')
        with self.assertRaisesRegex(ValueError, 'differs'):
            compose.compose(self.root, verify=True)
        for project in self.projects:
            path = self.export / (project.replace('/', '-') + '.patch')
            self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(),
                          (self.export / 'SHA256SUMS').read_text())
            self.assertNotIn(b'local edit', path.read_bytes())
        self.layers(self.root)
        compose.compose(self.root, verify=True)

    def test_refuse_unreviewed_revisions(self):
        directory = self.root / self.projects[1]
        (directory / 'unrelated').write_text('upstream change')
        self.commit(directory)
        with self.assertRaisesRegex(ValueError, 'unpinned'):
            compose.compose(self.root, self.export)
        self.assertFalse(self.export.exists())

    def test_refuse_symlink_blobs_and_unsafe_paths(self):
        directory = self.root / self.projects[0]
        (directory / 'new').symlink_to('/dev/null')
        self.commit(directory)
        with self.assertRaisesRegex(ValueError, 'source type'):
            compose.compose(self.root, self.export)
        for name in ['a/../escape', 'b/.git/config', 'c/outside', '/tmp/path']:
            file = self.temp / 'bad.patch'
            file.write_text('+++ ' + name)
            with self.assertRaises(ValueError):
                compose.patch_files(file)

    def test_output_guard_and_mandatory_manifest(self):
        for output in [self.root / 'changes', self.temp]:
            with self.assertRaisesRegex(ValueError, 'output directory'):
                compose.compose(self.root, output)
        with self.assertRaisesRegex(ValueError, 'manifest'):
            compose.compose(self.root, write=True)

    @patch.object(compose.os, 'getuid', return_value=1000)
    @patch.object(compose, 'precheck')
    def test_stage_checks_every_project_before_writing(self, check, uid):
        first = self.root / self.projects[0] / 'kept'
        last = self.root / self.projects[1] / 'kept'
        manifest = self.temp / 'resolved.xml'
        compose.compose(self.root, manifest=manifest)
        check.assert_called_once()
        self.assertEqual(first.read_text(), 'one\n')
        last.write_text('dirty\n')
        with self.assertRaisesRegex(ValueError, 'clean source'):
            compose.compose(self.root, manifest=manifest, write=True)
        self.assertEqual(first.read_text(), 'one\n')
        last.write_text('one\n')
        compose.compose(self.root, manifest=manifest, write=True)
        self.assertEqual(first.read_text(), 'modified\n')
        compose.compose(self.root, verify=True)

    def test_manifest_drift_blocks_staging_before_preflight(self):
        manifest = self.temp / 'resolved.xml'
        manifest.write_text('<manifest><project name="test" revision="' + '1' * 40 + '"/></manifest>')
        sources = json.loads((Path(compose.preflight.BUNDLE) / 'sources.json').read_text())
        with patch.object(compose.preflight, 'inspect') as preflight:
            with self.assertRaisesRegex(ValueError, 'changed Android manifest'):
                compose.precheck(self.root, manifest, sources)
            preflight.assert_not_called()
