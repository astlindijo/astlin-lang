"""Typed AI contracts across compiler, JSON runtime and the standard library."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_ai
from astlin import AstlinError, compile_source
from astlin.compiler import build_native


class RecordChecks(unittest.TestCase):
    def test_limits_apply_to_expanded_shape(self):
        fields = '; '.join(f'key{i}: int' for i in range(50))
        wide = f'struct Leaf {{ {fields} }} struct Pair {{ x: Leaf; y: Leaf }}'
        deep = 'struct Leaf { n: int } ' + ' '.join(
            f'struct L{i} {{ child: L{i-1} }}' for i in range(1, 6))
        deep = deep.replace('child: L0', 'child: Leaf')
        for definitions, root in [(wide, 'Pair'), (deep, 'L5')]:
            with self.subTest(root=root), self.assertRaisesRegex(AstlinError, 'JSON contracts'):
                compile_source(definitions + ' fn main() { json_schema(' + root + ') }')

    def test_bad_contracts(self):
        for source, error in [
            ('json_schema(Missing)', 'struct type'),
            ('json_schema(Choice(""))', 'struct type'),
            ('json_decode(Choice, 1)', 'expected json'),
            ('json_encode(1)', 'struct'),
            ('json_schema(UnknownData)', 'json field'),
            ('json_decode(Choice)', 'expects 2'),
        ]:
            with self.subTest(source=source), self.assertRaises(AstlinError) as caught:
                compile_source('struct Choice { name: str } struct UnknownData { raw: json } fn main() { ' + source + ' }')
            self.assertIn(error, caught.exception.message)


@unittest.skipUnless(test_ai.CC, 'native compiler required')
class RecordTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def test_roundtrip_and_gc(self):
        program = '''import "std/ai/schema.ad" as schema
        struct Source { name: str; score: float }
        struct Report {
            source: Source
            accepted: bool
            count: int
            tags: list[str]
            scores: list[float]
            intervals: list[int]
            flags: list[bool]
        }
        fn example() -> json {
            return json_encode(Report(Source("🌍", 0.2), true, -4, ["a", "世界"], [1.0], [-1, 2], [true, false]))
        }
        fn main() {
            let shape = json_schema(Report)
            print(shape)
            let value = example()
            assert(schema.matches(shape, value))
            let report = json_decode(Report, example())
            gc_collect()
            assert(report.tags[1] == "世界" and report.source.name == "🌍")
            assert(report.scores[0] == 1.0 and report.flags[0] and report.intervals[0] == -1)
            print(json_encode(report))
        }'''
        result = self.execute(program)
        self.assertEqual(result.returncode, 0, result.stderr)
        shape, value = map(json.loads, result.stdout.splitlines())
        self.assertEqual(shape['properties']['tags'], {'type': 'array', 'items': {'type': 'string'}})
        self.assertEqual(shape['properties']['source']['required'], ['name', 'score'])
        self.assertFalse(shape['properties']['source']['additionalProperties'])
        self.assertEqual(value, {'source': {'name': '🌍', 'score': 0.2}, 'accepted': True, 'count': -4,
                                 'tags': ['a', '世界'], 'scores': [1], 'intervals': [-1, 2], 'flags': [True, False]})

    def test_imported_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'types.ad').write_text('struct Order { id: int } fn spec() -> json { return json_schema(Order) }')
            source = '''import "types.ad" as model
            struct Order { name: str }
            fn main() {
                assert(json_dump(model.spec()) == json_dump(json_schema(model.Order)))
                let item = json_decode(model.Order, json_encode(model.Order(42)))
                assert(item.id == 42)
            }'''
            binary = root / 'app'
            build_native(compile_source(source, root / 'app.ad'), binary, test_ai.CC, True)
            result = subprocess.run([str(binary)], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_extra_fields_fail_strict_decode(self):
        result = self.execute('''struct Choice { name: str }
        fn main() {
            let data = json_set(json_encode(Choice("one")), "extra", json_bool(true))
            print(json_decode(Choice, data))
        }''')
        self.assertEqual(result.returncode, 1)
        self.assertIn('runtime error', result.stderr)
