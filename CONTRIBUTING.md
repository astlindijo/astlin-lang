# Contributing to Astlin

A small working example is a useful first contribution. If you hit a bug, [open an issue](https://github.com/astlindijo/astlin-lang/issues/new/choose) with the smallest program that reproduces it.

## Run your first example

From the repository root, use Python 3.10+ and Clang or GCC available as `cc`. This demo runs offline without a model, key or package installation.

```sh
python3 -m astlin doctor
python3 -m astlin check examples/ai_demo.ad
python3 -m astlin run examples/ai_demo.ad
```

Look for these lines in the output of [the demo](examples/ai_demo.ad).

```text
Retrieved source: language
Similarity: 1
Offline BM25 source: language
```

Try changing the BM25 query to `"model servers"`. The lexical result should change to `models`. The vector result stays the same because the demo uses a fixed query vector.

## Pick a first change

- **Examples** — Show how to handle a search with no matches. Use a tiny corpus, print the fallback message and assert that the result is empty.
- **Language tests** — Add a round trip for an empty struct or an empty scalar list to [the JSON contract tests](tests/test_records_json.py). Check the decoded value after `gc_collect()`.
- **Diagnostics** — Find a confusing error while following [the language guide](LANGUAGE.md). Include the failing snippet, the current diagnostic and the wording you expected.

For a syntax change, share a short before-and-after program in an issue first so others can discuss compatibility.

## Verify your change

Run the affected example or test file first. These commands focus on JSON contracts.

```sh
python3 -m unittest discover -s tests -p 'test_records_json.py'
python3 -m astlin test tests/ad/test_schema.ad --sanitize
```

The full suite needs [libcurl development files](AI.md#configure-a-model-server), sanitizer support and permission to listen on loopback for mock servers. Keep new tests deterministic and offline. Use synthetic data and dummy credentials.

```sh
python3 -m astlin doctor --ai
make test
make test-native
```

## Open a pull request

Work on a branch in your fork. Keep each pull request focused on one behavior, include a regression test for fixes and update the relevant example or guide. Describe what you ran and any checks you could not run.

Issues and pull requests are public. Remove secrets, authorization headers, session IDs, private URLs, local paths and customer data from examples and diagnostics. Avoid posting full agent histories or raw logs. For a security vulnerability, use a private reporting channel if available and keep exploit details out of public issues.
