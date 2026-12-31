# Astlin

**Build AI agents and LLM applications in a statically typed language that compiles to native executables.**

[Try the demo](#quickstart) · [Build an agent](#build-a-search-agent) · [Releases](https://github.com/astlindijo/astlin-lang/releases) · [Contribute](CONTRIBUTING.md)

[![Astlin CI](https://github.com/astlindijo/astlin-lang/actions/workflows/ci.yml/badge.svg)](https://github.com/astlindijo/astlin-lang/actions/workflows/ci.yml)

Astlin is an experimental MIT-licensed language for AI applications. Define a struct
once to generate a model’s JSON schema and decode validated replies into typed values.
Use local search as an agent tool and keep control of what gets executed.

## Quickstart

You need **Python 3.10+** and **Clang or GCC** available as `cc`.

```sh
git clone https://github.com/astlindijo/astlin-lang.git
cd astlin-lang
python3 -m astlin demo
```

```text
Run astlin build to create a native executable.
Source: README.md#compiler-commands
```

The demo ranks built-in documentation with BM25. It needs no model, API key, or
libcurl. Try `python3 -m astlin demo schema` or print the editable program with
`python3 -m astlin demo --source`. See [the example](examples/first_agent.ad).

To install the CLI in a virtual environment, download the 0.3.0 wheel from
[GitHub Releases](https://github.com/astlindijo/astlin-lang/releases) and run:

```sh
python3 -m pip install --no-index ./astlin_lang-0.3.0-py3-none-any.whl
astlin demo
```

You can also install from the checkout with `python3 -m pip install --no-index .`.
The compiler has no Python package dependencies. The offline examples build and run
on Ubuntu and macOS in CI. The language and library APIs are experimental.

## Build a search agent

Install the [libcurl 7.66+ development libraries](AI.md#configure-a-model-server)
for the agent template.

```sh
python3 -m astlin init my-agent --template agent
python3 -m astlin test my-agent/tests --sanitize
python3 -m astlin run my-agent/src/main.ad -- --replay
```

Replay validates a sample model tool call and runs the same local search used by
the live agent. It uses no model or network connection. To try live answers,
configure a Chat Completions model with function calling and run:

```sh
python3 -m astlin run my-agent/src/main.ad -- "Which extension does Astlin use?"
```

The configured server receives the question and search results. The project
allows up to three searches. See [the agent loop](AI.md#build-a-tool-calling-agent).

## Learn by building

| Goal | Example |
| --- | --- |
| Generate a model schema from a struct | [Typed JSON contracts](LANGUAGE.md#json-contracts-for-structs) |
| Evaluate a model against labeled examples | [Support ticket triage](docs/TRIAGE.md) |
| Limit agent time, calls and reported token usage | [Guarded runs](docs/AGENT_LIMITS.md) |
| Stream text and save conversation history | [Live conversation](docs/CONVERSATIONS.md) |
| Run multiple agents concurrently | [Concurrent requests](docs/CONVERSATIONS.md#run-independent-agents-concurrently) |
| Discover and call MCP tools | [MCP over HTTP](docs/MCP.md) |
| Call a trusted local Python script | [Python bridge](docs/PYTHON.md) |
| Multiply matrices on an Apple GPU | [Metal and CPU fallback](docs/GPU.md) |

Try the [language tour](examples/tour.ad), read the [AI guide](AI.md), or pick a
[starter contribution](CONTRIBUTING.md). Share a reproducible example or suggest
a workflow using the [issue forms](https://github.com/astlindijo/astlin-lang/issues/new/choose).

## Create your own project

After installing the command:

```sh
astlin init my-app
cd my-app
astlin run
astlin test
astlin build
./build/my-app
```

`init` creates `astlin.json`, `src/main.ad`, and `tests/test_main.ad`, and refuses to
overwrite existing project files. The manifest selects the entry point and test directory:

```json
{
  "name": "my-app",
  "version": "0.1.0",
  "entry": "src/main.ad",
  "test_dir": "tests"
}
```

With no source argument, commands use the manifest in the current directory.
Without a manifest, the entry defaults to `main.ad`. Manifest paths must stay inside
the project directory. The manifest does not declare or download dependencies.

## Compiler commands

```sh
astlin run examples/features.ad -- hello --flag
astlin run examples/greet.ad
astlin check examples/features.ad
astlin build examples/features.ad -o build/features
astlin emit-c examples/features.ad -o build/features.c
astlin run examples/features.ad --sanitize
astlin test tests/ad --sanitize --timeout 10
astlin doctor --cc clang
```

`args()` returns program arguments after `--`, excluding the executable name.
`run` uses a temporary executable and forwards standard input/output and the exit status.
`build` creates output directories as needed and produces a standalone binary. It
defaults to `build/<project-name>` when using a manifest entry, or the source basename
when a file is supplied. Build and C emission refuse to overwrite any imported source.
`--cc` and `--sanitize` are available for `run`, `build`, and `test`.

`test` compiles and runs each `test_*.ad` file as a separate program. Use `assert` for
checks. Failed assertions, compilation errors, nonzero exit statuses, and timeouts
fail the test run; tests receive EOF on standard input. Native test executables must
define their own `main` functions.

## Language features

| Area | Implemented |
| --- | --- |
| Types | `int`, `float`, `bool`, `str`, homogeneous scalar lists, immutable structs |
| AI data | First-class immutable `json`, Unicode chunks, versioned retrieval indexes |
| AI clients | Optional libcurl HTTP, chat, streamed text, indexed/batched embeddings |
| Agents | Bounded tool calls, local argument validation, structured JSON outputs |
| Retrieval | Exact cosine top-k, offline BM25, model checks, source context and persistence |
| Numeric kernels | Float64 dot/norm/cosine, stable softmax/top-k, row-major matrix multiplication |
| Bindings | Inferred locals, `let` for immutable bindings, `var` for reassignment |
| Functions | Typed parameters/returns, recursion, forward calls, lexical scopes |
| Control flow | `if`/`else`, `while`, list/range loops, `break`, `continue` |
| Modules | Relative `.ad` imports with aliases, shared-import deduplication, cycle errors |
| Runtime checks | Integer overflow, division by zero, list/string bounds, conversions, UTF-8 |
| Memory | Compiler-tracked roots and automatic mark-and-sweep collection |
| Library | Terminal/file I/O, command-line arguments, strings, list operations, math |
| Tooling | Project initialization, native test runner, environment diagnostics, source diagnostics |

The language prioritizes small syntax, explicit mutation, checked operations, and
native distribution. Its performance and capabilities have **not** been shown to
outperform Python, C, C++, Java, or C# across workloads.

See [LANGUAGE.md](LANGUAGE.md) for exact semantics and the built-in API, and
[CHANGELOG.md](CHANGELOG.md) for the release changes.

Development release notes and publication steps are in [releases/v0.3.0.md](releases/v0.3.0.md)
and [RELEASING.md](RELEASING.md). `make release` builds the distributions, verifies
their contents, and writes `dist/SHA256SUMS`; public publication is a separate step.

## Imports and data types

```text
# geometry.ad
struct Point {
    x: float
    y: float
}

fn distance(a: Point, b: Point) -> float {
    let dx = a.x - b.x
    let dy = a.y - b.y
    return sqrt(dx * dx + dy * dy)
}
```

```text
# main.ad
import "geometry.ad" as geometry

fn main() {
    let origin = geometry.Point(0.0, 0.0)
    let target: geometry.Point = geometry.Point(3.0, 4.0)
    print(geometry.distance(origin, target))
}
```

## Memory and safety

The compiler registers live strings, lists, and struct fields as roots. It inserts
garbage-collection safe points after rooting values, between statements, and at loop iterations. Unreachable
managed allocations can be reclaimed while a program is running, and remaining
allocations are freed at exit. Generated temporary values may remain rooted until
their enclosing block ends. `gc_collect()` requests a collection; `heap_bytes()`
reports managed payload bytes, excluding runtime metadata and the native stack.

The collector is single-threaded and uses a hash index for expected constant-time
allocation lookup. Large live heaps can still cause pauses. There is no hard memory limit or stack-overflow recovery. Runtime
checks and sanitizer tests provide evidence for the implemented behavior; this is
not a formal safety proof or a security audit.

List operations such as `append` and `updated` return copies. Repeatedly appending
to a growing list can be quadratic. Strings are UTF-8; indexing and slicing count
Unicode scalar values, with no grapheme segmentation or normalization.

## Examples and development

- `examples/features.ad`: imports, structs, lists, strings, arguments.
- `examples/tour.ad`: original syntax and numeric features.
- `examples/greet.ad`: interactive input.
- `examples/file_tool.ad`: read a UTF-8 text file supplied as an argument.
- `examples/primes.ad`, `examples/fibonacci.ad`: numeric programs.
- `tests/ad/`: tests written in Astlin, including a garbage-collection stress test.

```sh
make test          # compiler and CLI integration tests
make test-native   # Astlin tests with address/undefined-behavior sanitizers
make package       # local wheel and source archive in dist/
```

VS Code syntax support is in [editors/vscode](editors/vscode/README.md). It supplies
highlighting, bracket pairing, and comments; semantic completion and editor diagnostics
are future work. The extension has not been published or installed automatically.

## Implementation and remaining work

```text
.ad modules → lexer/parser → namespace/type checks → C generation → C compiler → executable
```

- `astlin/compiler.py`: source loading, syntax, checking, code generation, CLI.
- `astlin/runtime.h`: collector, checked operations, strings, lists, I/O, math.
- `astlin/runtime_json.h`, `runtime_ai.h`, `runtime_http.h`: data, numeric/retrieval kernels, optional transport.
- `astlin/runtime_async.h`, `runtime_storage.h`, `runtime_gpu.h`, `runtime_python.h` implement optional native capabilities.
- `astlin/std/ai/` contains agent, streaming, memory, MCP, Python, RAG and matrix modules.
- `astlin/std/`: reusable library modules written in Astlin.
- `tools/build_backend.py`: dependency-free distribution builder.
- `tests/`: static checks, native integration, CLI, and runtime tests.

GPU support covers explicit Apple Metal matrix multiplication. Native model
training, autograd and ANN indexing remain open. Agents run concurrent network
requests with application-controlled tool execution. No performance advantage
over established AI frameworks has been demonstrated.

Other limits include one-dimensional scalar lists, immutable positional structs,
no recursive struct types, no module re-exports, no closures, exceptions, interfaces,
user generics, language-level async/await, threads, dictionaries, binary-file API, or foreign-function API.
There is no language package registry, formatter, language server, or debugger
integration yet. Integer values are fixed-width and numeric mixing is explicit.
The syntax and APIs remain experimental; compatibility between releases is not guaranteed.
