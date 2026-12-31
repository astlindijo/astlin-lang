"""Check the developer experience from the actual release archives."""
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import build_backend, prepare_release


class ReleaseContents(unittest.TestCase):
    def test_source_includes_public_guides_and_examples(self):
        root = build_backend.ROOT
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / build_backend.build_sdist(directory)
            with tarfile.open(path, 'r:gz') as archive:
                files = {name.removeprefix(build_backend.DIST + '/') for name in archive.getnames()}
            public = list((root / 'docs').glob('*.md'))
            public.extend((root / 'examples').rglob('*.ad'))
            public.extend((root / 'examples').rglob('*.json'))
            expected = {path.relative_to(root).as_posix() for path in public}
            self.assertFalse(expected - files, expected - files)
            self.assertIn('CONTRIBUTING.md', files)
            self.assertIn('examples/first_agent.ad', files)
            self.assertFalse(any(name.startswith('docs/superpowers/') for name in files))

    def test_installed_demo_matches_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / build_backend.build_wheel(directory)
            with zipfile.ZipFile(path) as wheel:
                self.assertEqual(wheel.read('astlin/examples/first_agent.ad'),
                                 (build_backend.ROOT / 'examples/first_agent.ad').read_bytes())

    def test_release_rejects_incomplete_agent_packages(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            incomplete = [p for p in build_backend.package_files() if p.name != 'runtime_async.h']
            with patch.object(build_backend, 'package_files', return_value=incomplete):
                with self.assertRaisesRegex(ValueError, 'runtime_async.h'):
                    prepare_release.prepare(output)
            self.assertFalse((output / 'SHA256SUMS').exists())
