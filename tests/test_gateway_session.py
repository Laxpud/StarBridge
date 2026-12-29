"""跨进程运行真实会话锁、Worker、Python 步骤、持久凭据和恢复链；只替换 STAR 连接。"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(SRC))
from starbridge.bridge.runner import gateway_transport, session_bridge as sessions
from starbridge.core.service import Service


# 用同一 Python 启动入口模拟安装启动器；不注入产品测试开关，不接入已有 STAR。
FAKE = '''
import os, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[2])
from starbridge.bridge.runner import gateway_worker as worker

class Gateway:
    interrupted = False
    jvm = macro = None
    def __init__(self, state, directory, timeout):
        self.process = SimpleNamespace(pid=os.getpid())
        self.registration = dict(client=worker.sessions.process_identity(os.getpid()),
                                 processes=[], private='.gateway-exampl01')
        (directory / self.registration['private']).mkdir()
        self.sim = self
        self.initial_observation = self.verify(state)
    def verify(self, state):
        if state['simulation_key'] != self.getObjectKeyAsString():
            raise ValueError('Unexpected simulation')
        return dict(session_path=None, modified=False, simulation_key='test')
    def getObjectKeyAsString(self): return 'test'
    def isModified(self): return False
    def getSessionPath(self): return None
    def close(self): pass

worker.Gateway = Gateway
worker.serve(Path(sys.argv[-2]), int(sys.argv[-1]))
'''


def step(code, effect='read'):
    return [{'id': 'one', 'effect': effect, 'scope': 'isolated session fixture', 'code': code}]


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux session runner')
class GatewaySessionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, STARBRIDGE_HOME=str(self.root)))
        self.directory = self.root / 'sessions' / ('a' * 32)
        self.directory.mkdir(parents=True)
        self.session = self.directory.name
        self.state = self.directory / 'session.json'
        self.work = self.directory / 'gateway-work'
        interpreter = self.root / 'ccmpython3'
        interpreter.write_text('#!' + sys.executable + '\n' + FAKE)
        interpreter.chmod(0o700)
        sessions.write_json(self.state, dict(session_id=self.session, state='ready', ownership='external',
            process=sessions.process_identity(os.getpid()), star=str(self.root / 'starccm+'),
            star_version={'release': '2612', 'build': '21.06.007'}, host='localhost', port=47001,
            session_token='test-session', simulation_key='test', current_file=None, modified=False))
        self.service = Service()
        self.addCleanup(self.close)

    def close(self):
        if json.loads(self.state.read_text())['state'] != 'disconnected':
            self.service.close_session(self.session)

    def execute(self, rid, code, effect='read', **kwargs):
        return self.service.execute_macro(self.session, rid, step(code, effect), engine='python_gateway', **kwargs)

    def test_reuse_replay_and_explicit_disconnect(self):
        code = "import os; result['pid'] = os.getpid()"
        first = self.execute('first', code)
        worker = json.loads(self.state.read_text())['gateway_worker']
        self.assertEqual(first['execution']['steps'][0]['result']['pid'], worker['pid'])
        second = self.execute('second', code)
        self.assertEqual(first['execution']['steps'], second['execution']['steps'])
        self.assertNotIn('macro-first', json.loads(self.state.read_text())['execution_activity'])
        replay = self.execute('first', code)
        self.assertTrue(replay['replayed'])
        self.assertEqual(replay['request_activity']['state'], 'stopped')
        with self.assertRaisesRegex(ValueError, 'already used'):
            self.execute('first', 'pass')
        self.close()
        self.assertIsNone(sessions.process_identity(worker['pid']))

    def test_reject_before_dispatch(self):
        self.execute('warmup', 'pass')
        worker = json.loads(self.state.read_text())['gateway_worker']
        bad = self.execute('syntax', 'if x', 'mutate')
        self.assertEqual(bad['execution']['status'], 'rejected')
        self.assertEqual(bad['request_activity']['state'], 'not_started')
        self.assertTrue(self.execute('syntax', 'if x', 'mutate')['replayed'])
        self.assertEqual(self.execute('ok', 'pass')['execution']['status'], 'completed')
        self.assertEqual(worker, json.loads(self.state.read_text())['gateway_worker'])

    def test_lock_not_inherited_by_external_executables(self):
        data = self.execute('lock', '''from pathlib import Path
import os
lock = Path('../session.lock').resolve()
result['inheritable'] = [os.get_inheritable(int(fd.name)) for fd in Path('/proc/self/fd').iterdir() if fd.resolve() == lock]
''')
        self.assertEqual(data['execution']['steps'][0]['result']['inheritable'], [False])

    def test_identity_change_rejects_and_retires(self):
        self.execute('warmup', 'pass')
        state = json.loads(self.state.read_text())
        state['simulation_key'] = 'different'
        sessions.write_json(self.state, state)
        result = self.execute('identity', "open('should-not-run', 'w')", 'mutate')
        self.assertEqual(result['execution']['status'], 'rejected')
        self.assertFalse((self.work / 'should-not-run').exists())
        self.assertNotIn('gateway_worker', json.loads(self.state.read_text()))

    def test_older_release_never_starts_a_gateway(self):
        state = json.loads(self.state.read_text())
        state['star_version'] = {'release': '2602', 'build': '21.02.007'}
        sessions.write_json(self.state, state)
        with self.assertRaisesRegex(ValueError, '2612'):
            self.execute('wrong', 'pass', 'mutate')
        self.assertFalse(self.work.exists())
        self.assertEqual(self.service.session_status(self.session)['state'], 'ready')

    def test_process_identity_tolerates_non_utf8_process_names(self):
        expected = sessions.process_identity(os.getpid())
        suffix = Path('/proc/self/stat').read_bytes().rsplit(b')', 1)[1]
        with patch.object(Path, 'read_bytes', return_value=b'1 (truncated )\xe4)' + suffix):
            self.assertEqual(sessions.process_identity(os.getpid()), expected)

    def test_idle_shutdown_cannot_accept_new_work_into_a_dead_queue(self):
        self.execute('warmup', 'pass')
        old = json.loads(self.state.read_text())['gateway_worker']
        # 旧监听器接入后立即退出，没有接收准备帧；仅在这个阶段允许等其退出再新建。
        with patch.object(gateway_transport.socket.socket, 'recv', autospec=True,
                          side_effect=[b'']) as recv, self.assertRaises(ConnectionRefusedError):
            gateway_transport._connect(self.directory, old, 1)
        recv.assert_called_once()
        observed = self.execute('read-after-idle', 'import os; result["pid"] = os.getpid()')
        self.assertNotEqual(observed['execution']['steps'][0]['result']['pid'], old['pid'])

    def test_close_error_cannot_replace_an_uncertain_write_receipt(self):
        connect = gateway_transport._open

        @contextmanager
        def fail_close(*args):
            with connect(*args) as channel:
                yield channel
            raise OSError('control socket close failed')

        with patch.object(gateway_transport, '_open', fail_close):
            result = self.execute('broken', "raise RuntimeError('write interrupted')", 'mutate')
        self.assertEqual(result['execution']['status'], 'uncertain')
        self.assertEqual(result['uncertain_request'], 'macro-broken')
        self.assertEqual(result['execution']['steps'][0]['error']['message'], 'write interrupted')
        with self.assertRaises(sessions.OperationUncertain):
            self.execute('blocked', 'pass', 'mutate')

    def test_abrupt_worker_exit_blocks_writes_without_replaying(self):
        code = "import os; open('side-effect', 'a').write('1'); os._exit(71)"
        with self.assertRaises(sessions.OperationUncertain):
            self.execute('lost', code, 'mutate')
        replay = self.execute('lost', code, 'mutate')
        self.assertTrue(replay['replayed'])
        self.assertTrue(replay['execution']['uncertain'])
        with self.assertRaises(sessions.OperationUncertain):
            self.execute('next', 'pass', 'mutate')
        with self.assertRaises(sessions.OperationUncertain):
            self.service.save_session(self.session)
        observed = self.execute('observe', "result['value']=open('side-effect').read()")
        self.assertEqual(observed['execution']['steps'][0]['result']['value'], '1')
        self.assertEqual(observed['uncertain_request'], 'macro-lost')
        evidence = self.service.get_execution(self.session, 'lost')
        self.assertTrue(evidence['review']['can_accept'])
        self.service.reconcile_execution(self.session, 'lost', evidence['review']['token'], {
            'observations': 'Observed one write after client exit', 'accepted_scope': 'file',
            'remaining_scope': 'none', 'evidence': [{'source': 'observe', 'description': 'one byte'}]})
        self.assertEqual(self.execute('next', 'pass', 'mutate')['execution']['status'], 'completed')

    def test_timeout_retires_worker_and_preserves_unknown(self):
        self.execute('first', 'pass')
        with self.assertRaises(sessions.OperationUncertain):
            self.execute('slow', 'import time; time.sleep(30)', 'mutate', timeout=0.4)
        state = self.service.session_status(self.session)
        self.assertEqual(state['uncertain_request'], 'macro-slow')
        self.assertNotIn('gateway_worker', json.loads(self.state.read_text()))
        self.assertFalse(list(self.directory.glob('.gateway-*')))

    def test_changed_evidence_after_reconciliation_can_be_reviewed_again(self):
        result = self.execute('bad', "raise ValueError('after write')", 'mutate')
        self.service.reconcile_execution(self.session, 'bad', result['review']['token'], {
            'observations': 'observed', 'accepted_scope': 'case', 'remaining_scope': 'none',
            'evidence': [{'source': 'check', 'description': 'verified'}]})
        self.execute('read', 'pass')
        Path(result['receipt']).write_text('{')
        updated = self.service.get_execution(self.session, 'bad')
        self.assertEqual(updated['uncertain_request'], 'macro-bad')
        self.assertTrue(updated['review']['can_accept'])
        self.assertNotEqual(updated['review']['token'], result['review']['token'])

    def test_worker_keeps_flock_after_controller_death(self):
        # 先确认业务已进入，再杀控制端。若锁未传递，另一调用会误判旧请求已结束。
        code = ("from pathlib import Path\nimport time\nPath('entered').touch()\n"
                "while not Path('continue').exists(): time.sleep(.02)\nresult['finished']=True")
        command = (f'import sys; sys.path.insert(0, {str(SRC)!r}); from starbridge.core.service import Service; '
                   f'Service().execute_macro({self.session!r}, "held", {step(code, "mutate")!r}, '
                   'engine="python_gateway", timeout=10)')
        with subprocess.Popen([sys.executable, '-c', command], cwd=self.root) as controller:
            try:
                deadline = time.monotonic() + 5
                while not (self.work / 'entered').exists():
                    self.assertIsNone(controller.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                controller.kill()
                controller.wait(timeout=3)
                with self.assertRaises(sessions.OperationBusy):
                    self.execute('conflict', 'pass', 'mutate')
            finally:
                self.work.mkdir(exist_ok=True)
                (self.work / 'continue').touch()
        deadline = time.monotonic() + 5
        while self.service.session_status(self.session)['state'] == 'running':
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)
        data = self.service.get_execution(self.session, 'held')
        self.assertEqual(data['execution']['status'], 'completed')
        self.assertEqual(data['session_state']['state'], 'ready')

    def test_idle_timeout_defaults_env_session_override_and_validation(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(gateway_transport.GUI_IDLE_ENV, None)
            os.environ.pop(gateway_transport.OWNED_IDLE_ENV, None)
            self.assertEqual(gateway_transport.resolve_gateway_idle_seconds({'ownership': 'external'}), 5.0)
            self.assertEqual(gateway_transport.resolve_gateway_idle_seconds({'ownership': 'owned'}), 300.0)
        with patch.dict(os.environ, {gateway_transport.GUI_IDLE_ENV: '2.5',
                                     gateway_transport.OWNED_IDLE_ENV: '45'}):
            self.assertEqual(gateway_transport.resolve_gateway_idle_seconds({'ownership': 'external'}), 2.5)
            self.assertEqual(gateway_transport.resolve_gateway_idle_seconds({'ownership': 'owned'}), 45.0)
            self.assertEqual(
                gateway_transport.resolve_gateway_idle_seconds({'ownership': 'external', 'gateway_idle_seconds': 1.25}),
                1.25)
        for bad in (0, -1, float('nan'), float('inf'), -float('inf'), True, False, '5'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gateway_transport.validate_gateway_idle_seconds(bad)
        for bad_env in ('0', '-2', 'nan', 'inf', 'abc'):
            with (self.subTest(bad_env=bad_env),
                  patch.dict(os.environ, {gateway_transport.GUI_IDLE_ENV: bad_env}),
                  self.assertRaises(ValueError)):
                gateway_transport.resolve_gateway_idle_seconds({'ownership': 'external'})

    def test_short_session_idle_timeout_auto_releases_worker(self):
        state = json.loads(self.state.read_text())
        state['gateway_idle_seconds'] = 0.25
        sessions.write_json(self.state, state)
        self.execute('quick', 'result["ok"] = True')
        worker = json.loads(self.state.read_text())['gateway_worker']
        deadline = time.monotonic() + 3.0
        while sessions.process_identity(worker['pid']) == worker:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        # 会话仍保持 ready，下次请求按需拉起新 worker。
        self.assertEqual(self.service.session_status(self.session)['state'], 'ready')
        again = self.execute('after-idle', 'import os; result["pid"] = os.getpid()')
        self.assertNotEqual(again['execution']['steps'][0]['result']['pid'], worker['pid'])

    def test_release_session_gateway_is_explicit_idempotent_and_preserves_session(self):
        # 尚未启动网关时调用应幂等返回 was_running=False。
        idle_release = sessions.release_session_gateway(self.session)
        self.assertTrue(idle_release['released'])
        self.assertFalse(idle_release['was_running'])
        self.assertFalse(idle_release['gateway_active'])
        self.assertEqual(idle_release['session_id'], self.session)
        self.assertGreaterEqual(idle_release['elapsed_ms'], 0.0)
        self.assertEqual(idle_release['session_state']['state'], 'ready')

        # 启动常驻网关后显式释放，worker 退出但会话保持 ready，可立即重新拉起。
        first = self.execute('warm', 'import os; result["pid"] = os.getpid()')
        worker = json.loads(self.state.read_text())['gateway_worker']
        released = sessions.release_session_gateway(self.session)
        self.assertTrue(released['released'])
        self.assertTrue(released['was_running'])
        self.assertFalse(released['gateway_active'])
        self.assertIsNone(sessions.process_identity(worker['pid']))
        self.assertNotIn('gateway_worker', json.loads(self.state.read_text()))
        self.assertEqual(released['session_state']['state'], 'ready')

        # 再次调用仍幂等；后续宏调用按需重建新 worker。
        repeat = sessions.release_session_gateway(self.session)
        self.assertFalse(repeat['was_running'])
        second = self.execute('reborn', 'import os; result["pid"] = os.getpid()')
        self.assertNotEqual(second['execution']['steps'][0]['result']['pid'],
                            first['execution']['steps'][0]['result']['pid'])

    def test_release_session_gateway_blocks_during_active_execution_and_on_closed_session(self):
        code = ("from pathlib import Path\nimport time\nPath('entered').touch()\n"
                "while not Path('continue').exists(): time.sleep(.02)\nresult['ok']=True")
        command = (f'import sys; sys.path.insert(0, {str(SRC)!r}); from starbridge.core.service import Service; '
                   f'Service().execute_macro({self.session!r}, "busy-release", {step(code)!r}, '
                   'engine="python_gateway", timeout=10)')
        with subprocess.Popen([sys.executable, '-c', command], cwd=self.root) as controller:
            try:
                deadline = time.monotonic() + 5
                while not (self.work / 'entered').exists():
                    self.assertIsNone(controller.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                with self.assertRaises(sessions.OperationBusy):
                    sessions.release_session_gateway(self.session)
            finally:
                (self.work / 'continue').touch()
        self.assertEqual(self.service.get_execution(self.session, 'busy-release')['execution']['status'], 'completed')
        self.close()
        with self.assertRaisesRegex(ValueError, 'Session is closed'):
            sessions.release_session_gateway(self.session)
