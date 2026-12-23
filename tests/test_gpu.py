"""Portable fallback plus opt-in verification on a Metal-equipped Mac."""
import os
import unittest

import test_ai


@unittest.skipUnless(test_ai.CC, 'requires a C compiler')
class GpuTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def test_matrix_product_and_backend(self):
        result = self.execute('''import "std/ai/gpu.ad" as gpu
        import "std/ai/tensor.ad" as tensor
        fn main() {
            let left = tensor.matrix(2, 3, [1.0, 0.5, -1.0, 2.0, 3.0, 4.0])
            let right = tensor.matrix(3, 2, [1.0, 2.0, 0.0, 4.0, 3.0, 0.0])
            let output = gpu.matmul(left, right)
            gc_collect()
            let expected = tensor.matmul(left, right)
            for i in range(4) { assert(output.matrix.values[i] == expected.values[i]) }
            assert(output.matrix.rows == 2 and output.matrix.cols == 2)
            assert(output.backend == "metal" or output.backend == "cpu")
            assert((output.backend == "metal") == (output.fallback == ""))
            print(output.backend, output.fallback)
            let empty = gpu.matmul(tensor.matrix(1, 0, []), tensor.matrix(0, 2, []))
            assert(empty.backend == "cpu" and empty.fallback != "")
            assert(empty.matrix.values[1] == 0.0)
            let huge = gpu.matmul(tensor.matrix(1, 1, [1e100]), tensor.matrix(1, 1, [1.0]))
            assert(huge.backend == "cpu" and huge.matrix.values[0] == 1e100)
        }''')
        self.assertEqual(result.returncode, 0, result.stderr)
        if os.environ.get('ASTLIN_REQUIRE_METAL') == '1':
            self.assertEqual(result.stdout.strip(), 'metal')

    def test_invalid_shape_rejected(self):
        result = self.execute('fn main() { gpu_matmul([1.0], [1.0], 2, 1, 1) }')
        self.assertEqual(result.returncode, 1)
        self.assertIn('matrix shape', result.stderr)
