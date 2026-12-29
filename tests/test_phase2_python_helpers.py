"""Phase 2A 验收测试：python_gateway 辅助模块冻结/隔离/指纹、内置 cfd 辅助包及 MCP 契约。"""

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
from starbridge.core import macros, python_helpers
from starbridge.core.interface_exposure import expand
from starbridge.core.service import Service, contract
from starbridge.interfaces import mcp_server


STEP = {'id': 'run', 'effect': 'read', 'scope': 'inspect', 'code': "result['ok'] = True"}


class _Named:
    def __init__(self, name, cls_name):
        self._name = name
        self._cls = cls_name

    def getPresentationName(self):
        return self._name

    def getClass(self):
        return SimpleNamespace(getName=lambda: self._cls)


class _Unit(_Named):
    def __init__(self, name):
        super().__init__(name, 'star.common.Units')


class _ScalarQuantity:
    def __init__(self, value=1.0, unit='m', definition='1.0', is_expr=False, sim=None):
        self._value = value
        self._unit = _Unit(unit)
        self._definition = definition
        self._is_expr = is_expr
        self._sim = sim

    def getClass(self):
        return SimpleNamespace(getName=lambda: 'star.common.ScalarPhysicalQuantity')

    def getSimulation(self):
        return self._sim

    def getDefinition(self): return self._definition
    def getIsExpression(self): return self._is_expr
    def getUnits(self): return self._unit
    def getRawValue(self): return self._value
    def getSIValue(self): return self._value

    def setUnits(self, u): self._unit = u

    def setValue(self, v):
        self._value = float(v)
        self._definition = str(v)
        self._is_expr = False

    def setValueAndUnits(self, v, u):
        self.setUnits(u)
        self.setValue(v)

    def setDefinition(self, d):
        self._definition = str(d)
        self._is_expr = '<' in self._definition or '$' in self._definition


class _VectorQuantity:
    def __init__(self, vec=(1.0, 0.0, 0.0), unit='m/s', sim=None):
        self._vec = list(vec)
        self._unit = _Unit(unit)
        self._definition = f'[{vec[0]}, {vec[1]}, {vec[2]}]'
        self._sim = sim

    def getClass(self):
        return SimpleNamespace(getName=lambda: 'star.common.VectorPhysicalQuantity')

    def getSimulation(self): return self._sim
    def getDefinition(self): return self._definition
    def getIsExpression(self): return False
    def getUnits(self): return self._unit
    def getRawVector(self): return list(self._vec)
    def getSIVector(self): return list(self._vec)
    def setUnits(self, u): self._unit = u

    def setComponents(self, c0, c1, c2):
        self._vec = [float(c0), float(c1), float(c2)]
        self._definition = f'[{c0}, {c1}, {c2}]'

    def setComponentsAndUnits(self, c0, c1, c2, u):
        self.setUnits(u)
        self.setComponents(c0, c1, c2)


class _Manager:
    def __init__(self, items):
        self._items = list(items)

    def getObjects(self):
        return list(self._items)

    def hasObject(self, name):
        for item in self._items:
            if item.getPresentationName() == name:
                return item
        return None


class _FieldFunctionManager(_Manager):
    def __init__(self, items, by_func_name):
        super().__init__(items)
        self._by_func = dict(by_func_name)
        self.created = []

    def hasFunction(self, name):
        return name in self._by_func

    def getFunction(self, name):
        if name not in self._by_func:
            # 模拟 STAR-CCM+ 危险行为：未检查存在性就调用 getFunction 会静默创建派生函数！
            self.created.append(name)
            return _Named(name, 'star.common.DerivedFieldFunction')
        return self._by_func[name]


