"""Phase 0 验收测试：验证已移除旧结构化层、公用模块迁移及收敛后的公开接口面。"""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from jsonschema import Draft202012Validator
from starbridge.bridge.runner.java_runtime import java_literal
from starbridge.core import api_docs, guide_docs, javadoc, json_io, macros, memory, recipes
from starbridge.core.interface_exposure import CAPABILITIES, EXECUTE_METHODS, READ_METHODS, expand
from starbridge.core.service import METHODS, Service, contract
from starbridge.interfaces import mcp_server


REMOVED_METHODS = (
    'get_capabilities', 'find_objects', 'browse_tree', 'search_settings', 'relocate_object',
    'describe_object', 'read_properties', 'modify_property', 'execute_operation', 'inspect_session',
)


class Phase0SurfaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_structured_methods_and_catalog_resource_are_removed(self):
        self.assertEqual(len(METHODS), 22)
        self.assertNotIn('structured', CAPABILITIES)
        self.assertEqual(set(CAPABILITIES), {'work', 'api', 'memory', 'recipes', 'reference'})
        self.assertEqual(len(READ_METHODS), 13)
        self.assertEqual(len(EXECUTE_METHODS), 9)
        catalog = await mcp_server.method_catalog()
        self.assertEqual(set(catalog), set(METHODS))
        for removed in REMOVED_METHODS:
            self.assertNotIn(removed, METHODS)
            self.assertNotIn(removed, catalog)
            self.assertFalse(hasattr(Service, removed))
            self.assertEqual(Service().call(removed, {})['status'], 'rejected')
        resources = await mcp_server.server.list_resources()
        templates = await mcp_server.server.list_resource_templates()
        uris = {str(item.uri) for item in resources} | {str(item.uri_template) for item in templates}
        self.assertIn('starbridge://contract', uris)
        self.assertFalse(any('catalog' in uri for uri in uris))

    async def test_contract_exposes_generic_execution_and_lifecycle_capabilities(self):
        data = contract()
        self.assertEqual(data['methods'], list(METHODS))
        self.assertEqual(data['capabilities']['generic_execution']['engines'], list(macros.ENGINES))
        self.assertEqual(data['capabilities']['session_lifecycle']['methods'],
                         ['open_session', 'save_session', 'close_session', 'release_gateway'])
        self.assertEqual(Service().call('get_contract', {})['result'], data)
        index = expand(await mcp_server.method_catalog())
        self.assertEqual([item['id'] for item in index['capabilities']],
                         ['work', 'api', 'memory', 'recipes', 'reference'])

    async def test_execute_macro_schema_rejects_removed_object_parameters(self):
        schema = (await mcp_server.method_catalog())['execute_macro']['input_schema']
        self.assertNotIn('object_parameters', schema['properties'])
        validator = Draft202012Validator(schema)
        self.assertFalse(validator.is_valid({
            'session_id': 'test', 'request_id': 'req',
            'steps': [{'id': 's1', 'effect': 'read', 'scope': 'sim', 'code': 'return;'}],
            'object_parameters': ['target'],
        }))


class Phase0RelocatedUtilitiesTests(unittest.TestCase):
    def test_json_io_read_json_and_same_value(self):
        with tempfile.TemporaryDirectory() as root:
            valid = Path(root) / 'ok.json'
            valid.write_text('{"a": 1, "b": [true, null, "桥"]}', encoding='utf-8')
            self.assertEqual(json_io.read_json(valid), {'a': 1, 'b': [True, None, '桥']})
            dup = Path(root) / 'dup.json'
            dup.write_text('{"a": 1, "a": 2}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                json_io.read_json(dup)
            nan = Path(root) / 'nan.json'
            nan.write_text('{"a": NaN}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Invalid JSON constant'):
                json_io.read_json(nan)
        self.assertTrue(json_io.same_value(1, 1.0))
        self.assertFalse(json_io.same_value(True, 1))
        self.assertFalse(json_io.same_value(False, 0))
        self.assertTrue(json_io.same_value({'k': [1, None]}, {'k': [1.0, None]}))

    def test_java_literal_relocated_in_java_runtime(self):
        self.assertEqual(java_literal(None), 'null')
        self.assertEqual(java_literal(True), 'true')
        self.assertEqual(java_literal(42), 'Long.valueOf("42")')
        self.assertEqual(java_literal(1.5), 'Double.valueOf("1.5")')
        self.assertEqual(java_literal(['a', None]), 'java.util.Arrays.asList(new Object[]{"a",null})')
        self.assertEqual(java_literal({'k': 'v'}), 'fields("k","v")')
        with self.assertRaises(ValueError):
            java_literal(float('nan'))
        with self.assertRaises(ValueError):
            java_literal(2 ** 63)

    def test_javadoc_relocated_in_core_and_used_by_docs(self):
        page = javadoc.Page('<div class="member-signature"><span class="return-type">void</span> <a>run</a></div>')
        self.assertEqual(page.root.part('member-signature'), 'void run')
        self.assertIs(api_docs.Element, javadoc.Element)
        self.assertIs(guide_docs.Page, javadoc.Page)
        self.assertIs(api_docs.installation_version, javadoc.installation_version)

    def test_gui_locations_recipe_uses_child_path_without_object_reference(self):
        prepared = recipes.prepare_recipe('objects.gui_locations', {
            'targets': [{'child_path': [{'name': 'Regions'}], 'property_name': 'PresentationName'}],
            'include_properties': True,
        })
        self.assertNotIn('object_parameter_paths', prepared)
        self.assertEqual(prepared['parameters']['targets'][0]['child_path'], [{'name': 'Regions'}])
        with self.assertRaises(ValueError):
            recipes.prepare_recipe('objects.gui_locations', {
                'targets': [{'object': {'object_id': 'legacy-id'}}],
            })

    def test_legacy_object_reference_memory_recipe_readable_but_rejected_on_execute(self):
        # 已有项目共享记忆中含 object_reference 的条目仍可正常读取，但执行时明确拒绝。
        repo_root = Path(__file__).resolve().parents[1]
        entry = memory.get_memory('current-object-parameter-rename', str(repo_root))
        self.assertEqual(entry['recipe']['parameters']['target']['type'], 'object_reference')
        with self.assertRaisesRegex(ValueError, 'object_reference'):
            recipes.validate_recipe(entry['recipe'])


if __name__ == '__main__':
    unittest.main()
