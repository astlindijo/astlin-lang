"""Real native transfers against coordinated loopback servers."""
import json
import tempfile
from pathlib import Path
import threading
import unittest

import test_ai


class ConcurrentHandler(test_ai.ModelHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.requests.append(body)
        prompt = body['messages'][-1]['content']
        if body.get('stream'):
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.close_connection = True
            if prompt == 'broken':
                self.wfile.write(b'data: {oops}\n\n')
                return
            if prompt == 'truncated':
                self.wfile.write(b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
                return
            first = ': ping\r\ndata: {"choices":[\r\ndata: {"delta":{"content":"🌍"}}]}\r\n\r\n'.encode()
            split = first.index('🌍'.encode()) + 1
            self.wfile.write(first[:split])
            self.wfile.write(first[split:])
            # Only the client receiving the first delta can release this request.
            if not self.server.release.wait(5):
                return
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"!"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
            return
        if prompt == 'release':
            self.server.release.set()
        elif len(body['messages']) == 2:
            self.server.barrier.wait(timeout=5)
            if prompt == 'one':
                call = {'type': 'function', 'id': 'abc', 'function': {'name': 'lookup', 'arguments': '{}'}}
                self.respond(200, {'choices': [{'message': {'role': 'assistant', 'tool_calls': [call]},
                                                 'finish_reason': 'tool_calls'}]})
                return
        else:
            prompt = body['messages'][-1]['content']
        self.respond(200, {'choices': [{'message': {'role': 'assistant', 'content': prompt}, 'finish_reason': 'stop'}]})


@unittest.skipUnless(test_ai.CC, 'requires native compiler')
class ConcurrentTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def run_local(self, program):
        with test_ai.model_server() as (server, url):
            server.RequestHandlerClass = ConcurrentHandler
            server.barrier = threading.Barrier(2)
            server.release = threading.Event()
            result = self.execute(program, environment={'ASTLIN_AI_BASE_URL': url + '/v1', 'ASTLIN_CHAT_MODEL': 'test'})
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_overlapping_agents(self):
        self.run_local('''import "std/ai/agent.ad" as agent
        import "std/ai/schema.ad" as schema
        import "std/ai/llm.ad" as llm
        fn main() {
            let client = llm.from_env("ASTLIN_CHAT_MODEL")
            let tools = agent.add(json_array(), "lookup", "Lookup", schema.object([], []))
            let a = agent.begin(client, "", "one", tools, 1)
            let b = agent.begin(client, "", "two", tools, 1)
            gc_collect()
            let first = agent.wait(a)
            assert(first.ok and first.name == "lookup")
            let next = agent.submit(client, first, "tool answer")
            let second = agent.wait(b)
            assert(second.ok and second.text == "two")
            assert(agent.wait(next).text == "tool answer")
            assert(not agent.wait(a).ok)
            assert(not agent.wait(agent.begin(client, "", "", tools, 0)).ok)
        }''')

    def test_streamed_conversation_resumes(self):
        source = (test_ai.ROOT / 'examples/ai/live/conversation.ad').read_text()
        with test_ai.model_server() as (server, url), tempfile.TemporaryDirectory() as directory:
            server.RequestHandlerClass = ConcurrentHandler
            server.release = threading.Event()
            server.release.set()
            path = Path(directory) / 'memory.json'
            for prompt in ('first', 'second', 'truncated'):
                result = self.execute(source, arguments=[str(path), prompt],
                                      environment={'ASTLIN_AI_BASE_URL': url + '/v1', 'ASTLIN_CHAT_MODEL': 'test'})
                if prompt == 'truncated':
                    self.assertNotEqual(result.returncode, 0)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, '🌍!\n')
            self.assertEqual([m['content'] for m in server.requests[1]['messages']],
                             ['Answer concisely.', 'first', '🌍!', 'second'])
            self.assertEqual(len(json.loads(path.read_text())['messages']), 4)

    def test_live_stream_and_failure(self):
        self.run_local('''import "std/ai/stream.ad" as stream
        import "std/ai/llm.ad" as llm
        fn main() {
            let client = llm.from_env("ASTLIN_CHAT_MODEL")
            let request = stream.start(client, "", "start")
            gc_collect()
            let first = stream.next(request)
            assert(first.ok and first.text == "🌍" and not first.done)
            assert(llm.complete(client, "", "release").ok)
            assert(stream.next(request).text == "!")
            let end = stream.next(request)
            assert(end.ok and end.done)
            assert(not stream.next(request).ok)
            let bad = stream.start(client, "", "broken")
            assert(not stream.next(bad).ok)
            let short = stream.start(client, "", "truncated")
            assert(stream.next(short).text == "partial")
            assert(not stream.next(short).ok)
            let cancelled = stream.start(client, "", "start")
            assert(stream.cancel(cancelled))
            assert(not stream.cancel(cancelled))
        }''')

    def test_slot_reuse_and_cancellation(self):
        self.run_local('''import "std/ai/async.ad" as jobs
        import "std/ai/llm.ad" as llm
        fn main() {
            let client = llm.from_env("ASTLIN_CHAT_MODEL")
            var ids: list[int] = []
            for i in range(16) {
                let request = jobs.begin(client, json_array(), json_object(), false)
                assert(request.error == "")
                ids = append(ids, request.id)
            }
            assert(jobs.begin(client, json_array(), json_object(), false).error != "")
            for id in ids { assert(http_cancel(id)) }
            let next = jobs.begin(client, json_array(), json_object(), false)
            assert(not http_cancel(ids[0]))
            assert(jobs.cancel(next))
        }''')
