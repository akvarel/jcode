import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import coordinator_dispatch as dispatcher


class DispatcherTest(unittest.TestCase):
    def test_shadow_cli_for_flatly_incidents_and_routine_events(self):
        cases = [
            ({'state': 'running'}, 'wait'),
            ({'state': 'passed', 'gate': 'failed', 'operation': 'release'}, 'review'),
            ({'state': 'passed', 'gate': 'passed', 'operation': 'release',
              'expected_revision': 'a9776ce5', 'observed_revision': '307f5d61'}, 'review'),
            ({'state': 'passed', 'gate': 'passed', 'operation': 'release'}, 'review'),
            ({'state': 'passed', 'gate': 'passed', 'operation': 'summary'}, 'summary'),
            ({'state': 'passed', 'operation': 'summary'}, 'review'),
        ]
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            event = Path(tmp) / 'event.json'
            for facts, action in cases:
                with self.subTest(facts=facts):
                    event.write_text(json.dumps(facts))
                    raw = subprocess.check_output([sys.executable, dispatcher.__file__, str(event)])
                    result = json.loads(raw)
                    self.assertEqual(action, result['action'])
                    self.assertFalse(result['model_called'])
                    self.assertFalse(result['release_authorized'])

    @patch('coordinator_dispatch.subprocess.run')
    def test_opt_in_call_and_safe_fallback(self, run):
        event = {'state': 'passed', 'gate': 'passed', 'operation': 'summary', 'log': 'not forwarded'}
        run.return_value.stdout = '{"type":"done","text":"Checks passed.","usage":{"input_tokens":20}}\n'
        self.assertEqual(dispatcher.dispatch(event, True)['usage'], {'input_tokens': 20})
        self.assertNotIn('not forwarded', run.call_args.args[0][-1])
        run.return_value.stdout = '{}'
        self.assertEqual(dispatcher.dispatch(event, True)['fallback'], 'deterministic_summary')
        self.assertEqual(dispatcher.dispatch({'state': 'failed'}, True)['action'], 'review')
        self.assertEqual(run.call_count, 2)

    def test_gate_wrapper_preserves_failure_and_keeps_log_out_of_events(self):
        script = Path(dispatcher.__file__).with_name('coordinator_shadow_gate.py')
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            for code, action in [(0, 'summary'), (7, 'review')]:
                log = Path(tmp) / str(code)
                process = subprocess.run([sys.executable, str(script), '--log', str(log), '--',
                                          sys.executable, '-c', f'print("gate details"); exit({code})'],
                                         capture_output=True, text=True)
                start, finish = map(json.loads, process.stdout.splitlines())
                self.assertEqual(code, process.returncode)
                self.assertEqual('wait', start['action'])
                self.assertEqual(action, finish['action'])
                self.assertFalse(start['model_called'] or finish['model_called'])
                self.assertNotIn('gate details', process.stdout)
                self.assertIn('gate details', log.read_text())
