"""Agent protocol tests against a scripted loopback chat provider."""
import unittest

import test_ai


def call(name='search', arguments='{"query":"extension"}', identifier='id-1'):
    return {'id': identifier, 'type': 'function',
            'function': {'name': name, 'arguments': arguments}}


def reply(calls=None, text=None, finish=None):
    message = {'role': 'assistant', 'content': text}
    if calls is not None:
        message['tool_calls'] = calls
    return {'choices': [{'message': message, 'finish_reason': finish or ('tool_calls' if calls else 'stop')}],
            'usage': {'total_tokens': 18}}


PROGRAM = '''import "std/ai/llm.ad" as llm
import "std/ai/schema.ad" as schema
import "std/ai/agent.ad" as agent
fn main() {
    let connection = llm.from_env("ASTLIN_CHAT_MODEL")
    let fields = schema.object(["query"], ["string"])
    let tools = agent.add(json_array(), "search", "Search docs", fields)
'''


@unittest.skipUnless(test_ai.CC, 'a C compiler and libcurl are required')
class AgentTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def run_script(self, source, replies):
        with test_ai.model_server() as (server, url):
            server.replies = replies.copy()
            result = self.execute(source, environment={'ASTLIN_AI_BASE_URL': url + '/v1',
                                                       'ASTLIN_CHAT_MODEL': 'agent'})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(server.requests), len(replies))
            self.assertEqual(server.replies, [])
            return result.stdout, [request[2] for request in server.requests]

    def test_tool_round_trip(self):
        source = PROGRAM + '''
        let step = agent.start(connection, "system", "question", tools, 1)
        gc_collect()
        assert(step.ok and not step.done and step.name == "search")
        assert(json_as_str(step.arguments["query"]) == "extension")
        let final = agent.respond(connection, step, "Use 🌍.ad")
        assert(final.ok and final.done and final.text == "answer")
        assert(json_as_int(final.usage["total_tokens"]) == 18)
        assert(not agent.respond(connection, final, "again").ok)
        }'''
        _, (first, second) = self.run_script(source, [reply([call()]), reply(text='answer')])
        self.assertFalse(first['parallel_tool_calls'])
        self.assertTrue(first['tools'][0]['function']['strict'])
        self.assertEqual(first['messages'], [{'role': 'system', 'content': 'system'},
                                             {'role': 'user', 'content': 'question'}])
        self.assertEqual(second['messages'], first['messages'] + [
            {'role': 'assistant', 'content': None, 'tool_calls': [call()]},
            {'role': 'tool', 'tool_call_id': 'id-1', 'content': 'Use 🌍.ad'}])

    def test_multiple_tools_and_history(self):
        source = PROGRAM + '''
        let both = agent.add(tools, "read", "Read note", schema.object(["index"], ["integer"]))
        let first = agent.start(connection, "", "", both, 2)
        assert(first.ok and first.name == "search")
        let second = agent.respond(connection, first, "note 4")
        gc_collect()
        assert(second.ok and second.name == "read" and json_as_int(second.arguments["index"]) == 4)
        let last = agent.respond(connection, second, "note text")
        assert(last.ok and last.done and last.text == "done")
        }'''
        read = call('read', '{"index":4}', 'id-2')
        _, (_, middle, last) = self.run_script(source, [
            reply([dict(call(), metadata='discard')]), reply([read]), reply(text='done')])
        self.assertEqual(middle['messages'][2]['tool_calls'], [call()])
        self.assertEqual(last['messages'][:-2], middle['messages'])
        self.assertEqual(last['messages'][-1]['tool_call_id'], 'id-2')

    def test_rejects_invalid_calls_before_dispatch(self):
        replies = [reply([call('shell')]), reply([call(arguments='!')]), reply([call(arguments='{}')]),
                   reply([call(arguments='{"query":5}')]), reply([call(), call()]), reply([None]),
                   reply([call(identifier='')]), reply([call()], finish='length'),
                   reply(text='partial', finish='length'), reply([call(arguments={})]),
                   reply([dict(call(), type='custom')]), reply([dict(call(), function=None)]),
                   reply(text=None), reply([call()], finish='stop'),
                   reply([call(arguments='{"query":"' + 'a' * 16384 + '"}')])]
        for fields in [{'role': 'user'}, {'refusal': 'denied'}, {'function_call': {}}]:
            bad = reply([call()])
            bad['choices'][0]['message'].update(fields)
            replies.append(bad)
        source = PROGRAM + '''
        assert(not agent.start(connection, "", "", tools, 0).ok)
        assert(not agent.start(connection, "", "", agent.add(tools, "search", "", fields), 1).ok)
        assert(not agent.start(connection, "", "", json_parse("[null]"), 1).ok)
        for i in range(%d) {
            let step = agent.start(connection, "", "", tools, 1)
            assert(not step.ok and step.error != "" and step.name == "")
        }
        }''' % len(replies)
        self.run_script(source, replies)

    def test_budget_and_repeated_ids(self):
        source = PROGRAM + '''
        for budget in [1, 2] {
            let step = agent.start(connection, "", "", tools, budget)
            assert(step.ok and not step.done)
            let rejected = agent.respond(connection, step, "result")
            assert(not rejected.ok)
            print(rejected.error)
        }
        }'''
        output, _ = self.run_script(source, [reply([call()]), reply([call(identifier='id-2')]),
                                             reply([call()]), reply([call()])])
        self.assertIn('budget', output.lower())
        self.assertIn('duplicate', output.lower())

    def test_resume_agent(self):
        source = 'import "std/ai/memory.ad" as memory\n' + PROGRAM + '''
        let history = memory.remember(memory.empty(), "first", "answer", 4)
        let messages = memory.context(history, "system", "next")
        assert(agent.start_chat(connection, messages, tools, 1).ok)
        assert(agent.wait(agent.begin_chat(connection, messages, tools, 1)).ok)
        }'''
        _, requests = self.run_script(source, [reply(text='done')] * 2)
        for request in requests:
            self.assertEqual([m['content'] for m in request['messages']], ['system', 'first', 'answer', 'next'])

    def test_search_template(self):
        source = (test_ai.ROOT / 'astlin/templates/agent/main.ad').read_text()
        output, (_, second) = self.run_script(source, [reply([call()]), reply(text='Uses .ad')])
        self.assertIn('Uses .ad', output)
        self.assertIn('.ad', second['messages'][-1]['content'])
