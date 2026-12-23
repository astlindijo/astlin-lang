"""Exercise the shipped triage eval against a loopback model, including CI exits."""
import json
import tempfile
import unittest
from pathlib import Path

import test_ai


ROOT = test_ai.ROOT / 'examples/ai'
CASES = ROOT / 'triage_cases.json'


def incidents():
    return [
        {'evidence': 'PDF copy', 'area': 'payments', 'impact': 'routine'},
        {'evidence': 'charged every minute', 'area': 'payments', 'impact': 'loss'},
        {'evidence': 'sign in', 'area': 'identity', 'impact': 'routine'},
        {'evidence': 'changed my password', 'area': 'identity', 'impact': 'intrusion'},
        {'evidence': 'labels are misspelled', 'area': 'software', 'impact': 'routine'},
        {'evidence': 'HTTP 503', 'area': 'software', 'impact': 'outage'},
    ]


@unittest.skipUnless(test_ai.CC, 'requires a C compiler and libcurl')
class TriageTests(unittest.TestCase):
    execute = test_ai.AiNativeTests.execute

    def evaluate(self, answers, threshold, path=CASES):
        source = (ROOT / 'live/triage.ad').read_text()
        with test_ai.model_server() as (server, url):
            server.replies = [
                {'choices': [{'message': {'role': 'assistant', 'content': json.dumps(answer)},
                              'finish_reason': 'stop'}]} for answer in answers]
            result = self.execute(source, arguments=[str(path), str(threshold)],
                                  environment={'ASTLIN_AI_BASE_URL': url + '/v1', 'ASTLIN_CHAT_MODEL': 'triage'})
            self.assertEqual(len(server.requests), len(answers), result.stderr)
            self.assertNotIn('AddressSanitizer', result.stderr)
            return result, [request[2] for request in server.requests]

    def test_threshold_and_prompt_isolation(self):
        cases = json.loads(CASES.read_text())
        answers = incidents()
        answers[0] = dict(answers[0], impact='loss')
        for threshold, status in [(83, 0), (84, 1)]:
            result, requests = self.evaluate(answers, threshold)
            self.assertEqual(result.returncode, status, result.stderr)
            self.assertIn('5/6', result.stdout)
            for request, case in zip(requests, cases):
                payload = request['messages'][1]['content'].splitlines()[0]
                self.assertEqual(json.loads(payload), {'ticket': case['text']})
                schema = request['response_format']['json_schema']['schema']
                self.assertEqual(schema['properties'], {key: {'type': 'string'}
                                                        for key in ('area', 'impact', 'evidence')})

    def test_invalid_predictions_fail_even_when_threshold_met(self):
        answers = incidents()
        answers[0]['area'] = 'private-value'
        answers[1]['evidence'] = 'invented evidence'
        answers[2]['impact'] = 'outage'
        del answers[3]['impact']
        result, _ = self.evaluate(answers, 30)
        self.assertEqual(result.returncode, 2)
        self.assertIn('errors=4', result.stdout)
        self.assertNotIn('private-value', result.stdout + result.stderr)

    def test_validate_entire_dataset_before_network(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cases.json'
            path.write_text(json.dumps(json.loads(CASES.read_text()) + [None]))
            result, _ = self.evaluate([], 80, path)
            self.assertEqual(result.returncode, 2)
