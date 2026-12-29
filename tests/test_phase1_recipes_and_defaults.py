"""Phase 1 验收测试：2612 默认 python_gateway、Python 内置/记忆配方与网关释放接线。"""

import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from jsonschema import Draft202012Validator
from starbridge.bridge.runner import python_steps, session_bridge as sessions
from starbridge.core import macros, memory, recipes
from starbridge.core.interface_exposure import CAPABILITIES, expand
from starbridge.core.service import METHODS, Service
from starbridge.interfaces import mcp_server


STEP = {'id': 'one', 'effect': 'read', 'scope': 'case', 'code': "result['ok'] = True"}


def _write_session(root, session_id, release, *, with_ccmpython3=True):
    directory = root / 'sessions' / session_id
    directory.mkdir(parents=True, exist_ok=True)
    bin_dir = root / f'star-{release}' / 'star' / 'bin'
    bin_dir.mkdir(parents=True, exist_ok=True)
    star = bin_dir / 'starccm+'
    star.write_text('#!/bin/sh\nexit 0\n')
    star.chmod(0o700)
    if with_ccmpython3:
        ccm = bin_dir / 'ccmpython3'
        ccm.write_text('#!' + sys.executable + '\n')
        ccm.chmod(0o700)
    state = dict(
        session_id=session_id, state='ready', ownership='owned',
        process=sessions.process_identity(os.getpid()), star=str(star),
        star_version={'release': release, 'build': '21.06.007' if release == '2612' else '21.02.007'},
        host='localhost', port=47100, session_token='tok', simulation_key='sim-k',
        current_file=None, modified=False,
    )
    sessions.write_json(directory / 'session.json', state)
    return directory, state


class FakeGateway:
    """在内存模拟 STAR Simulation/Macro/JVM，用于真正执行 Python 内置配方并校验安全边界。"""

    interrupted = False

    def __init__(self, *, autosave_batch=False, autosave_mesh=False, autosave_scheduled=False,
                 plots=(), tables=(), reports=()):
        self.step_calls = []
        self.run_calls = 0
        self.mesh_calls = []
        self.extracted = []
        self._autosave_batch = autosave_batch
        self._autosave_mesh = autosave_mesh
        self._autosave_scheduled = autosave_scheduled
        self._plots = list(plots)
        self._tables = list(tables)
        self._reports = list(reports)
        self.sim = self
        self.macro = self
        self.jvm = self._make_jvm()

    def _make_jvm(self):
        class StringWriter:
            def __init__(self):
                self._buf = []
            def write(self, text):
                self._buf.append(text)
            def toString(self):
                return ''.join(self._buf)

        class PrintWriter:
            def __init__(self, writer):
                self._w = writer
            def write(self, text):
                self._w.write(text)
            def flush(self):
                pass
            def checkError(self):
                return False

        return SimpleNamespace(java=SimpleNamespace(io=SimpleNamespace(
            StringWriter=StringWriter, PrintWriter=PrintWriter)))

    def getJavaClass(self, fqcn):
        return SimpleNamespace(
            name=fqcn,
            isInstance=lambda obj: getattr(obj, '_fqcn', None) == fqcn,
        )

    def getObjectKeyAsString(self): return 'sim-k'
    def isModified(self): return False
    def getSessionPath(self): return None
    def verify(self, state):
        return {'session_path': None, 'modified': False, 'simulation_key': 'sim-k'}

    def getSimulationIterator(self):
        gw = self
        class AutoSaveFileSet:
            def getPresentationName(self): return 'AutoSave 1'
            def getStarUpdate(self): return SimpleNamespace(getEnabled=lambda: gw._autosave_scheduled)
        class AutoSave:
            def getAutoSaveFileSetManager(self): return SimpleNamespace(getObjects=lambda: [AutoSaveFileSet()])
            def getAutoSaveBatch(self): return gw._autosave_batch
            def getAutoSaveMesh(self): return gw._autosave_mesh
            def getCheckpoint(self): return False
        class Iterator:
            def getCurrentIteration(self): return 12
            def getCurrentTimeLevel(self): return 0
            def isIterating(self): return False
            def isBusy(self): return False
            def getRunnableSolver(self): return object()
            def getAutoSave(self): return AutoSave()
            def step(self, n, blocking): gw.step_calls.append((n, blocking))
            def run(self, blocking): gw.run_calls += 1
        return Iterator()

    def get(self, cls):
        assert cls.name == 'star.meshing.MeshPipelineController'
        gw = self
        class MeshController:
            def isGeneratingMesh(self): return False
            def generateSurfaceMesh(self): gw.mesh_calls.append('surface')
            def generateVolumeMesh(self): gw.mesh_calls.append('volume')
            def didGenerateSurfaceMesh(self): return 'surface' in gw.mesh_calls
            def didGenerateVolumeMesh(self): return 'volume' in gw.mesh_calls
        return MeshController()

    def getPlotManager(self): return SimpleNamespace(getObjects=lambda: self._plots)
    def getTableManager(self): return SimpleNamespace(getObjects=lambda: self._tables)
    def getReportManager(self): return SimpleNamespace(getObjects=lambda: self._reports)


class DefaultEngineResolutionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, STARBRIDGE_HOME=str(self.root)))
        self.s2612 = 'a' * 32
        self.s2602 = 'b' * 32
        _write_session(self.root, self.s2612, '2612', with_ccmpython3=True)
        _write_session(self.root, self.s2602, '2602', with_ccmpython3=False)
        self.service = Service()

    def test_2612_pure_code_defaults_to_python_gateway_and_java_fields_fall_back_to_batch(self):
        with patch.object(self.service, '_operate', return_value={}) as operate:
            # 2612 pure code -> python_gateway
            self.service.execute_macro(self.s2612, 'r1', [STEP])
            req1 = operate.call_args.kwargs['macro_request']
            self.assertEqual(req1['engine'], 'python_gateway')
            self.assertFalse(operate.call_args.kwargs['release_gateway'])

            # 2612 with imports -> java_batch
            self.service.execute_macro(self.s2612, 'r2', [STEP], imports=['star.common.*'])
            self.assertNotIn('engine', operate.call_args.kwargs['macro_request'])

            # 2612 with declarations -> java_batch
            self.service.execute_macro(self.s2612, 'r3', [STEP], declarations='int x = 1;')
            self.assertNotIn('engine', operate.call_args.kwargs['macro_request'])

            # 2612 with working_directory -> java_batch
            self.service.execute_macro(self.s2612, 'r4', [STEP], working_directory=str(self.root))
            self.assertNotIn('engine', operate.call_args.kwargs['macro_request'])

            # 2612 with explicit java_batch -> java_batch (no silent switch)
            self.service.execute_macro(self.s2612, 'r5', [STEP], engine='java_batch')
            req5 = operate.call_args.kwargs['macro_request']
            self.assertNotIn('engine', req5)

            # Resolved engine is part of request fingerprint
            self.assertNotEqual(req1['fingerprint'], req5['fingerprint'])

            # Non-2612 pure code -> java_batch
            self.service.execute_macro(self.s2602, 'r6', [STEP])
            self.assertNotIn('engine', operate.call_args.kwargs['macro_request'])

    def test_release_gateway_flag_forwards_only_for_gateway_engines(self):
        with patch.object(self.service, '_operate', return_value={}) as operate:
            self.service.execute_macro(self.s2612, 'g1', [STEP], release_gateway=True)
            self.assertTrue(operate.call_args.kwargs['release_gateway'])
            self.service.execute_macro(self.s2612, 'g2', [STEP], engine='java_batch', release_gateway=True)
            self.assertFalse(operate.call_args.kwargs['release_gateway'])
            self.service.execute_macro(self.s2602, 'g3', [STEP], release_gateway=True)
            self.assertFalse(operate.call_args.kwargs['release_gateway'])

    def test_session_status_reports_default_engine(self):
        self.assertEqual(self.service.session_status(self.s2612)['default_engine'], 'python_gateway')
        self.assertEqual(self.service.session_status(self.s2602)['default_engine'], 'java_batch')


class PythonBuiltinRecipesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.state = dict(simulation_key='sim-k', session_token='tok',
                          current_file=None, modified=False,
                          star_version={'release': '2612', 'build': '21.06.007'})

    def _run_py_recipe(self, gw, recipe_id, parameters=None):
        prep = recipes.prepare_recipe(recipe_id, parameters or {}, engine='python_gateway')
        req = macros.prepare('test-' + recipe_id.replace('.', '-'), prep['steps'],
                             prep['parameters'], engine='python_gateway')
        run_dir = self.root / (recipe_id.replace('.', '_') + '_' + str(abs(hash(json.dumps(parameters or {}, sort_keys=True))) % 100000))
        run_dir.mkdir(parents=True, exist_ok=True)
        return python_steps.execute(gw, self.state, run_dir, req)

    def test_list_recipes_exposes_engines_and_python_source(self):
        index = recipes.list_recipes()
        by_id = {item['recipe_id']: item for item in index['recipes']}
        for name in ('solver.status', 'solver.step', 'solver.run', 'mesh.generate',
                     'plot.export', 'table.export', 'report.export'):
            self.assertIn('python_gateway', by_id[name]['engines'])
            detail = recipes.list_recipes(name, include_source=True)
            self.assertIn('python_steps', detail['source'])
        self.assertEqual(by_id['objects.gui_locations']['engines'], ['java_gateway', 'java_batch'])
        self.assertEqual(recipes.resolve_builtin_engine('objects.gui_locations', gateway_available=True), 'java_gateway')
        self.assertEqual(recipes.resolve_builtin_engine('objects.gui_locations', gateway_available=False), 'java_batch')
        with self.assertRaisesRegex(ValueError, 'does not support python_gateway'):
            recipes.prepare_recipe('objects.gui_locations', {'targets': [{}]}, engine='python_gateway')

    def test_python_solver_and_mesh_recipes_execute_and_enforce_autosave_guard(self):
        gw_safe = FakeGateway(autosave_batch=False)
        status = self._run_py_recipe(gw_safe, 'solver.status')
        self.assertEqual(status['execution']['status'], 'completed')
        self.assertEqual(status['execution']['steps'][0]['result']['solver']['current_iteration']['value'], 12)

        stepped = self._run_py_recipe(gw_safe, 'solver.step', {'iterations': 5})
        self.assertEqual(stepped['execution']['status'], 'completed')
        self.assertEqual(gw_safe.step_calls, [(5, True)])

        ran = self._run_py_recipe(gw_safe, 'solver.run')
        self.assertEqual(ran['execution']['status'], 'completed')
        self.assertEqual(gw_safe.run_calls, 1)

        meshed = self._run_py_recipe(gw_safe, 'mesh.generate', {'kind': 'volume'})
        self.assertEqual(meshed['execution']['status'], 'completed')
        self.assertEqual(gw_safe.mesh_calls, ['volume'])

        # Autosave active -> refused in read preflight before any mutation step!
        gw_auto = FakeGateway(autosave_batch=True)
        for rid, params in (('solver.step', {'iterations': 3}), ('solver.run', {}),
                            ('mesh.generate', {'kind': 'volume'})):
            res = self._run_py_recipe(gw_auto, rid, params)
            self.assertEqual(res['execution']['status'], 'failed')
            self.assertFalse(res['execution']['uncertain'])
            self.assertEqual(res['execution']['steps'][1]['status'], 'not_started')
        self.assertEqual(gw_auto.step_calls, [])
        self.assertEqual(gw_auto.run_calls, 0)
        self.assertEqual(gw_auto.mesh_calls, [])

        # Explicitly allowing autosave lets it proceed
        res_ok = self._run_py_recipe(gw_auto, 'solver.step', {'iterations': 2, 'allow_existing_autosave': True})
        self.assertEqual(res_ok['execution']['status'], 'completed')
        self.assertEqual(gw_auto.step_calls, [(2, True)])

    def test_python_export_recipes_enforce_create_new_no_overwrite(self):
        class FakePlot:
            _fqcn = 'star.common.StarPlot'
            def getPresentationName(self): return 'Residuals'
            def getClass(self): return SimpleNamespace(getName=lambda: self._fqcn)
            def export(self, path, delimiter): Path(path).write_text(f'it{delimiter}res\n1{delimiter}0.1\n')

        class FakeTable:
            _fqcn = 'star.common.Table'
            def __init__(self): self.extracted = False
            def getPresentationName(self): return 'Forces'
            def getClass(self): return SimpleNamespace(getName=lambda: self._fqcn)
            def extract(self): self.extracted = True
            def export(self, path, delimiter): Path(path).write_text(f'x{delimiter}f\n0{delimiter}1.5\n')

        class FakeReport:
            _fqcn = 'star.base.report.Report'
            def getPresentationName(self): return 'Lift'
            def getClass(self): return SimpleNamespace(getName=lambda: self._fqcn)
            def printReport(self, pw): pw.write('Lift: 1.23 N\n')

        table = FakeTable()
        gw = FakeGateway(plots=[FakePlot()], tables=[table], reports=[FakeReport()])

        p_out = self.root / 'plot.csv'
        t_out = self.root / 'table.csv'
        r_out = self.root / 'report.txt'
        self.assertEqual(self._run_py_recipe(gw, 'plot.export', {'name': 'Residuals', 'output': str(p_out)})['execution']['status'], 'completed')
        self.assertEqual(p_out.read_text(), 'it,res\n1,0.1\n')

        self.assertEqual(self._run_py_recipe(gw, 'table.export', {'name': 'Forces', 'output': str(t_out), 'extract': True})['execution']['status'], 'completed')
        self.assertTrue(table.extracted)
        self.assertEqual(t_out.read_text(), 'x,f\n0,1.5\n')

        self.assertEqual(self._run_py_recipe(gw, 'report.export', {'name': 'Lift', 'output': str(r_out)})['execution']['status'], 'completed')
        self.assertEqual(r_out.read_text(), 'Lift: 1.23 N\n')

        # Existing output must be rejected in preflight without touching file content
        p_out.write_text('ORIGINAL')
        rejected = self._run_py_recipe(gw, 'plot.export', {'name': 'Residuals', 'output': str(p_out)})
        self.assertEqual(rejected['execution']['status'], 'failed')
        self.assertEqual(rejected['execution']['steps'][1]['status'], 'not_started')
        self.assertEqual(p_out.read_text(), 'ORIGINAL')


class PythonMemoryRecipesAndSurfaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, STARBRIDGE_HOME=str(self.root)))
        self.s2612 = 'c' * 32
        _write_session(self.root, self.s2612, '2612', with_ccmpython3=True)
        self.service = Service()

    async def test_python_memory_recipe_record_safety_and_execute(self):
        # Secret inside Python multi-step recipe is blocked without echoing
        secret = 'sk-proj-' + 'Z9y8' * 10
        bad_entry = {
            'memory_id': 'py-secret-test',
            'problem': 'Read region names',
            'applicability': 'STAR 2612 python_gateway',
            'approach': 'Iterate sim regions in Python',
            'certainty': 'single_observation',
            'recipe': {
                'engine': 'python_gateway',
                'steps': [{'id': 'read', 'effect': 'read', 'scope': 'regions',
                           'code': f"api_key = '{secret}'; result['n'] = 1"}],
                'parameters': {},
            },
        }
        blocked = await mcp_server.invoke_method('execute', 'record_memory', {'entry': bad_entry})
        self.assertTrue(blocked.is_error)
        payload = json.loads(blocked.content[0].text)
        self.assertEqual(payload['error']['type'], 'MemorySensitiveDataError')
        self.assertNotIn(secret, json.dumps(payload))
        self.assertEqual(payload['error']['field_path'], ['entry', 'recipe', 'steps', 0, 'code'])

        # Clean Python recipe records and executes via python_gateway
        good_entry = {
            'memory_id': 'py-region-names',
            'problem': 'List region presentation names',
            'applicability': 'STAR 2612 local session with python_gateway',
            'approach': 'Use sim.getRegionManager().getRegions() in Python',
            'certainty': 'single_observation',
            'recipe': {
                'engine': 'python_gateway',
                'code': "result['names'] = [r.getPresentationName() for r in sim.getRegionManager().getRegions()]",
                'effect': 'read',
                'scope': 'Current region presentation names',
                'parameters': {},
            },
        }
        written = await mcp_server.invoke_method('execute', 'record_memory', {'entry': good_entry})
        self.assertFalse(written.is_error)

        with patch.object(self.service, '_operate', return_value={}) as operate:
            self.service.execute_recipe(self.s2612, 'mem-py-1', 'memory:py-region-names',
                                        expected_revision=1, release_gateway=True)
            req = operate.call_args.kwargs['macro_request']
            self.assertEqual(req['engine'], 'python_gateway')
            self.assertTrue(operate.call_args.kwargs['release_gateway'])

        # Mismatched explicit engine rejected
        with self.assertRaisesRegex(ValueError, 'requires python_gateway'):
            self.service.execute_recipe(self.s2612, 'mem-py-2', 'memory:py-region-names',
                                        expected_revision=1, engine='java_batch')

    async def test_release_gateway_and_idle_seconds_contract_and_idempotency(self):
        catalog = await mcp_server.method_catalog()
        self.assertIn('release_gateway', catalog)
        self.assertIn('release_gateway', CAPABILITIES['work']['methods'])
        work = expand(catalog, capabilities=['work'])
        self.assertIsNone(work['next_offset'])
        self.assertLessEqual(len(json.dumps(work, ensure_ascii=False).encode('utf-8')), 32768)

        # Idempotent release_gateway when no gateway is running
        released = await mcp_server.invoke_method('execute', 'release_gateway', {'session_id': self.s2612})
        self.assertFalse(released.is_error)
        body = json.loads(released.content[0].text)['result']
        self.assertTrue(body['released'])
        self.assertFalse(body['was_running'])
        self.assertFalse(body['gateway_active'])

        # gateway_idle_seconds validation via MCP schema and Core
        open_schema = catalog['open_session']['input_schema']
        validator = Draft202012Validator(open_schema)
        self.assertTrue(validator.is_valid({'create': True, 'project_dir': str(self.root), 'gateway_idle_seconds': 5}))
        self.assertTrue(validator.is_valid({'create': True, 'project_dir': str(self.root), 'gateway_idle_seconds': 3.5}))
        for bad in (0, -1, True):
            self.assertFalse(validator.is_valid({'create': True, 'project_dir': str(self.root), 'gateway_idle_seconds': bad}))
        for bad in (0, -2.5, float('nan'), float('inf'), True):
            with self.assertRaises(ValueError):
                self.service.open_session(create=True, project_dir=str(self.root), gateway_idle_seconds=bad)


if __name__ == '__main__':
    unittest.main()
