"""用本地替身和真实凭据读取器核对 Python 步骤；不启动 STAR，不把合成数组当作模拟数据。"""

import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from starbridge.bridge.runner import python_steps
from starbridge.core import macros
from starbridge.core.execution_receipt import final_document, load_receipt


def step(identifier, code, effect='read'):
    return {'id': identifier, 'effect': effect, 'scope': 'Synthetic observations only', 'code': code}


class PythonStepsTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.session = Path(root.name)
        self.state = {'session_token': 'test-generation'}
        (self.session / 'session.json').write_text(json.dumps(self.state))
        self.before = {'session_path': '/original.sim', 'modified': False, 'simulation_key': 'test-key',
                       'star_version': {'release': '2612', 'build': 'test'}}
        self.sim = Mock()
        self.sim.getSessionPath.return_value = '/original.sim'
        self.sim.isModified.return_value = False
        self.sim.getObjectKeyAsString.return_value = 'test-key'
        self.gateway = SimpleNamespace(sim=self.sim, macro=SimpleNamespace(), jvm=Mock(),
                                       verify=Mock(return_value=self.before), interrupted=False)

    def prepare(self, *steps, parameters=None, identifier='test'):
        self.request = macros.prepare(identifier, list(steps), parameters, engine='python_gateway')
        self.directory = self.session / 'requests' / macros.request_identifier(identifier)
        self.directory.mkdir(parents=True)
        (self.directory / 'macro-request.json').write_text(json.dumps(self.request))
        self.path = self.directory / 'result.json'

    def receipt(self):
        return load_receipt(self.path, self.request['request_id'])

    def execute(self, **kwargs):
        data = python_steps.execute(self.gateway, self.state, self.directory, self.request, **kwargs)
        self.assertEqual(final_document(self.receipt()), data)
        return data

    def test_compile_entire_request_before_any_mutation(self):
        self.prepare(step('first', 'sim.change()', 'mutate'), step('later', 'if True'))
        with self.assertRaisesRegex(ValueError, 'later'):
            python_steps.validate(self.request)
        self.assertFalse(self.path.exists())
        data = self.execute()
        self.assertEqual(data['status'], 'rejected')
        self.assertEqual([s['status'] for s in data['execution']['steps']], ['not_started'] * 2)
        self.sim.change.assert_not_called()

    def test_preflight_rejects_unbound_or_changed_request(self):
        self.prepare(step('first', 'pass'))
        python_steps.validate(self.request)
        for change in ({'engine': 'java_gateway'}, {'imports': ['java.util.*']}, {'declarations': 'int x;'},
                       {'object_bindings': []}, {'working_directory': '/'}, {'parameters': {'x': float('nan')}},
                       {'parameters': []}, {'steps': [step('first', 'sim.change()', 'mutate')]},
                       {'steps': [{'id': 'source', 'macro': {}, 'effect': 'read', 'scope': 'invalid'}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                python_steps.validate({**self.request, **change})
        self.gateway.verify.assert_not_called()

    def test_running_before_dispatch_and_frozen_observations_across_save_as(self):
        def save_as():
            self.observed = self.receipt()
            self.sim.getSessionPath.return_value = '/saved.sim'
            self.sim.isModified.return_value = True

        self.sim.save_as.side_effect = save_as
        self.prepare(step('read', "private = 1\nshared['x'] = result['x'] = parameters['x']"),
                     step('save', "sim.save_as()\nshared['x'].append(2)\nresult.update(x=parameters['x'], "
                          "private='private' in globals())", 'mutate'), parameters={'x': [1]})
        data = self.execute(before=self.before)
        self.gateway.verify.assert_not_called()
        self.assertIsNone(final_document(self.observed))
        active = self.observed['document']['execution']['steps']
        self.assertEqual([s['status'] for s in active], ['completed', 'running'])
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['before']['session_path'], '/original.sim')
        self.assertEqual(data['after']['session_path'], '/saved.sim')
        self.assertIs(data['after']['modified'], True)
        self.assertEqual(self.request['parameters'], {'x': [1]})
        self.assertEqual([s['result'] for s in data['execution']['steps']],
                         [{'x': [1]}, {'x': [1, 2], 'private': False}])
        self.prepare(step('another', "result.update(shared=shared, private='private' in globals())"),
                     identifier='next')
        self.assertEqual(self.execute()['execution']['steps'][0]['result'], {'shared': {}, 'private': False})

    def test_read_failure_stops_later_mutation_and_preserves_partial_output(self):
        self.prepare(step('read', "result['count'] = 7\nraise LookupError('missing') from KeyError('x')"),
                     step('write', 'sim.change()', 'mutate'))
        execution = self.execute()['execution']
        self.assertEqual(execution['status'], 'failed')
        self.assertFalse(execution['uncertain'])
        self.assertEqual(execution['steps'][0]['result'], {'count': 7})
        self.assertEqual(execution['steps'][0]['error']['cause']['type'], 'KeyError')
        self.assertEqual(execution['steps'][1]['status'], 'not_started')
        self.sim.change.assert_not_called()

    def test_mutation_error_keeps_prior_steps_and_both_diagnostics(self):
        self.prepare(step('read', "result['old'] = 'original'"),
                     step('write', "sim.change()\nresult['invalid'] = sim\nraise RuntimeError('after write')", 'mutate'),
                     step('unstarted', 'sim.change()', 'mutate'))
        execution = self.execute()['execution']
        self.assertEqual(execution['status'], 'partial')
        self.assertTrue(execution['uncertain'])
        self.assertEqual([s['status'] for s in execution['steps']], ['completed', 'uncertain', 'not_started'])
        self.assertEqual(execution['steps'][0]['result'], {'old': 'original'})
        failed = execution['steps'][1]
        self.assertEqual(failed['error']['message'], 'after write')
        self.assertIn('serialization_error', failed)
        self.assertNotIn('result', failed)
        self.sim.change.assert_called_once_with()

    def test_invalid_or_oversized_result_does_not_confirm_a_write(self):
        with patch.object(python_steps, 'MAX_PARSE_BYTES', 160 * 1024):
            for index, expr in enumerate(("float('nan')", "float('inf')", "{1: 'value'}", '(1, 2)',
                                          "'x' * 40000", "'\\ud800'", 'result', 'object()')):
                with self.subTest(expr=expr):
                    self.prepare(step('write', f"result['bad'] = {expr}", 'mutate'), identifier=f'case-{index}')
                    execution = self.execute()['execution']
                    self.assertEqual(execution['status'], 'uncertain')
                    self.assertIn('serialization_error', execution['steps'][0])
                    self.assertNotIn('result', execution['steps'][0])

    def test_lost_response_even_if_caught_discards_gateway_without_reading_it_again(self):
        def lose_response():
            self.gateway.interrupted = True
            raise ConnectionError('lost response')

        self.sim.change.side_effect = lose_response
        self.prepare(step('write', "result['before'] = 10\ntry: sim.change()\nexcept ConnectionError: pass", 'mutate'),
                     step('later', 'sim.change()', 'mutate'))
        with self.assertRaises(python_steps.GatewayInterrupted):
            self.execute()
        data = final_document(self.receipt())
        self.assertEqual(data['status'], 'uncertain')
        self.assertEqual(data['after']['observation'], 'last_observed')
        self.assertEqual(data['execution']['steps'][0]['result'], {'before': 10})
        self.sim.change.assert_called_once_with()
        self.sim.getSessionPath.assert_not_called()

    def test_timeout_or_missing_metadata_is_not_success(self):
        for index, code in enumerate(("raise TimeoutError('read timed out')", "result['x'] = 2")):
            with self.subTest(code=code):
                self.prepare(step('read', code), identifier=f'timeout-{index}')
                self.sim.isModified.return_value = None
                with self.assertRaises(python_steps.GatewayInterrupted):
                    self.execute()
                data = final_document(self.receipt())
                self.assertEqual(data['execution']['status'], 'failed')
                self.assertIn('metadata_error', data['execution'])

    def test_interrupted_verification_never_runs_a_step(self):
        self.prepare(step('write', 'sim.change()', 'mutate'))
        self.gateway.verify.side_effect = ConnectionError('disconnected')
        with self.assertRaises(python_steps.GatewayInterrupted):
            self.execute()
        self.sim.change.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_interrupted_write_keeps_observation_from_before_exit(self):
        self.prepare(step('write', "sim.change()\nresult['changed'] = True\nraise SystemExit(1)", 'mutate'))
        execution = self.execute()['execution']
        self.assertTrue(execution['uncertain'])
        self.assertEqual(execution['steps'][0]['result'], {'changed': True})
        self.assertEqual(execution['steps'][0]['error']['type'], 'SystemExit')
        self.sim.change.assert_called_once_with()

    def test_failed_checkpoint_cannot_replace_last_running_receipt(self):
        self.prepare(step('write', 'sim.change()', 'mutate'))
        replace = Path.replace

        def fail_after_write(path, target):
            if self.sim.change.called:
                raise OSError('simulated disk error')
            return replace(path, target)

        with patch.object(Path, 'replace', fail_after_write), self.assertRaises(OSError):
            self.execute()
        receipt = self.receipt()
        self.assertIsNone(final_document(receipt))
        self.assertEqual(receipt['document']['execution']['steps'][0]['status'], 'running')
        self.sim.change.assert_called_once_with()

    def test_bulk_doubles_uses_one_text_transfer_and_rejects_incomplete_nonfinite_or_wrong_array(self):
        class SyntheticArray:
            name = '[D'

            def getClass(self):
                return SimpleNamespace(getName=lambda: self.name)

            def __len__(self):
                return 3

        self.gateway.macro.samples = array = SyntheticArray()
        transfer = self.gateway.jvm.java.util.Arrays.toString
        transfer.return_value = '[1.25, -0.0, 5.0E-124]'
        code = "result['values'] = bulk_doubles(macro.samples)"
        self.prepare(step('bulk', code))
        self.assertEqual(self.execute()['execution']['steps'][0]['result']['values'], [1.25, -0.0, 5e-124])
        transfer.assert_called_once_with(array)
        for index, text in enumerate(('[1.0]', '[NaN, 1.0, 2.0]', '[1.0, 2.0, Infinity]', '[null, 1.0, 2.0]',
                                      '[1e999, 1.0, 2.0]', '[false, 1.0, 2.0]')):
            with self.subTest(text=text):
                transfer.return_value = text
                self.prepare(step('bulk', code), identifier=f'bad-{index}')
                self.assertEqual(self.execute()['execution']['status'], 'failed')
        array.name = '[I'
        transfer.reset_mock()
        self.prepare(step('bulk', code), identifier='wrong-type')
        self.assertEqual(self.execute()['execution']['status'], 'failed')
        transfer.assert_not_called()
