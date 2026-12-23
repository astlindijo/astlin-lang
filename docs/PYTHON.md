# Calling a trusted Python script

Use this bridge when an existing Python package handles part of an Astlin application.
Each call starts a new process. The compiled program needs a local Python 3.10+
interpreter only when it invokes the bridge. It needs no Python development headers.

Save this as `score.py`.

```python
import json
import statistics
import sys

scores = json.load(sys.stdin)
json.dump({"mean": statistics.mean(scores)}, sys.stdout, allow_nan=False)
```

Save this as `score.ad`.

```text
import "std/ai/python.ad" as py

fn main() {
    let result = py.run(args()[0], args()[1], json_from_floats([2.0, 4.0]), 5000)
    if not result.ok { fail(result.error) }
    print(json_as_float(result.value["mean"]))
}
```

Run from a checkout with both files in the current directory.

```sh
python3 -m astlin run score.ad -- "$(python3 -c 'import sys; print(sys.executable)')" "$PWD/score.py"
```

## Contract

- Pass trusted absolute paths for both interpreter and script. Choose a virtual
  environment's Python executable to access its installed packages. The bridge
  uses POSIX spawn without a shell, starts Python with `-I -X utf8` and supplies
  only `PATH=/usr/bin:/bin` in the environment. Isolated mode excludes the
  script directory and user site packages from the default import path.
- The script reads one JSON value from standard input backed by a temporary
  file. Write exactly one UTF-8 JSON value to standard output and exit with
  code zero. Standard error is discarded. A JSON null result is valid.
  `Result` has `ok: bool`, `value: json` and `error: str`. On failure, the
  value is null and the error excludes script output.
- The serialized input and output are each limited to 1 MiB. Normal Astlin JSON
  limits still apply, including runtime guards during input serialization.
  Choose a timeout from 1 to 300000 ms. The timer starts just before spawning.
  On timeout or excess output, Astlin kills the child process group and reaps
  the direct child. Process creation and OS cleanup can extend elapsed time.
- This is trusted code execution with the caller's privileges and working
  directory. It provides no filesystem or network sandbox. Never let a model
  or untrusted request select executable paths. Use JSON for data only and
  validate inputs and outputs. Avoid scripts that leave background processes.
