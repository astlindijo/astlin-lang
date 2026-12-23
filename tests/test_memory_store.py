import json
from pathlib import Path
import tempfile
import unittest

import test_ai


@unittest.skipUnless(test_ai.CC, 'requires native compiler')
class MemoryTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def test_saved_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'chat.json'
            program = '''import "std/ai/memory.ad" as memory
            fn main() {
                let path = args()[0]
                var history = memory.load(path)
                if not history.ok { print(history.error); return }
                print(history.messages)
                history = memory.remember(history, "question 🌍", "answer", 1)
                assert(memory.save(history, path))
            }'''
            for i in range(3):
                result = self.execute(program, arguments=[str(path)])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), [] if not i else [
                    {'role': 'user', 'content': 'question 🌍'}, {'role': 'assistant', 'content': 'answer'}])
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            data = json.loads(path.read_text())
            data['messages'][0]['role'] = 'system'
            path.write_text(json.dumps(data))
            result = self.execute(program, arguments=[str(path)])
            self.assertIn('Invalid', result.stdout)
            self.assertEqual(json.loads(path.read_text()), data)

    def test_invalid_files_are_not_empty_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'broken.json'
            path.write_bytes(b'\xff')
            program = '''import "std/ai/memory.ad" as memory
            fn main() {
                assert(not memory.load(args()[0]).ok)
                assert(not memory.load(args()[1]).ok)
                assert(not memory.save(memory.empty(), args()[1]))
                assert(memory.load(args()[2]).ok)
            }'''
            result = self.execute(program, arguments=[str(path), directory, str(path.parent / 'new')])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(path.read_bytes(), b'\xff')
