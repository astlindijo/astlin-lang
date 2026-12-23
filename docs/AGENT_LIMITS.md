# Bound an agent run

Use `std/ai/guarded.ad` when the server accepts
[Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
function calls and `max_completion_tokens`, and reports token usage. Configure
the [model server](../AI.md#configure-a-model-server) first. Running this example
sends the prompt and any tool output to that server and may incur charges.

```text
import "std/ai/agent.ad" as agent
import "std/ai/guarded.ad" as guarded
import "std/ai/llm.ad" as llm
import "std/ai/schema.ad" as schema

fn main() {
    let client = llm.from_env("ASTLIN_CHAT_MODEL")
    let tools = agent.add(json_array(), "hours", "Read support hours", schema.object([], []))
    let limits = guarded.Limits(1, 15000, 256, 2048)
    var run = guarded.start(client, "Use the hours tool.", "When is support open?", tools, limits)
    while run.step.ok and not run.step.done {
        if run.step.name != "hours" { fail("Unexpected tool") }
        if guarded.remaining_ms(run) == 0 { fail("Deadline expired") }
        run = guarded.respond(run, "Weekdays 09:00 to 17:00 UTC")
    }
    print(guarded.summary(run))
    if not run.step.ok { fail(run.step.error) }
    print(run.step.text)
}
```

`guarded.Limits(tool_calls, timeout_ms, completion_tokens, total_tokens)` controls
one synchronous conversation. Replace the run with each returned value. Reusing
an earlier immutable value can replay work.

- Allow 1–32 tool calls. The application still authorizes and runs each tool.
  A repeated tool name and parsed argument values in schema field order stop
  the run, even with a fresh call ID. This ignores top-level field order and
  JSON whitespace. Number spelling and nested key order can differ. Keep
  separate idempotency and approval checks for sensitive operations.
- Allow 1–300000 ms across model turns and time spent in application tools.
  Each request uses the shorter of client timeout and remaining time, with one
  attempt regardless of client retry settings. The deadline uses `monotonic_ms()`.
  A late response cannot trigger the next tool. Astlin cannot interrupt a
  blocking handler or reverse its effects. Pass `guarded.remaining_ms(run)`
  into tool timeouts after checking that it is positive.
- Both token limits must be positive. Each request caps completion tokens at
  the smaller of the per-turn limit and the remaining total. The client checks
  positive integer `usage.total_tokens` after each reply and validates any
  prompt and completion breakdown. Missing or inconsistent counts stop the
  run. A final answer at the exact limit succeeds. A tool call at that limit
  is rejected because no budget remains for its follow-up.
- The total is a stop condition, not a billing guarantee. Input tokens can
  push a request beyond the limit before the server reports usage. Requests
  that fail or time out may still be billed.

`guarded.summary(run)` reports attempted turns, calls offered for dispatch,
valid reported tokens including overruns (saturated at int64 maximum), elapsed
milliseconds at observation time, latest status, success and completion flags.
It omits prompts, arguments, responses, keys and errors. Avoid logging the
full run, which contains conversation data.
