# Typed AI applications and evaluation plan

**Goal** — Replace hand-maintained schemas and field extraction with typed contracts, bound agent runs and measure performance on a repeatable task.

- [x] Compile schemas from local and imported structs, check nested records and scalar lists, round-trip them under sanitizers and reject unsupported shapes.
- [x] Use the same contracts for tool arguments and model replies. Keep existing dynamic JSON APIs.
- [x] Enforce elapsed time and token limits on an opt-in agent path. Test malformed usage and exhausted budgets with loopback providers.
- [x] Run a native support triage evaluation against fixed synthetic fixtures, verifying scoring and nonzero failure status. Try cached Qwen3 locally without account access or downloads.
- [x] Review changes, document measured results and limits, check packaging and run both test suites.
