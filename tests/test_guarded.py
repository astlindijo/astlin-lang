"""Guarded model turns against scripted loopback replies."""
import json
import unittest

import test_agent
import test_ai

PROGRAM = 'import "std/ai/guarded.ad" as guarded\n' + test_agent.PROGRAM


@unittest.skipUnless(test_ai.CC, 'a C compiler and libcurl are required')
class GuardedTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute
    run_script = test_agent.AgentTests.run_script

    def test_budget_and_safe_summary(self):
        program = PROGRAM + '''
        let limits = guarded.Limits(2, 5000, 32, 36)
        let run = guarded.start(connection, "private", "sensitive", tools, limits)
        gc_collect()
        assert(run.step.ok and not run.step.done)
        let answer = guarded.respond(run, "confidential")
        assert(answer.step.ok and answer.step.text == "secret")
        print(guarded.summary(answer))
        assert(not guarded.respond(answer, "again").step.ok)
        }'''
        output, requests = self.run_script(program, [
            test_agent.reply([test_agent.call()]), test_agent.reply(text='secret')])
        self.assertEqual([body['max_completion_tokens'] for body in requests], [32, 18])
        metrics = json.loads(output)
        self.assertGreaterEqual(metrics.pop('elapsed_ms'), 0)
        self.assertEqual(metrics, {'turns': 2, 'calls': 1, 'tokens': 36, 'ok': True,
                                   'done': True, 'status': 200})

    def test_rejects_missing_invalid_and_exhausted_usage(self):
        denied = [dict(test_agent.reply([test_agent.call()]), usage=usage)
                  for usage in [None, {}, {'total_tokens': True}, {'total_tokens': 0},
                                {'total_tokens': -1}, {'total_tokens': 1.5},
                                {'total_tokens': 18}, {'total_tokens': 2**63 - 1},
                                {'total_tokens': 11, 'completion_tokens': 12},
                                {'total_tokens': 11, 'completion_tokens': 10, 'prompt_tokens': 20}]]
        program = PROGRAM + '''
        let limits = guarded.Limits(1, 5000, 10, 18)
        assert(not guarded.start(connection, "", "", tools, guarded.Limits(1, 0, 10, 18)).step.ok)
        for i in range(%d) {
            let run = guarded.start(connection, "", "", tools, limits)
            assert(not run.step.ok and run.step.name == "" and run.step.done)
        }
        }''' % len(denied)
        self.run_script(program, denied)

    def test_overrun_counts_usage_without_integer_overflow(self):
        program = PROGRAM + '''
        let limits = guarded.Limits(1, 5000, 16, 32)
        let run = guarded.start(connection, "", "", tools, limits)
        let denied = guarded.respond(run, "x")
        assert(not denied.step.ok and denied.tokens == 36)
        let next = guarded.start(connection, "", "", tools, limits)
        let overflow = guarded.respond(next, "x")
        assert(not overflow.step.ok and overflow.tokens == 9223372036854775807)
        }'''
        self.run_script(program, [
            test_agent.reply([test_agent.call()]), test_agent.reply(text='over'),
            test_agent.reply([test_agent.call()]),
            dict(test_agent.reply(text='overflow'), usage={'total_tokens': 2**63 - 1})])

    def test_duplicate_arguments_and_tool_deadline(self):
        program = PROGRAM + '''
        let both = agent.add(tools, "pair", "Read", schema.object(["a", "b"], ["integer", "string"]))
        let run = guarded.start(connection, "", "", both, guarded.Limits(2, 5000, 10, 100))
        assert(run.step.ok)
        let denied = guarded.respond(run, "result")
        assert(not denied.step.ok and contains(denied.step.error, "Repeated"))
        let timed = guarded.start(connection, "", "", tools, guarded.Limits(2, 500, 10, 100))
        assert(timed.step.ok)
        sleep_ms(510)
        assert(guarded.remaining_ms(timed) == 0)
        assert(not guarded.respond(timed, "late").step.ok)
        }'''
        self.run_script(program, [
            test_agent.reply([test_agent.call('pair', '{"b":"x","a":1}')]),
            test_agent.reply([test_agent.call('pair', '{"a": 1, "b": "x"}', 'id-2')]),
            test_agent.reply([test_agent.call()])])

    def test_one_attempt_even_for_retryable_error(self):
        program = PROGRAM + '''
        let retrying = llm.Client(connection.base_url, "retry", "", 1000, 5)
        let run = guarded.start(retrying, "", "", tools, guarded.Limits(2, 5000, 32, 100))
        assert(not run.step.ok and run.step.status == 429)
        }'''
        with test_ai.model_server() as (server, url):
            result = self.execute(program, environment={'ASTLIN_AI_BASE_URL': url + '/v1', 'ASTLIN_CHAT_MODEL': 'test'})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(server.requests), 1)
