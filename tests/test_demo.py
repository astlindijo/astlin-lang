"""The first-run example should work outside the checkout, even with no model."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_astlin import CC, ROOT
from tools.build_backend import build_wheel


class DemoTests(unittest.TestCase):
    def cli(self, cwd, library, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith('ASTLIN_')}
        env['PYTHONPATH'] = str(library)
        result = subprocess.run([sys.executable, '-m', 'astlin', 'demo', *args],
                                cwd=cwd, env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_checkout_source_ignores_project_and_compiler(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'astlin.json').write_text('not a project')
            source = self.cli(folder, ROOT, '--source', '--cc', 'missing-compiler')
            self.assertEqual(source, (ROOT / 'examples/first_agent.ad').read_text())

    @unittest.skipUnless(CC, 'a C compiler is required')
    def test_wheel_search_and_no_match(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            installed = root / 'site'
            with zipfile.ZipFile(root / build_wheel(root)) as archive:
                archive.extractall(installed)
            self.assertEqual(self.cli(root, installed, '--source'), (ROOT / 'examples/first_agent.ad').read_text())
            self.assertEqual(self.cli(root, installed, '--cc', CC),
                             'Run astlin build to create a native executable.\nSource: README.md#compiler-commands\n')
            self.assertIn('astlin test', self.cli(root, installed, 'test', 'suite', '--cc', CC))
            self.assertIn('No match', self.cli(root, installed, 'zebras', '--cc', CC))
