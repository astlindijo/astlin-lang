"""Exercise the agent template from the packaged compiler without a model."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_astlin import CC
from tools.build_backend import build_wheel


@unittest.skipUnless(CC, 'a C compiler and libcurl are required')
class AgentTemplateTests(unittest.TestCase):
    def test_packaged_agent_starts_without_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with zipfile.ZipFile(root / build_wheel(root)) as wheel:
                wheel.extractall(root / 'installed')
            env = {k: v for k, v in os.environ.items() if not k.startswith('ASTLIN_')}
            env['PYTHONPATH'] = str(root / 'installed')

            def astlin(cwd, *args):
                result = subprocess.run([sys.executable, '-m', 'astlin', *args], cwd=cwd,
                                        env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            astlin(root, 'init', 'assistant', '--template', 'agent')
            project = root / 'assistant'
            self.assertIn('Set ASTLIN_CHAT_MODEL', astlin(project, 'run', '--cc', CC))
            astlin(project, 'test', '--cc', CC, '--sanitize')
            env['ASTLIN_CHAT_MODEL'] = 'should-not-be-called'
            env['ASTLIN_AI_BASE_URL'] = 'invalid://must-not-connect'
            replay = astlin(project, 'run', '--cc', CC, '--sanitize', '--', '--replay')
            self.assertEqual(replay.splitlines(), [
                'Replay tool: search',
                'Astlin source files use the .ad extension. [files]',
            ])
