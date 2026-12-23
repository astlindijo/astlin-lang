"""MCP JSON transport against a scripted loopback server."""
import json
import unittest
from unittest.mock import patch

import test_ai


VERSION = '2025-11-25'
INFO = {'protocolVersion': VERSION, 'serverInfo': {'name': 'demo', 'version': '1'},
        'capabilities': {'tools': {}}}
TOOL = {'name': 'lookup', 'inputSchema': {'type': 'object'}}
SESSION = {'Mcp-Session-Id': 'local-session'}


def result(identifier, value, headers=None):
    return 200, {'jsonrpc': '2.0', 'id': identifier, 'result': value}, headers


def post(handler):
    body = json.loads(handler.rfile.read(int(handler.headers['Content-Length'])))
    handler.server.requests.append((handler.path, handler.headers, body))
    if handler.server.script:
        handler.respond(*handler.server.script.pop(0))
    else:
        handler.respond(500, {})


@unittest.skipUnless(test_ai.CC, 'a C compiler and libcurl are required')
class McpTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def run_script(self, program, script):
        with patch.object(test_ai.ModelHandler, 'do_POST', post), test_ai.model_server() as (server, url):
            server.script = script.copy()
            source = '''import "std/ai/mcp.ad" as mcp
            fn main() {
                let url = "%s/mcp"
                %s
            }''' % (url, program)
            output = self.execute(source)
            self.assertEqual(output.returncode, 0, output.stderr)
            self.assertEqual(len(server.requests), len(script))
            self.assertNotIn('private', output.stdout + output.stderr)
            return server.requests

    def test_session_discovery_and_call(self):
        script = [result(1, INFO, SESSION), (202, b''), result(2, {'tools': [], 'nextCursor': 'p2'}),
                  result(3, {'tools': [TOOL]}), result(4, {'content': [{'type': 'text', 'text': '🌍'}]})]
        requests = self.run_script('''
            let init = mcp.connect(url, 3000)
            assert(init.ok)
            let page = mcp.tools(init.session, "")
            assert(page.ok)
            let more = mcp.tools(page.session, json_as_str(page.value["nextCursor"]))
            assert(more.ok and json_as_str(more.value["tools"][0]["name"]) == "lookup")
            gc_collect()
            let answer = mcp.call(more.session, "lookup", json_object())
            assert(answer.ok and json_as_str(answer.value["content"][0]["text"]) == "🌍")
        ''', script)
        self.assertEqual([body['method'] for _, _, body in requests], [
            'initialize', 'notifications/initialized', 'tools/list', 'tools/list', 'tools/call'])
        self.assertEqual(requests[0][2]['params']['protocolVersion'], VERSION)
        self.assertNotIn('id', requests[1][2])
        self.assertEqual(requests[3][2]['params'], {'cursor': 'p2'})
        self.assertEqual(requests[4][2]['params'], {'name': 'lookup', 'arguments': {}})
        for index, (path, headers, body) in enumerate(requests):
            self.assertEqual(path, '/mcp')
            self.assertEqual(body['jsonrpc'], '2.0')
            self.assertEqual(headers['Content-Type'], 'application/json')
            self.assertEqual(headers['Accept'], 'application/json, text/event-stream')
            self.assertEqual(headers.get('MCP-Session-Id'), 'local-session' if index else None)
            self.assertEqual(headers.get('MCP-Protocol-Version'), VERSION if index else None)

    def test_protocol_errors_and_no_retries(self):
        failures = [result(2, INFO), result(1, dict(INFO, protocolVersion='unknown')),
                    result(1, dict(INFO, capabilities={})), (401, b'private'), (200, b'not json'),
                    result(1, INFO, {'Mcp-Session-Id': 'private session'}),
                    result(1, INFO, {'Mcp-Session-Id': 'x' * 1025})]
        script = failures + [result(1, INFO), (202, b'private'),
                             result(1, INFO), (202, b''), result(2, {'tools': [None]}),
                             result(3, {'isError': True, 'content': [{'type': 'text', 'text': 'private'}]}),
                             (200, {'jsonrpc': '2.0', 'id': 4, 'error': {'code': -32602, 'message': 'private'}}),
                             (503, b'private')]
        self.run_script('''
            assert(not mcp.connect("http://example.invalid/mcp", 3000).ok)
            for i in range(%d) {
                let bad = mcp.connect(url, 3000)
                assert(not bad.ok)
                print(bad.error)
            }
            let init = mcp.connect(url, 3000)
            assert(init.ok and not mcp.call(init.session, "lookup", json_null()).ok)
            let page = mcp.tools(init.session, "")
            assert(not page.ok)
            var reply = page
            for i in range(3) {
                reply = mcp.call(reply.session, "lookup", json_object())
                assert(not reply.ok and json_kind(reply.value) == "null")
                print(reply.error)
            }
            assert(reply.status == 503)
        ''' % (len(failures) + 1), script)
