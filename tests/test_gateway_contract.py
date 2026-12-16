"""隔离验证通用宏的引擎选择、公开格式和历史凭据；不启动网关或 STAR。"""

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from jsonschema import Draft202012Validator
from starbridge import cli
from starbridge.core import macros, objects
from starbridge.core.interface_exposure import ENTRY_TOOLS, expand
from starbridge.core.service import METHODS, Service, contract
from starbridge.interfaces import mcp_server


STEP = {'id': 'one', 'effect': 'read', 'scope': 'case', 'code': 'sim.getPresentationName();'}
ARGUMENTS = {'session_id': 'test', 'request_id': 'check', 'steps': [STEP]}


class GatewayRequestTests(unittest.TestCase):
    def test_only_explicit_gateway_changes_legacy_fingerprint(self):
        original = macros.prepare('check', [STEP])
        self.assertEqual(original['fingerprint'], '9277ddc8d7d3511ce14b5e7ab8b2ba7bb6b601d7f5a7e6fc03291fb54fc98dcb')
        self.assertNotIn('engine', original)
        self.assertEqual(macros.prepare('check', [STEP], engine='java_batch'), original)
        fingerprints = {original.pop('fingerprint')}
        for engine in ('java_gateway', 'python_gateway'):
            request = macros.prepare('check', [STEP], engine=engine)
            fingerprints.add(request.pop('fingerprint'))
            self.assertEqual(request, {**original, 'engine': engine})
        self.assertEqual(len(fingerprints), 3)

    def test_python_uses_finite_json_not_java_literals_or_host_compilation(self):
        params = {'numbers': [2**80, -0.5], 'data': {'object_id': 'unbound'}}
        # 语法检查属于绑定安装的工作进程，主机只检查非空源码和数据。
        step = {**STEP, 'code': 'invalid syntax !', 'effect': 'mutate'}
        request = macros.prepare('check', [step], params, imports=[], engine='python_gateway')
        self.assertEqual(request['parameters'], params)
        self.assertNotIn('object_bindings', request)
        for engine in ('java_batch', 'java_gateway'):
            with self.assertRaisesRegex(ValueError, 'signed 64-bit'):
                macros.prepare('check', [STEP], params, engine=engine)
        for invalid in ({'a': [float('nan')]}, {'b': float('inf')}, {1: 'x'}, {'a': (1,)}, []):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'JSON'):
                macros.prepare('check', [STEP], invalid, engine='python_gateway')

    def test_java_gateway_keeps_explicit_object_bindings_and_helpers(self):
        service = Service()
        with patch.object(service, '_operate', return_value={}) as operate, \
             patch.object(objects, 'object_binding', return_value={'key': 'current'}) as bind:
            service.execute_macro(**ARGUMENTS, engine='java_gateway', parameters={'obj': [{'object_id': 'ref'}]},
                                  object_parameters=['obj'], imports=['star.common.*'], declarations='int count;')
        bind.assert_called_once_with('test', 'ref')
        request = operate.call_args.kwargs['macro_request']
        self.assertEqual(request['engine'], 'java_gateway')
        self.assertEqual(request['object_bindings'], [{'path': ['obj', 0], 'binding': {'key': 'current'}}])
        self.assertEqual(request['imports'], ['star.common.*'])
        self.assertEqual(request['declarations'], 'int count;')

    def test_cli_passes_engine_and_preserves_compact_default(self):
        with tempfile.TemporaryDirectory() as root, patch.object(Service, '_operate', return_value={}) as operate:
            arguments = Path(root) / 'args.json'
            arguments.write_text(json.dumps({**ARGUMENTS, 'engine': 'python_gateway'}))
            with patch.object(sys, 'argv', ['starbridge', 'execute_macro', '--arguments', str(arguments)]), \
                 patch.object(sys, 'stdout', new_callable=io.StringIO) as output:
                self.assertEqual(cli.main(), 0)
            self.assertEqual(json.loads(output.getvalue())['result']['result_projection']['view'], 'compact')
            self.assertEqual(operate.call_args.kwargs['macro_request']['engine'], 'python_gateway')

    def test_gateway_history_reports_engine_and_activity_without_overriding_uncertainty(self):
        with tempfile.TemporaryDirectory() as root:
            run = Path(root) / 'requests' / 'macro-check'
            run.mkdir(parents=True)
            activity = run / 'activity.json'
            for engine in ('java_batch', 'java_gateway', 'python_gateway'):
                request = macros.prepare('check', [{**STEP, 'effect': 'mutate'}], engine=engine)
                (run / 'macro-request.json').write_text(json.dumps(request))
                activity.write_text('{"state":"stopped"}')
                result = macros.execution_result(root, 'check', {})
                self.assertEqual(result['engine'], engine)
                self.assertEqual(result['request_activity']['state'], 'unknown' if engine == 'java_batch' else 'stopped')
                self.assertEqual(result['execution']['status'], 'uncertain')
                self.assertTrue(result['execution']['uncertain'])
                state = {'execution_activity': {'macro-check': {'state': 'unknown'}}}
                self.assertEqual(macros.execution_result(root, 'check', state)['request_activity']['state'], 'unknown')
                activity.write_text('{')
                self.assertEqual(macros.execution_result(root, 'check', {})['request_activity']['state'], 'unknown')


class GatewayInterfaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_engine_is_discoverable_without_new_tools_or_work_pagination(self):
        catalog = await mcp_server.method_catalog()
        self.assertEqual(set(catalog), set(METHODS))
        self.assertEqual(ENTRY_TOOLS, {'expand_capabilities', 'query', 'execute'})
        work = expand(catalog, capabilities=['work'])
        self.assertIsNone(work['next_offset'])
        macro = next(item for item in work['methods'] if item['method'] == 'execute_macro')
        schema = macro['arguments_schema']
        self.assertEqual(macro['tool'], 'starbridge.execute')
        self.assertIn('bulk_doubles(java_array)', macro['description'])
        self.assertEqual(schema['properties']['engine']['enum'], ['java_batch', 'java_gateway', 'python_gateway'])
        self.assertNotIn('language', schema['properties'])
        self.assertEqual(schema['properties']['engine']['default'], 'java_batch')
        self.assertEqual(contract()['usage']['defaults']['execute_macro']['engine'], 'java_batch')
        self.assertEqual(Service().get_capabilities()['generic_execution']['engines'], list(macros.ENGINES))
        with patch.object(Service, '_operate', return_value={}) as operate:
            for fields in ({}, {'engine': 'java_gateway'}, {'engine': 'python_gateway', 'imports': []}):
                result = await mcp_server.invoke_method('execute', 'execute_macro', {**ARGUMENTS, **fields})
                self.assertFalse(result.is_error)
                self.assertEqual(operate.call_args.kwargs['macro_request'].get('engine'), fields.get('engine'))

    async def test_invalid_combinations_are_rejected_by_both_schema_and_core(self):
        schema = (await mcp_server.method_catalog())['execute_macro']['input_schema']
        validator = Draft202012Validator(schema)
        source = {'id': 'full', 'effect': 'read', 'scope': 'case',
                  'macro': {'entry_source': '/not-read.java', 'entry_class': 'Example'}}
        self.assertTrue(validator.is_valid({**ARGUMENTS, 'steps': [STEP, source]}))
        invalid = [{'engine': engine} for engine in ('python', '', None, False)] + [{'language': 'python'}]
        for engine in ('java_gateway', 'python_gateway'):
            invalid.extend([{'engine': engine, 'working_directory': '/'}, {'engine': engine, 'steps': [STEP, source]}])
        invalid.extend({'engine': 'python_gateway', **fields} for fields in (
            {'object_parameters': ['obj'], 'parameters': {'obj': 'data'}}, {'imports': ['star.common.*']},
            {'declarations': 'int count;'}))
        with patch.object(Service, '_operate') as operate, patch('starbridge.core.macro_sources.prepare_bundle') as bundle:
            for fields in invalid:
                with self.subTest(fields=fields):
                    arguments = {**ARGUMENTS, **fields}
                    self.assertFalse(validator.is_valid(arguments))
                    self.assertEqual(Service().call('execute_macro', arguments)['status'], 'rejected')
            operate.assert_not_called()
            bundle.assert_not_called()
