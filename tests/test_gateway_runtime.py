"""用本地假启动器检查客户端所有权与回收；随附 Python 可额外验证真实 Py4J 帧。"""

import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from starbridge.bridge.runner import gateway_runtime as runtime


class GatewayRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.work = self.root / 'gateway-work'
        self.work.mkdir()
        self.star = self.root / 'launcher'
        self.state = dict(host='localhost', star=str(self.star), port=48624,
                          process=runtime.process_identity(os.getpid()), current_file=None,
                          simulation_key='example', star_version={'release': '2612', 'build': '21.06.007'})

    def launcher(self, body):
        self.star.write_text(f'#!{sys.executable}\nimport os, sys, time\nfrom pathlib import Path\n' + body)
        self.star.chmod(0o700)

    def test_private_handshake_current_identity_and_repeated_close(self):
        self.launcher('''
assert 'STAR_AUTH_FILE' not in os.environ and 'STAR_JAVA_PORT' not in os.environ
private = Path(sys.argv[3])
assert private.stat().st_mode & 0o777 == 0o700
assert Path.cwd().name == 'gateway-work'
path = private / 'var/py4j/test file'
path.parent.mkdir(parents=True)
path.write_text('{"port": 4343, "token": "example-only"}')
print('ordinary client log')
print('py4j::start', 4343, path, flush=True)
time.sleep(15)
''')
        macro, client = Mock(), Mock(is_connected=True)
        sim = macro.getActiveSimulation.return_value
        sim.getCurrentVersion.return_value = '2612'
        sim.getReleaseNumber.return_value = '21.06.007'
        sim.getObjectKeyAsString.return_value = 'example'
        sim.getServerPort.return_value = 48624
        sim.getSessionPath.return_value = ''
        sim.isModified.return_value = False
        with (patch.dict(os.environ, STAR_AUTH_FILE='/unused', STAR_JAVA_PORT='4321'),
              patch.object(runtime, '_connect', return_value=(macro, client)) as connect):
            gateway = runtime.Gateway(self.state, self.root, 3)
        self.addCleanup(gateway.close)
        process = gateway.process
        client.close.side_effect = process.terminate
        self.assertIsInstance(process, subprocess.Popen)
        self.assertEqual(os.getpgid(process.pid), os.getpgrp())
        with patch.object(runtime, 'descendants', side_effect=AssertionError('Unexpected rescan')):
            registration = gateway.registration
        self.assertEqual(registration['client'], runtime.process_identity(process.pid))
        self.assertIn(registration['client'], registration['processes'])
        self.assertTrue(registration['private'].startswith('.gateway-'))
        self.assertEqual(self.root / registration['private'], Path(process.args[3]))
        self.assertEqual(process.args[1:3], ['-noretry', '-nbuserdir'])
        self.assertEqual(process.args[4:], ['-host', 'localhost', '-port', '48624', '-batch',
                                           'pygateway', '-pygatewayport', '0', '-noexit'])
        self.assertEqual(connect.call_args.args[:2], (4343, 'example-only'))
        self.assertFalse(list(self.root.glob('.gateway-*/var/py4j/*')))
        self.assertEqual(gateway.verify(self.state), dict(session_path='', modified=False,
                         simulation_key='example', star_version=self.state['star_version']))
        for field, value in [('port', 1234), ('simulation_key', 'other'), ('current_file', 'relative.sim'),
                             ('star_version', {'release': '2612', 'build': 'other'}),
                             ('star_version', {'release': '2602', 'build': '21.06.007'})]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                gateway.verify({**self.state, field: value})
        saved = self.work / 'save as.sim'
        saved.touch()
        alias = self.work / 'alias.sim'
        alias.symlink_to(saved)
        sim.getSessionPath.return_value = str(saved)
        sim.isModified.return_value = True
        with self.assertRaises(ValueError):
            gateway.verify(self.state)
        current = dict(self.state, current_file=str(alias))
        self.assertTrue(gateway.verify(current)['modified'])
        gateway.close()
        gateway.close()
        self.assertTrue(gateway.interrupted)
        self.assertIsNotNone(process.returncode)
        self.assertTrue(saved.exists())
        self.assertFalse(list(self.root.glob('.gateway-*')))

    def test_untrusted_or_mismatched_credentials_are_not_used(self):
        private = self.root / 'var/py4j'
        private.mkdir(parents=True)
        for path in (self.work / 'external', private / 'mismatched'):
            with self.subTest(name=path.name):
                path.write_text(json.dumps(dict(port=4333 if path.parent == private else 4343, token='dummy')))
                with self.assertRaisesRegex(RuntimeError, '^Invalid private STAR gateway handshake$'):
                    runtime._credentials(f'py4j::start 4343 {path}\n'.encode(), self.root)
                self.assertTrue(path.is_file())

    def test_timeout_and_early_launcher_exit_release_own_children_only(self):
        for action, error in [('time.sleep(10)', TimeoutError), ('sys.exit(1)', RuntimeError)]:
            with self.subTest(action=action):
                self.launcher('import subprocess\n'
                              'child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])\n'
                              'Path("child").write_text(str(child.pid))\n' + action)
                with patch.object(runtime, '_connect') as connect, self.assertRaises(error):
                    runtime.Gateway(self.state, self.root, 0.6 if error is TimeoutError else 3)
                connect.assert_not_called()
                self.assertIsNone(runtime.process_identity(int((self.work / 'child').read_text())))
                self.assertFalse(list(self.root.glob('.gateway-*')))

    @unittest.skipUnless(importlib.util.find_spec('starmacro'), 'Requires STAR ccmpython3')
    def test_real_py4j_business_error_then_lost_reply_is_not_replayed(self):
        from py4j.protocol import Py4JError

        # 经真实认证路径后，Java 错误不影响完整数值的回读；遇到 EOF 后则禁止再连接重发。
        left, right = socket.socketpair()
        self.addCleanup(right.close)
        self.addCleanup(left.close)
        right.sendall(b'!yv\n!xsJava error\n!yi123\n')
        right.shutdown(socket.SHUT_WR)
        right.settimeout(1)
        macro, client = runtime._connect(4343, 'example-only', time.monotonic() + 1)
        sim = macro.getActiveSimulation()
        connected = Mock(wraps=left, connect=Mock())
        with patch.object(socket, 'socket', return_value=connected) as opened, patch('logging.exception'):
            with self.assertRaises(Py4JError):
                sim.invalidMethod()
            self.assertTrue(client.is_connected)
            self.assertEqual(sim.value(), 123)
            for _ in range(2):
                with self.assertRaises(ConnectionError):
                    sim.example()
                self.assertFalse(client.is_connected)
        opened.assert_called_once()
        with right.makefile('rb') as received:
            self.assertEqual(received.read(), b'A\nexample-only\nc\nt\ninvalidMethod\ne\nc\nt\nvalue\ne\nc\nt\nexample\ne\n')

    @unittest.skipUnless(importlib.util.find_spec('starmacro'), 'Requires STAR ccmpython3')
    def test_real_py4j_truncated_auth_or_reply_interrupts_without_replay(self):
        # 只替换建连套接字，保留真实认证、收发、解码路径。缺换行的 !yi123 不能解码成 12。
        auth = b'A\nexample-only\n'
        for replies, expected in [(b'!yv', auth), (b'!yv\n!yi123', auth + b'c\nt\nexample\ne\n')]:
            left, right = socket.socketpair()
            with self.subTest(replies=replies), left, right:
                right.settimeout(1)
                right.sendall(replies)
                right.shutdown(socket.SHUT_WR)
                macro, client = runtime._connect(4343, 'example-only', time.monotonic() + 1)
                connected = Mock(wraps=left, connect=Mock())
                with (patch.object(socket, 'socket', return_value=connected) as opened,
                      patch('logging.exception'), patch('py4j.java_gateway.logger.exception')):
                    for _ in range(2):
                        with self.assertRaises(ConnectionError):
                            macro.getActiveSimulation().example()
                        self.assertFalse(client.is_connected)
                opened.assert_called_once()
                with right.makefile('rb') as received:
                    self.assertEqual(received.read(), expected)
