# AI runtime implementation plan

**Goal** — Extend native AI applications with six independently usable capabilities.

**Architecture** — Reuse libcurl for concurrent agent requests, incremental SSE and MCP. Keep storage, Python and GPU support optional and isolate platform-specific code. Existing chat, agent, JSON and CPU contracts remain usable.

- [x] Test concurrent provider requests, streamed UTF-8 across writes, early delivery, cancellation and malformed responses. Add a bounded single-threaded libcurl multi event loop and reuse agent validation.
- [x] Round-trip bounded conversation history through an atomic, private file and feed it into a new turn.
- [x] Exercise initialize, list and tool calls against a local MCP fixture.
- [x] Check JSON exchange with a trusted Python script including failure and timeout.
- [x] Compare Metal matrix multiplication or explicit fallback against CPU reference.
- [x] Review documentation, native and Python tests, package contents, and limitations.
