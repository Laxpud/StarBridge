"""离线检查宏凭据的原请求、会话世代和步骤约束，不连接 STAR。"""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from starbridge.bridge.runner.macro_execution import final_receipt, reject_request, render
from starbridge.bridge.runner.session_bridge import refresh_request
from starbridge.core.execution_receipt import load_receipt
from starbridge.core.macros import prepare
from starbridge.core.result_view import RESULT_BUDGET_BYTES, project_execution


class GatewayReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run_dir = self.root / 'requests' / 'macro-work'
        self.run_dir.mkdir(parents=True)
        self.path = self.run_dir / 'result.json'
        self.state = dict(session_token='current-generation', current_file=None, modified=False,
                          simulation_key='sim', star_version={'release': '2612', 'build': '21.06.007'})

    def receipt(self, engine='python_gateway'):
        """同一组步骤用于多个引擎，便于区分 ID、引擎与会话世代的核对范围。"""
        steps = [dict(id='inspect', scope='Before', effect='read', code='result.clear();'),
                 dict(id='rename', scope='Name', effect='mutate', code='result.clear();')]
        self.request = prepare('work', steps, engine=engine)
        (self.run_dir / 'macro-request.json').write_text(json.dumps(self.request))
        execution = dict(request_id='work', status='completed', uncertain=False,
                         steps=[dict(id=s['id'], scope=s['scope'], effect=s['effect'], status='completed')
                                for s in steps])
        if engine != 'java_batch':
            (self.root / 'session.json').write_text(json.dumps(self.state))
            execution.update(fingerprint=self.request['fingerprint'], session_token=self.state['session_token'])
            for step in execution['steps']:
                step['result'] = {}
        if engine == 'java_gateway':
            execution['initialization'] = dict(status='completed', effect='mutate')
        return dict(status='ok', execution=execution, after=dict(session_path=None, modified=True))

    def check(self, data, expected='malformed'):
        self.path.write_text(json.dumps(data))
        self.assertEqual(load_receipt(self.path, 'work')['read_status'], expected)
        final = expected == 'valid' and data['status'] != 'running'
        self.assertEqual(final_receipt(self.path), data if final else None)

    def test_gateway_requires_both_bindings(self):
        for engine in ('python_gateway', 'java_gateway'):
            for key in ('fingerprint', 'session_token'):
                with self.subTest(engine=engine, key=key):
                    data = self.receipt(engine)
                    self.check(data, 'valid')
                    data['execution'][key] = 'other'
                    self.check(data)
                    del data['execution'][key]
                    self.check(data)

    def test_same_id_and_steps_from_different_engine_or_session(self):
        previous = self.receipt('java_gateway')
        self.receipt('python_gateway')
        self.check(previous)
        current = self.receipt('java_gateway')
        (self.root / 'session.json').write_text(json.dumps(dict(self.state, session_token='other-generation')))
        self.check(current)

    def test_missing_session_or_request_does_not_downgrade_gateway(self):
        data = self.receipt()
        (self.root / 'session.json').unlink()
        self.check(data, 'unreadable')
        data = self.receipt()
        (self.run_dir / 'macro-request.json').unlink()
        self.check(data, 'unreadable')

    def test_old_batch_and_standalone_probe_without_initialization(self):
        data = self.receipt('java_batch')
        self.check(data, 'valid')
        (self.run_dir / 'macro-request.json').unlink()
        self.check(data, 'valid')

    def test_completed_gateway_step_needs_an_explicit_result_before_recovery(self):
        for engine in ('java_gateway', 'python_gateway'):
            with self.subTest(engine=engine):
                data = self.receipt(engine)
                self.check(data, 'valid')
                step = data['execution']['steps'][1]
                del step['result']
                self.check(data)
                state = dict(self.state, state='uncertain', uncertain_request='macro-work')
                refresh_request(self.root, state)
                self.assertEqual(state['uncertain_request'], 'macro-work')
                for invalid in (None, [], 'text', False):
                    step['result'] = invalid
                    self.check(data)

    def test_unserializable_result_is_not_a_budget_omission_or_recoverable_in_full(self):
        data = self.receipt()
        execution = data['execution']
        data['status'] = execution['status'] = 'partial'
        execution['uncertain'] = True
        completed, failed = execution['steps']
        failed.update(status='uncertain', serialization_error={'type': 'ValueError'})
        del failed['result']
        self.check(data, 'valid')
        source = dict(execution=execution, receipt_read={'read_status': 'valid'})
        for view in ('compact', 'full'):
            projected = project_execution(source, view, 'session', 'work')['result_projection']
            self.assertFalse(projected['business_results_complete'])
            self.assertEqual(projected['unavailable'], [dict(step_id='rename', path='/execution/steps/1/result',
                             reason='serialization_error', recoverable_in_full=False)])
            self.assertEqual(projected['omitted'], [])
            self.assertNotIn('full_result', projected)

        # 同一凭据还可能有已保存的大结果。此时 full 只补回因预算省略的那一步。
        completed['result'] = {'value': 'x' * RESULT_BUDGET_BYTES}
        compact = project_execution(source, 'compact', 'session', 'work')['result_projection']
        self.assertEqual([item['step_id'] for item in compact['omitted']], ['inspect'])
        self.assertEqual(compact['full_result']['method'], 'get_execution')
        full = project_execution(source, 'full', 'session', 'work')
        self.assertEqual(full['execution'], execution)
        self.assertFalse(full['result_projection']['business_results_complete'])
        self.assertEqual(full['result_projection']['unavailable'], compact['unavailable'])

    def test_step_count_order_and_metadata(self):
        for engine in ('java_batch', 'python_gateway'):
            data = self.receipt(engine)
            data['execution']['steps'].reverse()
            self.check(data)
            data['execution']['steps'].pop(0)
            self.check(data)
            for key in ('id', 'scope', 'effect'):
                with self.subTest(engine=engine, key=key):
                    data = self.receipt(engine)
                    data['execution']['steps'][1][key] = 'read'
                    self.check(data)

    def test_running_and_partial_mutation(self):
        data = self.receipt()
        execution = data['execution']
        data['status'] = execution['status'] = 'running'
        execution['steps'][1]['status'] = 'running'
        del execution['steps'][1]['result']
        self.check(data, 'valid')
        data['status'] = execution['status'] = 'partial'
        execution['steps'][1]['status'] = 'failed'
        self.check(data)
        execution['steps'][1]['status'] = 'uncertain'
        execution['uncertain'] = True
        self.check(data, 'valid')
        del execution['steps'][0]['result']
        self.check(data)

    def test_java_gateway_initialization_is_part_of_mutation(self):
        data = self.receipt('java_gateway')
        execution = data['execution']
        del execution['initialization']
        self.check(data)
        for step in execution['steps']:
            step['status'] = 'not_started'
            del step['result']
        execution['initialization'] = dict(status='running', effect='mutate')
        data['status'] = execution['status'] = 'running'
        self.check(data, 'valid')
        data['status'] = 'error'
        execution['status'] = execution['initialization']['status'] = 'failed'
        self.check(data)
        execution['initialization']['effect'] = 'read'
        self.check(data)

    def test_render_and_local_rejection_bind_the_same_request(self):
        self.receipt('java_gateway')
        source = render(self.state, self.request, self.path)
        self.assertIn(self.request['fingerprint'], source)
        self.assertIn(self.state['session_token'], source)
        rejected = reject_request(self.state, self.run_dir, self.request, 'preflight')
        self.assertEqual(final_receipt(self.path), rejected)
