"""隔离验证网关 Java 预编译、单次派发与加载器生命周期，不启动 STAR 或连接端口。"""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from starbridge.bridge.runner import gateway_java, macro_execution as mx
from starbridge.core import execution_receipt
from starbridge.core.macros import prepare


class JavaDispatchTests(unittest.TestCase):
    def setUp(self):
        self.session = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.run_dir = self.session / 'requests' / 'macro-change'
        self.state = dict(star=sys.executable, host='localhost', port=1234, current_file=None,
                          modified=False, session_token='session-1', simulation_key='sim-1',
                          star_version=dict(release='2612', build='21.06.007'))
        (self.session / 'session.json').write_text(json.dumps(self.state))
        self.steps = [dict(id='move', scope='region', effect='mutate', code='result.put("value", 3);')]
        self.request = prepare('change', self.steps, engine='java_gateway')
        self.popen = self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('Unexpected client')))
        self.installation = self.enterContext(patch.object(mx, '_installation', return_value=(self.session, 'javac', ())))
        self.javac = self.enterContext(patch.object(mx, '_run_javac', side_effect=self.compile))

    def compile(self, compiler, arguments, directory, timeout, **kwargs):
        # 保留真实编译准备与产物检查，只替换 javac 进程，按传入的两个源码单元生成占位文件。
        self.assertEqual(json.loads((directory / 'macro-request.json').read_text()), self.request)
        program, launch = map(Path, arguments[-2:])
        self.assertIn(self.request['fingerprint'], program.read_text())
        self.assertIn(self.state['session_token'], program.read_text())
        self.assertIn('true ? runtime : null', launch.read_text())
        self.assertEqual(timeout, 90)
        for name in (program.stem, program.stem + '$Payload', program.stem + '$PayloadContext',
                     launch.stem, launch.stem + '$RequestClassLoader'):
            (directory / 'classes' / (name + '.class')).touch()
        return subprocess.CompletedProcess(arguments, 0, '', '')

    def execute(self, dispatch):
        return mx.execute(self.state, self.run_dir, self.request, 120, None, gateway_dispatch=dispatch)

    def test_dispatch_observes_frozen_sources_and_preserves_uncertain_receipt(self):
        def dispatch(directory, request, timeout):
            self.assertEqual((directory, request, timeout), (self.run_dir, self.request, 120))
            compilation = json.loads((directory / 'compilation.json').read_text())
            self.assertEqual(compilation['transport'], 'gateway')
            self.assertEqual(compilation['star_compiles'], 'none')
            self.assertEqual(compilation['working_directory'], 'session_private_directory')
            self.assertNotIn('cwd_plugin_provider', compilation)
            self.assertFalse((directory / 'command.json').exists())
            step = dict(mx.step_metadata(self.steps[0]), status='uncertain')
            execution = dict(request_id='change', fingerprint=request['fingerprint'], session_token='session-1',
                             status='uncertain', uncertain=True, steps=[step],
                             initialization=dict(status='completed', effect='mutate'))
            receipt = dict(status='uncertain', execution=execution, after=dict(session_path=None, modified=True))
            result = directory / 'result.json'
            result.write_text(json.dumps(receipt))
            return mx.final_receipt(result)

        result = self.execute(dispatch)
        self.assertEqual(result['status'], 'uncertain')
        self.assertTrue(result['execution']['uncertain'])
        self.assertEqual(result['transport'], 'gateway')
        self.assertEqual(result['compilation'], json.loads((self.run_dir / 'compilation.json').read_text()))
        self.javac.assert_called_once()
        self.popen.assert_not_called()

    def test_dispatch_error_is_not_rewritten_as_rejected_or_retried(self):
        interruption = OSError('transport interrupted')

        def interrupt(directory, request, timeout):
            (directory / 'result.json').write_text('partial evidence')
            raise interruption

        dispatch = Mock(side_effect=interrupt)
        with self.assertRaises(OSError) as raised:
            self.execute(dispatch)
        self.assertIs(raised.exception, interruption)
        self.assertEqual((self.run_dir / 'result.json').read_text(), 'partial evidence')
        dispatch.assert_called_once()
        self.popen.assert_not_called()

    def assert_rejected(self):
        dispatch = Mock()
        data = self.execute(dispatch)
        self.assertEqual(data['status'], 'rejected')
        self.assertEqual(data, mx.final_receipt(self.run_dir / 'result.json'))
        self.assertEqual(data['execution']['steps'][0]['status'], 'not_started')
        self.assertEqual(data['execution']['fingerprint'], self.request['fingerprint'])
        dispatch.assert_not_called()
        self.popen.assert_not_called()
        return data['execution']

    def test_unsupported_gateway_inputs_are_never_compiled(self):
        for field, value in [('working_directory', str(self.session)), ('source_bundle', {})]:
            with self.subTest(field=field):
                self.run_dir = self.session / 'requests' / ('macro-' + field)
                self.request = prepare(field, self.steps, engine='java_gateway')
                self.request[field] = value
                self.assertIn(field, self.assert_rejected()['reason'])
        self.javac.assert_not_called()

    def test_python_rejection_has_no_java_initialization(self):
        self.request = prepare('change', self.steps, engine='python_gateway')
        self.assertNotIn('initialization', self.assert_rejected())
        self.javac.assert_not_called()

    def test_compiler_timeout_rejected(self):
        self.javac.side_effect = subprocess.TimeoutExpired('javac', 90)
        self.assert_rejected()
        self.javac.assert_called_once()

    def test_missing_artifacts_rejected(self):
        self.javac.side_effect = None
        self.javac.return_value = subprocess.CompletedProcess([], 0, '', '')
        self.assertIn('absent', self.assert_rejected()['reason'])

    def test_missing_installation_jdk_never_defers_to_star(self):
        self.installation.return_value = None
        self.assertIn('JDK', self.assert_rejected()['reason'])
        self.javac.assert_not_called()

    def test_publication_failure_does_not_reserve_id(self):
        with self.assertRaises(OSError):
            mx.publish_request(self.run_dir, self.request, prepare=Mock(side_effect=OSError('disk full')))
        self.assertFalse(self.run_dir.exists())
        mx.publish_request(self.run_dir, self.request)
        self.assertEqual(json.loads((self.run_dir / 'macro-request.json').read_text()), self.request)

    def test_batch_still_uses_request_cwd_and_can_defer_to_star(self):
        self.installation.return_value = None
        self.popen.side_effect = OSError('client absent')
        request = prepare('change', self.steps)
        launcher = mx.render_launch(request, self.run_dir)[1]
        self.assertIn('false ? runtime : null', launcher)
        data = mx.execute(self.state, self.run_dir, request, 120, None)
        self.assertEqual(data['status'], 'rejected')
        self.assertNotIn('session_token', data['execution'])
        self.assertEqual(self.popen.call_args.kwargs['cwd'], self.run_dir)
        self.assertIn(str(self.run_dir / 'StarBridgeProgram.java'), self.popen.call_args.args[0])


@unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'A JDK is needed to execute the generated program')
class JavaReceiptBudgetTests(unittest.TestCase):
    def test_generated_program_stops_before_later_writes(self):
        # 只替代 STAR 的会话接口，真实编译并运行各请求的包装器。16 KiB 足以检验多字节、
        # 累计结果和异常分支，不在测试中构造生产上限大小的对象。
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        state = dict(simulation_key='sim', session_token='token', star_version=dict(release='2612', build='test'))
        (root / 'session.json').write_text(json.dumps(state))
        (root / 'NeoScriptFile.java').write_text('package star.base.neo; public class NeoScriptFile {}')
        (root / 'Simulation.java').write_text('''package star.common;
            public class Simulation {
                public String getSessionPath() {return null;}
                public boolean isModified() {return false;}
                public String getObjectKeyAsString() {return "sim";}
                public String getCurrentVersion() {return "2612";}
                public String getReleaseNumber() {return "test";}
            }''')
        (root / 'StarMacro.java').write_text('''package star.common;
            public abstract class StarMacro {
                public abstract void execute();
                public Simulation getActiveSimulation() {return new Simulation();}
                public void setActiveSimulation(Simulation sim) {}
                public String resolvePath(String path) {return path;}
                protected String resolveDataPath(String path) {return path;}
                protected String resolveWorkPath() {return null;}
                public void savePath(star.base.neo.NeoScriptFile file) {}
            }''')
        limit = 16 * 1024
        large = 'result.put("v", "桥".repeat(6000));'
        medium = 'result.put("v", "桥".repeat(3000));'
        fail = large + 'throw new RuntimeException("x".repeat(20000), new Exception("y".repeat(20000)));'
        cases = {'readOnly': [('read', large)], 'write': [('mutate', large)],
                 'cumulative': [('read', medium), ('mutate', medium)], 'thrown': [('read', fail)],
                 'batch': [('read', large)]}
        calls, results = [], {}
        for name, operations in cases.items():
            if name != 'batch':
                operations.append(('mutate', 'System.setProperty("later.step", "executed");'))
            steps = [dict(id='s' + str(i), effect=effect, scope='sim', code=code)
                     for i, (effect, code) in enumerate(operations)]
            request = prepare(name, steps, engine='java_batch' if name == 'batch' else 'java_gateway')
            directory = root / 'requests' / ('macro-' + name)
            mx.publish_request(directory, request)
            results[name] = directory / 'result.json'
            with patch.object(execution_receipt, 'MAX_PARSE_BYTES', limit):
                source = mx.render(state, request, results[name])
            (directory / 'StarBridgeProgram.java').write_text('package ' + name + ';\n' + source)
            calls.append(f'new {name}.StarBridgeProgram().execute();')
        (root / 'Run.java').write_text('class Run { public static void main(String[] args) {\n' + '\n'.join(calls)
                + '\nif (System.getProperty("later.step") != null) throw new AssertionError(); }}')
        subprocess.run(['javac', '-proc:none', '-encoding', 'UTF-8', '-cp', '.', '-d', '.',
                        *map(str, root.rglob('*.java'))], cwd=root, check=True, timeout=30)
        subprocess.run(['java', '-cp', '.', 'Run'], cwd=root, check=True, timeout=30)
        for name in cases:
            with self.subTest(name=name):
                execution = mx.final_receipt(results[name])['execution']
                if name == 'batch':
                    self.assertGreater(results[name].stat().st_size, limit)
                    self.assertEqual(execution['status'], 'completed')
                    continue
                self.assertLessEqual(results[name].stat().st_size, limit)
                self.assertEqual(execution['uncertain'], name in ('write', 'cumulative'))
                failed, later = execution['steps'][-2:]
                self.assertEqual(later['status'], 'not_started')
                self.assertEqual(failed['status'], 'uncertain' if execution['uncertain'] else 'failed')
                self.assertNotIn('result', failed)
                self.assertIn('budget', failed['serialization_error']['message'])
                if name == 'cumulative':
                    self.assertEqual(execution['status'], 'partial')
                    self.assertEqual(execution['steps'][0]['result'], {'v': '桥' * 3000})
                if name == 'thrown':
                    self.assertTrue(failed['error']['message'].endswith('...'))
                    self.assertTrue(failed['error']['cause']['message'].endswith('...'))


