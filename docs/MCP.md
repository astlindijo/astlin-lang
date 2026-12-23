# Use a Model Context Protocol tool

`std/ai/mcp.ad` connects to an operator-selected MCP endpoint with libcurl.
It sends nothing until your program calls `connect`. Use HTTPS or a canonical
loopback HTTP host. Choose a trusted endpoint without credentials in the URL.

The example expects a server you control that offers a read-only `lookup`
tool accepting a string field named `query`. Set `ASTLIN_MCP_URL` to its
endpoint. Running this sends the query and invokes the tool.

```text
import "std/ai/mcp.ad" as mcp

fn main() {
    let init = mcp.connect(env("ASTLIN_MCP_URL"), 10000)
    if not init.ok { print(init.error); return }
    let page = mcp.tools(init.session, "")
    if not page.ok { print(page.error); return }
    let items = page.value["tools"]
    for i in range(json_len(items)) {
        if json_as_str(items[i]["name"]) == "lookup" {
            let params = json_set(json_object(), "query", json_string("Astlin"))
            let reply = mcp.call(page.session, "lookup", params)
            if reply.ok { print(reply.value["content"]) } else { print(reply.error) }
            return
        }
    }
    print("No lookup tool on the first page")
}
```

All three operations return `Result` with `ok`, `session`, `value: json`,
HTTP `status` (zero for local failures) and `error`. Check `ok` before accessing
`value`. A failed call yields JSON null, including when a tool reports
`isError`. Errors omit server response bodies. Always pass the most recent
session to the next operation, including after a failed tool request, to keep
request IDs unique. Keep sessions private since they include the server's
session ID. To fetch another page, pass the returned `nextCursor` string to
`mcp.tools`. Bound page count and stop when the cursor is absent.

The client checks response IDs, protocol version, tools capability, tool list
shape and basic content framing. Your application must check argument and result
schemas, permissions and tool effects. Treat server metadata and tool content
as untrusted. Use explicit allowlists and user approval for sensitive actions.
Never expose all discovered tools automatically to a model.

## Compatibility

The implementation follows the JSON response subset of MCP
[Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports),
[initialization](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
and [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).
It requests 2025-11-25 and also accepts 2025-06-18 or 2025-03-26.
It expects HTTP 200 JSON replies and HTTP 202 with an empty body for the
initialized notification. Optional session IDs must be 1–1024 visible ASCII
bytes. The requested timeout applies separately to each POST (1–300000 ms).
There are no automatic retries. A timeout can occur after the tool ran.

Use servers configured for JSON POST responses. The client advertises both
required media types but cannot process SSE replies. It does not implement
stdio, server-initiated calls, OAuth, explicit session termination or automatic
reconnection. On session expiry, initialize again before issuing new requests.
