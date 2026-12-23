/* Per-thread diagnostics for the last synchronous accelerated product. */
static _Thread_local const char *ast_gpu_reason = "No matrix product requested";
static const char *ast_gpu_backend(void) { return *ast_gpu_reason ? "cpu" : "metal"; }
static const char *ast_gpu_fallback(void) { return ast_gpu_reason; }

#ifdef ASTLIN_METAL
#include <float.h>
#import <Metal/Metal.h>
#import <MetalPerformanceShaders/MetalPerformanceShaders.h>

static MPSMatrix *ast_metal_matrix(id<MTLDevice> device, size_t rows, size_t cols, const double *values) {
    size_t stride = [MPSMatrixDescriptor rowBytesForColumns:cols dataType:MPSDataTypeFloat32];
    if (stride < cols * sizeof(float) || rows > device.maxBufferLength / stride) return nil;
    id<MTLBuffer> buffer = [device newBufferWithLength:rows * stride options:MTLResourceStorageModeShared];
    if (!buffer) return nil;
    if (values) {
        for (size_t i = 0; i < rows; ++i) {
            float *row = (float *)((char *)buffer.contents + i * stride);
            for (size_t j = 0; j < cols; ++j) {
                double value = values[i * cols + j];
                if (fabs(value) > FLT_MAX || (value && fabs(value) < FLT_MIN)) return nil;
                row[j] = (float)value;
            }
        }
    }
    MPSMatrixDescriptor *desc = [MPSMatrixDescriptor matrixDescriptorWithRows:rows columns:cols
                                               rowBytes:stride dataType:MPSDataTypeFloat32];
    return [[MPSMatrix alloc] initWithBuffer:buffer descriptor:desc];
}

static const char *ast_metal_product(AstList a, AstList b, int64_t rows, int64_t inner, int64_t cols,
                                     AstList *output, int line) {
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device || !MPSSupportsMTLDevice(device)) return "No compatible Metal device";
        MPSMatrix *left = ast_metal_matrix(device, rows, inner, a.data);
        MPSMatrix *right = ast_metal_matrix(device, inner, cols, b.data);
        if (!left || !right) return "Metal input buffer unavailable or outside float32 range";
        MPSMatrix *result = ast_metal_matrix(device, rows, cols, NULL);
        if (!result) return "Metal result buffer unavailable";
        id<MTLCommandQueue> queue = [device newCommandQueue];
        id<MTLCommandBuffer> command = [queue commandBuffer];
        MPSMatrixMultiplication *kernel = [[MPSMatrixMultiplication alloc] initWithDevice:device
                                      resultRows:rows resultColumns:cols interiorColumns:inner];
        if (!command || !kernel) return "Metal command setup failed";
        [kernel encodeToCommandBuffer:command leftMatrix:left rightMatrix:right resultMatrix:result];
        [command commit];
        [command waitUntilCompleted];
        if (command.status != MTLCommandBufferStatusCompleted) return "Metal command failed";
        *output = ast_float_list(rows * cols, line);
        for (int64_t i = 0; i < rows; ++i) {
            const float *row = (const float *)((char *)result.data.contents + i * result.rowBytes);
            for (int64_t j = 0; j < cols; ++j) {
                if (!isfinite(row[j])) return "Nonfinite float32 result";
                ((double *)output->data)[i * cols + j] = row[j];
            }
        }
        return "";
    }
}
#endif

static AstList ast_gpu_matmul(AstList a, AstList b, int64_t rows, int64_t inner, int64_t cols, int line) {
    if (rows < 0 || inner < 0 || cols < 0) ast_fail(line, "matrix dimensions must be nonnegative");
    if (a.len != ast_mul(rows, inner, line) || b.len != ast_mul(inner, cols, line))
        ast_fail(line, "matrix shape does not match data");
    int64_t count = ast_mul(rows, cols, line);
    if (!count || !inner) {
        ast_gpu_reason = "Empty product";
        AstList zeros = ast_float_list(count, line);
        if (count) memset(zeros.data, 0, (size_t)count * sizeof(double));
        return zeros;
    }
#ifdef ASTLIN_METAL
    ast_vector_check(a, line);
    ast_vector_check(b, line);
    if (a.len <= INT32_MAX && b.len <= INT32_MAX && count <= INT32_MAX) {
        AstList output = {0};
        ast_gpu_reason = ast_metal_product(a, b, rows, inner, cols, &output, line);
        if (!*ast_gpu_reason) return output;
    } else {
        ast_gpu_reason = "Matrix exceeds Metal backend limit";
    }
#else
    ast_gpu_reason = "Built without Metal";
#endif
    return ast_tensor_matmul(a, b, rows, inner, cols, line);
}