class MockStarGateway:
    interrupted = False

    def __init__(self):
        self.units = _Manager([_Unit('m'), _Unit('mm'), _Unit('deg'), _Unit('m/s')])
        self.ff_velocity = _Named('Velocity', 'star.common.VectorFieldFunction')
        self.ff_custom = _Named('MyCustom', 'star.common.UserFieldFunction')
        self.ff_mgr = _FieldFunctionManager([self.ff_velocity, self.ff_custom], {'Velocity': self.ff_velocity})

        self.inlet = _Named('Inlet', 'star.common.Boundary')
        self.inlet.getBoundaryType = lambda: _Named('Velocity Inlet', 'star.common.InletBoundary')
        self.wall = _Named('Wall', 'star.common.Boundary')
        self.wall.getBoundaryType = lambda: _Named('Wall', 'star.common.WallBoundary')

        self.physics = _Named('Physics 1', 'star.common.PhysicsContinuum')
        self.physics.getModelManager = lambda: _Manager([
            _Named('Steady', 'star.common.SteadyModel'),
            _Named('Laminar', 'star.flow.LaminarModel'),
        ])

        self.region = _Named('Fluid', 'star.common.Region')
        self.region.getRegionType = lambda: _Named('Fluid Region', 'star.common.FluidRegion')
        self.region.getPhysicsContinuum = lambda: self.physics
        self.region.getBoundaryManager = lambda: SimpleNamespace(getBoundaries=lambda: [self.inlet, self.wall])

        self.report = _Named('Drag', 'star.flow.ForceReport')
        self.report.getUnits = lambda: _Unit('N')
        self.report.getReportMonitorValue = lambda: 0.42

        self.monitor = _Named('Drag Monitor', 'star.base.report.ReportMonitor')

        self.alpha_qty = _ScalarQuantity(5.0, 'deg', '<5 deg>', True, sim=self)
        self.alpha_param = _Named('Alpha', 'star.common.ScalarGlobalParameter')
        self.alpha_param.getQuantity = lambda: self.alpha_qty

        self.vel_qty = _VectorQuantity((1.0, 0.0, 0.0), 'm/s', sim=self)
        self.vel_param = _Named('InletVel', 'star.common.VectorGlobalParameter')
        self.vel_param.getQuantity = lambda: self.vel_qty

        self.param_mgr = _Manager([self.alpha_param, self.vel_param])

        self.sim = self
        self.macro = SimpleNamespace(getJavaClass=lambda fqcn: SimpleNamespace(name=fqcn))
        self.jvm = None

    def getObjectKeyAsString(self): return 'sim-k'
    def isModified(self): return False
    def getSessionPath(self): return None
    def verify(self, state): return {'session_path': None, 'modified': False, 'simulation_key': 'sim-k'}
    def getUnitsManager(self): return self.units
    def getFieldFunctionManager(self): return self.ff_mgr
    def getRegionManager(self): return SimpleNamespace(getRegions=lambda: [self.region])
    def getContinuumManager(self): return _Manager([self.physics])
    def getReportManager(self): return _Manager([self.report])
    def getMonitorManager(self): return _Manager([self.monitor])
    def has(self, cls): return cls.name == 'star.common.GlobalParameterManager'
    def get(self, cls):
        if cls.name == 'star.common.GlobalParameterManager':
            return self.param_mgr
        raise KeyError(cls.name)

    def getSimulationIterator(self):
        fs = _Named('AutoSave 1', 'star.common.AutoSaveFileSet')
        fs.getStarUpdate = lambda: SimpleNamespace(getEnabled=lambda: False)
        auto = SimpleNamespace(
            getAutoSaveFileSetManager=lambda: _Manager([fs]),
            getAutoSaveBatch=lambda: True,
            getAutoSaveMesh=lambda: False,
            getCheckpoint=lambda: False,
        )
        return SimpleNamespace(getAutoSave=lambda: auto)


class PythonHelperFreezingAndIsolationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.state = dict(simulation_key='sim-k', session_token='tok',
                          current_file=None, modified=False,
                          star_version={'release': '2612', 'build': '21.06.007'})

    def _run(self, gw, request_id, code, *, helpers=None, effect='read'):
        req = macros.prepare(request_id, [{'id': 's1', 'effect': effect, 'scope': 'test', 'code': code}],
                             engine='python_gateway', helpers=helpers)
        run_dir = self.root / ('run-' + request_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        return req, python_steps.execute(gw, self.state, run_dir, req)

    def test_builtin_cfd_helper_reads_writes_and_avoids_field_function_creation(self):
        gw = MockStarGateway()
        code = '''
# Both attribute and dict access work
assert helpers.cfd is helpers['cfd']
assert 'cfd' in helpers

# Safe field function lookup: missing must return None and NEVER call getFunction()
missing = helpers.cfd.get_field_function(sim, 'DoesNotExist')
found_prog = helpers.cfd.get_field_function(sim, 'Velocity')
found_disp = helpers.cfd.get_field_function(sim, 'MyCustom')

# Quantity reads and writes (scalar & vector & definition)
q_before = helpers.cfd.read_quantity(sim.alpha_qty)
q_after_def = helpers.cfd.set_definition(sim.alpha_qty, '<1 deg>', sim=sim)
q_after_val = helpers.cfd.set_quantity(sim.alpha_qty, 2.5, 'deg', sim=sim)
v_after = helpers.cfd.set_quantity(sim.vel_qty, [3.0, 4.0, 0.0], 'm/s', sim=sim)

result.update(
    missing_is_none=(missing is None),
    found_prog=found_prog.getPresentationName(),
    found_disp=found_disp.getPresentationName(),
    has_drag=helpers.cfd.has_object(sim.getReportManager(), 'Drag'),
    has_missing=helpers.cfd.has_object(sim.getReportManager(), 'Missing'),
    found_drag=helpers.cfd.find_object(sim.getReportManager(), 'Drag').getPresentationName(),
    q_before=q_before,
    q_after_def=q_after_def,
    q_after_val=q_after_val,
    v_after=v_after,
    regions=helpers.cfd.summarize_regions(sim),
    continua=helpers.cfd.summarize_continua(sim),
    reports=helpers.cfd.summarize_reports(sim),
    monitors=helpers.cfd.summarize_monitors(sim),
    parameters=helpers.cfd.list_parameters(sim),
    autosave=helpers.cfd.autosave_status(sim),
)
'''
        _, data = self._run(gw, 'cfd-pack', code, helpers=['cfd'], effect='mutate')
        self.assertEqual(data['execution']['status'], 'completed')
        out = data['execution']['steps'][0]['result']
        self.assertTrue(out['missing_is_none'])
        # Crucial: missing field function NEVER triggered FieldFunctionManager.getFunction!
        self.assertEqual(gw.ff_mgr.created, [])
        self.assertEqual(out['found_prog'], 'Velocity')
        self.assertEqual(out['found_disp'], 'MyCustom')
        self.assertTrue(out['has_drag'])
        self.assertFalse(out['has_missing'])
        self.assertEqual(out['found_drag'], 'Drag')
        self.assertEqual(out['q_after_def']['definition'], '<1 deg>')
        self.assertEqual(out['q_after_val']['raw_value'], 2.5)
        self.assertEqual(out['q_after_val']['unit'], 'deg')
        self.assertEqual(out['v_after']['raw_vector'], [3.0, 4.0, 0.0])
        self.assertEqual(out['regions'][0]['name'], 'Fluid')
        self.assertEqual(len(out['regions'][0]['boundaries']), 2)
        self.assertEqual(out['continua'][0]['models'], ['Steady', 'Laminar'])
        self.assertEqual(out['reports'][0]['value'], 0.42)
        self.assertEqual(out['monitors'][0]['name'], 'Drag Monitor')
        self.assertEqual(len(out['parameters']), 2)
        self.assertTrue(out['autosave']['batch_enabled'])
        self.assertTrue(out['autosave']['any_enabled'])

    def test_custom_file_helper_freezing_fingerprint_and_request_isolation(self):
        helper_file = self.root / 'my_tools.py'
        helper_file.write_text('COUNTER = 0\ndef bump():\n    global COUNTER\n    COUNTER += 1\n    return COUNTER\n')

        gw = MockStarGateway()
        req1, data1 = self._run(gw, 'h1', "result['v'] = helpers.my_tools.bump()", helpers=[str(helper_file)])
        self.assertEqual(data1['execution']['status'], 'completed')
        self.assertEqual(data1['execution']['steps'][0]['result']['v'], 1)
        # Never leaks into sys.modules
        self.assertNotIn('my_tools', sys.modules)
        self.assertNotIn('starbridge_helper_my_tools', sys.modules)

        # Second request gets a fresh isolated module instance (COUNTER resets to 1, no leak!)
        req2, data2 = self._run(gw, 'h2', "result['v'] = helpers.my_tools.bump()", helpers=[str(helper_file)])
        self.assertEqual(data2['execution']['steps'][0]['result']['v'], 1)

        # Frozen request executes cleanly even if file on disk is deleted after prepare!
        frozen_req = macros.prepare('frozen', [{'id': 's1', 'effect': 'read', 'scope': 't',
                                                'code': "result['v'] = helpers.my_tools.bump()"}],
                                    engine='python_gateway', helpers=[str(helper_file)])
        helper_file.unlink()
        run_dir = self.root / 'run-frozen'
        run_dir.mkdir()
        res_frozen = python_steps.execute(gw, self.state, run_dir, frozen_req)
        self.assertEqual(res_frozen['execution']['status'], 'completed')
        self.assertEqual(res_frozen['execution']['steps'][0]['result']['v'], 1)

        # Editing helper file changes SHA-256 and request_id fingerprint
        helper_file.write_text('COUNTER = 10\ndef bump():\n    return COUNTER\n')
        req1_edited = macros.prepare('h1', [{'id': 's1', 'effect': 'read', 'scope': 'test',
                                             'code': "result['v'] = helpers.my_tools.bump()"}],
                                     engine='python_gateway', helpers=[str(helper_file)])
        self.assertNotEqual(req1['fingerprint'], req1_edited['fingerprint'])
        self.assertNotEqual(req1['helpers'][0]['sha256'], req1_edited['helpers'][0]['sha256'])

    def test_helper_validation_rejects_syntax_size_non_python_engine_and_duplicates(self):
        # Syntax error rejected pre-dispatch
        bad_syntax = self.root / 'broken.py'
        bad_syntax.write_text('def oops(:\n    pass\n')
        with self.assertRaisesRegex(ValueError, 'Cannot compile Python helper broken'):
            macros.prepare('bad-syn', [STEP], engine='python_gateway', helpers=[str(bad_syntax)])

        # Oversized file rejected
        big = self.root / 'huge.py'
        big.write_text('#' + 'a' * (python_helpers.MAX_HELPER_BYTES + 10))
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            macros.prepare('bad-size', [STEP], engine='python_gateway', helpers=[str(big)])

        # Non-python_gateway engines reject helpers
        for engine in ('java_batch', 'java_gateway'):
            with self.assertRaisesRegex(ValueError, 'only supported by python_gateway'):
                macros.prepare('bad-eng', [STEP], engine=engine, helpers=['cfd'])

        # Duplicate module name (builtin 'cfd' + file 'cfd.py') rejected
        dup_cfd = self.root / 'cfd.py'
        dup_cfd.write_text('X = 1\n')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            macros.prepare('bad-dup', [STEP], engine='python_gateway', helpers=['cfd', str(dup_cfd)])

        # Relative path or unknown builtin rejected
        with self.assertRaisesRegex(ValueError, 'Unknown built-in helper'):
            macros.prepare('bad-rel', [STEP], engine='python_gateway', helpers=['nonexistent'])
        with self.assertRaisesRegex(ValueError, 'Unknown built-in helper'):
            macros.prepare('bad-rel2', [STEP], engine='python_gateway', helpers=['relative/helper.py'])

        # Helper runtime initialization failure recorded cleanly without running steps
        crasher = self.root / 'crasher.py'
        crasher.write_text('raise RuntimeError("helper boom")\n')
        gw = MockStarGateway()
        _, crashed = self._run(gw, 'crash', "result['ran'] = True", helpers=[str(crasher)], effect='read')
        self.assertEqual(crashed['execution']['status'], 'failed')
        self.assertFalse(crashed['execution']['uncertain'])
        self.assertEqual(crashed['execution']['helper'], 'crasher')
        self.assertEqual(crashed['execution']['steps'][0]['status'], 'not_started')


class PythonHelpersContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_helpers_exposed_in_contract_and_schema_rejects_on_java_engines(self):
        self.assertEqual(contract()['capabilities']['generic_execution']['builtin_helpers'], ['cfd'])
        catalog = await mcp_server.method_catalog()
        work = expand(catalog, capabilities=['work'])
        self.assertIsNone(work['next_offset'])
        self.assertLessEqual(len(json.dumps(work, ensure_ascii=False).encode('utf-8')), 32768)

        schema = catalog['execute_macro']['input_schema']
        validator = Draft202012Validator(schema)
        base = {'session_id': 's', 'request_id': 'r', 'steps': [STEP]}
        self.assertTrue(validator.is_valid({**base, 'helpers': ['cfd']}))
        self.assertTrue(validator.is_valid({**base, 'engine': 'python_gateway', 'helpers': ['cfd']}))
        for engine in ('java_batch', 'java_gateway'):
            self.assertFalse(validator.is_valid({**base, 'engine': engine, 'helpers': ['cfd']}))
            self.assertEqual(Service().call('execute_macro', {**base, 'engine': engine, 'helpers': ['cfd']})['status'], 'rejected')


if __name__ == '__main__':
    unittest.main()
