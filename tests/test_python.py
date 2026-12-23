"""Local Python script bridge, with no third-party packages or network."""
from pathlib import Path
import sys
import tempfile
import unittest

import test_ai


@unittest.skipUnless(test_ai.CC, "a C compiler is required")
class PythonBridgeTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def test_json_process_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / 'trusted ; $script.py'
            script.write_text('''import json, os, sys, time
mode = json.load(sys.stdin)
assert sys.flags.isolated and "ASTLIN_TEST_PRIVATE" not in os.environ
if mode == "slow":
    time.sleep(10)
elif mode == "exit":
    raise ValueError("private details")
elif mode == "junk":
    print("private details")
elif mode == "oversize":
    print("x" * 1048577)
elif mode == "encoding":
    sys.stdout.buffer.write(bytes([255]))
else:
    json.dump(mode, sys.stdout, ensure_ascii=False)
''')
            source = '''import "std/ai/python.ad" as py
            fn main() {
                let interpreter = args()[0]
                let script = args()[1]
                let data = json_from_strings(["🌍", "text"])
                let answer = py.run(interpreter, script, data, 5000)
                gc_collect()
                assert(answer.ok and json_dump(answer.value) == json_dump(data))
                assert(py.run(interpreter, script, json_null(), 5000).ok)
                for mode in ["exit", "junk", "oversize", "encoding"] {
                    let bad = py.run(interpreter, script, json_string(mode), 5000)
                    assert(not bad.ok and bad.error != "" and json_kind(bad.value) == "null")
                    print(bad.error)
                }
                let slow = py.run(interpreter, script, json_string("slow"), 100)
                assert(not slow.ok and contains(slow.error, "timed out"))
                assert(not py.run(interpreter, "-c", data, 100).ok)
                assert(not py.run("/missing/interpreter", script, data, 100).ok)
                assert(not py.run(interpreter, script, data, 0).ok)
            }'''
            result = self.execute(source, arguments=(sys.executable, str(script)),
                                  environment={"ASTLIN_TEST_PRIVATE": "private details"})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('private details', result.stdout + result.stderr)
            self.assertIn('exceeds', result.stdout)