class JavaLoaderTests(unittest.TestCase):
    def setUp(self):
        self.request = prepare('load', [dict(id='read', scope='sim', effect='read', code='return;')],
                               engine='java_gateway')
        self.name = mx.launch_class(self.request)
        self.gateway = Mock()
        self.java = self.gateway.jvm.java
        self.gateway.macro._gateway().new_array.side_effect = lambda kind, length: [None] * length
        self.java.nio.file.Files.isSameFile.side_effect = lambda left, right: left == right
        self.java.io.File.side_effect = lambda path: Mock(toPath=lambda: path, toURI=lambda: Mock(toURL=lambda: path))
        self.gateway.jvm.star.base.neo.NeoScriptFile.side_effect = lambda file: file.toPath()

    def loader(self, directory):
        loader = Mock()
        loader.equals.side_effect = lambda other: other is loader
        entry, nested = Mock(), Mock()
        for cls in (entry, nested):
            cls.getClassLoader.return_value = loader
            location = cls.getProtectionDomain().getCodeSource().getLocation()
            location.getProtocol.return_value = 'file'
            location.toURI.return_value = str(directory / 'classes')
        loader.loadClass.side_effect = {self.name: entry, self.name + '$RequestClassLoader': nested}.__getitem__
        return loader, entry, nested

    def test_per_request_parent_paths_and_single_invocation(self):
        directories = [Path('/one'), Path('/two')]
        loaders = [self.loader(directory) for directory in directories]
        self.java.net.URLClassLoader.side_effect = [loader for loader, _, _ in loaders]
        parent = self.gateway.macro.getJavaClass.return_value.getClassLoader.return_value
        for directory, (loader, entry, _) in zip(directories, loaders):
            gateway_java.execute(self.gateway, {}, directory, self.request)
            self.java.net.URLClassLoader.assert_called_with([str(directory / 'classes')], parent)
            self.gateway.macro.getJavaClass.assert_called_with('star.common.StarMacro')
            self.assertEqual(entry.newInstance.return_value.method_calls, [
                call.setActiveSimulation(self.gateway.sim), call.savePath(str(directory / (self.name + '.java'))),
                call.execute()])
            loader.close.assert_called_once()

    def test_foreign_class_or_inherited_helper_rejected_before_construction(self):
        for inherited in (True, False):
            with self.subTest(inherited=inherited):
                loader, entry, nested = self.loader(Path('/request'))
                if inherited:
                    nested.getClassLoader.return_value = Mock()
                else:
                    entry.getProtectionDomain().getCodeSource().getLocation().toURI.return_value = '/stale/classes'
                self.java.net.URLClassLoader.return_value = loader
                with self.assertRaisesRegex(RuntimeError, 'this request compilation'):
                    gateway_java.execute(self.gateway, {}, Path('/request'), self.request)
                entry.newInstance.assert_not_called()
                loader.close.assert_called_once()

    def test_close_failure_does_not_mask_dispatch_failure(self):
        loader, entry, _ = self.loader(Path('/request'))
        self.java.net.URLClassLoader.return_value = loader
        interruption = ConnectionError('disconnected')
        launcher = entry.newInstance.return_value
        launcher.execute.side_effect = interruption
        loader.close.side_effect = OSError('unavailable')
        with self.assertRaises(ConnectionError) as raised:
            gateway_java.execute(self.gateway, {}, Path('/request'), self.request)
        self.assertIs(raised.exception, interruption)
        launcher.execute.assert_called_once()
        loader.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
