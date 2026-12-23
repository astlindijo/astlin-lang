"""End-to-end structured output checks against a scripted loopback provider."""
import json
import unittest

import test_ai


@unittest.skipUnless(test_ai.CC, 'a C compiler and libcurl are required')
class StructuredOutputTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def test_request_and_local_validation(self):
        valid = '{"city":"Zürich","count":2}'

        def reply(content, finish='stop', **fields):
            message = {'role': 'assistant', 'content': content, **fields}
            return {'choices': [{'message': message, 'finish_reason': finish}],
                    'usage': {'total_tokens': 14}}

        failures = [
            reply(valid, refusal='sensitive refusal'),
            reply(valid, finish='length'),
            reply(valid, finish='content_filter'),
            reply(valid, finish=None),
            reply(valid, tool_calls=[{}]),
            reply(valid, function_call={}),
            reply(valid, role='user'),
            reply(None),
            reply({'city': 'Zürich', 'count': 2}),
            reply('sensitive invalid JSON'),
            reply('{"city":"Zürich","count":"2"}'),
            reply('{"city":"Zürich","count":2,"extra":true}'),
            reply('{"city":"Zürich"}'),
        ]
        with test_ai.model_server() as (server, url):
            server.replies = [reply(valid, refusal=None), *failures]
            source = f'''import "std/ai/llm.ad" as llm
            import "std/ai/schema.ad" as schema
            import "std/ai/structured.ad" as structured
            fn main() {{
                let connection = llm.client({json.dumps(url + '/v1')}, "extract", "")
                let invalid = structured.complete(connection, "", "", json_object())
                assert(not invalid.ok and invalid.status == 0)
                let shape = schema.object(["city", "count"], ["string", "integer"])
                let result = structured.complete(connection, "Extract", "Two in Zürich", shape)
                assert(result.ok and result.status == 200 and result.error == "")
                gc_collect()
                print(result.value)
                assert(json_as_int(result.usage["total_tokens"]) == 14)
                for i in range({len(failures)}) {{
                    let bad = structured.complete(connection, "", "test", shape)
                    assert(not bad.ok and bad.status == 200 and bad.error != "")
                    assert(json_kind(bad.value) == "null")
                    assert(not contains(bad.error, "sensitive"))
                    if i == 1 {{ assert(contains(bad.error, "limit")) }}
                }}
                let denied = llm.client({json.dumps(url + '/v1')}, "unauthorized", "")
                let error = structured.complete(denied, "", "", shape)
                assert(not error.ok and error.status == 401)
                assert(not contains(error.error, "local-test-secret"))
            }}'''
            result = self.execute(source)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), json.loads(valid))
            self.assertEqual(len(server.requests), len(failures) + 2)
            method, path, body, _ = server.requests[0]
            self.assertEqual((method, path), ('POST', '/v1/chat/completions'))
            self.assertEqual(body['messages'], [
                {'role': 'system', 'content': 'Extract'},
                {'role': 'user', 'content': 'Two in Zürich'},
            ])
            self.assertEqual(body['response_format'], {
                'type': 'json_schema',
                'json_schema': {
                    'name': 'astlin_result', 'strict': True,
                    'schema': {
                        'type': 'object', 'required': ['city', 'count'],
                        'properties': {'city': {'type': 'string'}, 'count': {'type': 'integer'}},
                        'additionalProperties': False,
                    },
                },
            })
