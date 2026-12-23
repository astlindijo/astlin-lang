# Matrix multiplication on Apple GPUs

Import `std/ai/gpu.ad` to opt into synchronous float32 matrix multiplication on
macOS. Astlin links Apple's [Metal Performance Shaders](https://developer.apple.com/documentation/metalperformanceshaders/mpsmatrixmultiplication)
for programs using GPU operations. Use Apple's Clang with a macOS SDK.
Other builds retain the portable CPU path.

```text
import "std/ai/gpu.ad" as gpu
import "std/ai/tensor.ad" as tensor

fn main() {
    let left = tensor.matrix(2, 2, [1.0, 2.0, 3.0, 4.0])
    let right = tensor.matrix(2, 1, [10.0, 20.0])
    let product = gpu.matmul(left, right)
    print(product.backend, product.matrix.values)
    if product.fallback != "" { print(product.fallback) }
}
```

The result contains a `tensor.Matrix` with row-major values, a backend string
(`metal` or `cpu`) and a fallback reason, empty on Metal success. The example
produces values 50 and 110. A missing device, empty dimensions, a buffer or
command failure, nonzero input magnitudes outside the normal float32 range,
nonfinite GPU output or a matrix exceeding 2,147,483,647 elements selects CPU.
Invalid shapes, nonfinite inputs and CPU overflow retain normal runtime errors.

The Metal path copies inputs to shared buffers, waits for completion and widens
results back to Astlin floats. Rounding, cancellation and underflow may differ
from CPU results. Use `tensor.matmul` for the existing float64 path. Setup and
copy costs can dominate small products. This backend only accelerates the
explicit matrix operation.

The underlying built-in `gpu_matmul(a, b, rows, inner, cols)` accepts float
lists and returns a float list. `gpu_backend()` and `gpu_fallback()` report
the most recent call on the current thread. Prefer the wrapper to retain the
diagnostics for each product.

Run the following on a Mac with GPU access to require actual GPU execution
during the numerical test. Omit the environment variable to allow fallback.

```sh
ASTLIN_REQUIRE_METAL=1 python3 -m unittest discover -s tests -p test_gpu.py
```
