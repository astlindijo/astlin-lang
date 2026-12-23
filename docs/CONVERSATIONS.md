# Stream a reply and remember the conversation

Configure a Chat Completions model as described in the [AI guide](../AI.md#configure-a-model-server).
Use a new history path in a private directory. Both commands send the current question and
saved conversation to the configured server. They may incur provider charges.

```sh
python3 -m astlin run examples/ai/live/conversation.ad -- ./chat.json "Name two sorting algorithms."
python3 -m astlin run examples/ai/live/conversation.ad -- ./chat.json "Compare their memory use."
```

[The example](../examples/ai/live/conversation.ad) displays text as it arrives and saves
the last eight completed question/answer pairs. An interrupted reply may already be
visible. It is excluded from saved history. The example writes raw text to stdout.
Treat generated text as untrusted and escape it for your display environment.

## Receive text incrementally

```text
import "std/ai/llm.ad" as llm
import "std/ai/stream.ad" as stream

fn main() {
    let client = llm.from_env("ASTLIN_CHAT_MODEL")
    let request = stream.start(client, "Answer concisely.", "What is BM25?")
    while true {
        let part = stream.next(request)
        if not part.ok { fail(part.error) }
        if part.done { break }
        write_stdout(part.text)
    }
    print("")
}
```

Use `stream.chat(client, messages)` for a JSON message array. Each `stream.next`
waits for text, an error or the final `[DONE]` event. `write_stdout` flushes
without adding a newline. If you stop reading early, call `stream.cancel(request)`.
A request is consumed once. The parser handles UTF-8 split across network writes,
comment lines, CR, LF and CRLF separators and multiline SSE data fields.

This client expects one text choice in Chat Completions SSE format. It skips
usage-only events. It rejects malformed JSON, tool deltas, refusals, non-stop finish
reasons and EOF without the terminal marker. It does not parse the Responses API
event format. The body limit applies to the full decompressed stream, which stays
buffered until the request is released.

## Save and reuse messages

`std/ai/memory.ad` uses a versioned JSON object with a `messages` array.

- `memory.empty()` starts an empty history. `memory.load(path)` treats a missing
  file as empty. Check `history.ok` and `history.error` before use. Unreadable,
  malformed, oversized and non-regular files or final-component symlinks fail.
- `memory.remember(history, question, answer, pairs)` returns a new history with
  1–64 pairs retained, dropping the oldest first. Each message is limited to 16,384
  Unicode characters. Only alternating user and assistant text messages are accepted.
- `memory.context(history, system, prompt)` builds messages for `llm.chat`,
  `stream.chat`, `agent.start_chat` or `agent.begin_chat`. An invalid history yields
  JSON null. Supply a fresh system prompt. Save only completed answers and keep
  tool authorization and pending calls outside history.
- `memory.save(history, path)` returns a boolean. It writes a private temporary
  file, syncs it and replaces the destination by rename. The file is plaintext.
  Use a trusted path, one writer per file and separate files per user. There is
  no encryption, file locking, directory sync or automatic secret filtering.
  Record limits count characters and turns, not tokens.

## Run independent agents concurrently

```text
import "std/ai/agent.ad" as agent
import "std/ai/llm.ad" as llm
import "std/ai/schema.ad" as schema

fn finish(client: llm.Client, task: agent.Task) -> str {
    var step = agent.wait(task)
    while step.ok and not step.done {
        if step.name != "extension" { fail("Unexpected tool") }
        step = agent.wait(agent.submit(client, step, ".ad"))
    }
    if not step.ok { fail(step.error) }
    return step.text
}

fn main() {
    let client = llm.from_env("ASTLIN_CHAT_MODEL")
    let tools = agent.add(json_array(), "extension", "Get the Astlin file extension", schema.object([], []))
    let first = agent.begin(client, "Use the tool.", "What extension should I use?", tools, 1)
    let second = agent.begin(client, "Use the tool.", "Suggest a filename for a demo.", tools, 1)
    print(finish(client, first))
    print(finish(client, second))
}
```

`agent.begin` and `agent.submit` enqueue work. `agent.wait` waits for one result
while progressing **all** queued network transfers. For a custom event loop, call
`agent.poll(task, wait_ms)` with 0–1000 ms and consume `progress.step` only when
`progress.ready` is true. A zero wait requests a nonblocking poll. Use
`agent.cancel(task)` to release an unwanted transfer. Cancellation does not undo
a remote action. Always consume or cancel every task.

The implementation uses [libcurl multi](https://curl.se/libcurl/c/curl_multi_poll.html)
(7.66 or later) with 16 shared slots for queued, running and unread requests.
Polling drives network progress on the calling thread. Blocking application code
and synchronous DNS resolution can delay progress. Tool handlers execute in the
application, not on worker threads. Async and streaming calls use the client timeout
for one transfer and do not retry. The existing synchronous APIs retain their retry
policy. Each agent keeps an independent conversation and budget.
