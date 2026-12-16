"""从公开入口检查启动器版本与端口参数；不运行 STAR、不探测开发机上的会话。"""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from starbridge.bridge.runner import lifecycle_execution, server_discovery, session_bridge
from starbridge.core.service import Service


class ServerLaunchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, STARBRIDGE_HOME=str(self.root / 'runtime')))
        # 故意用与实际版本无关的调用别名，确保既不按路径猜版本，也不改用链接目标启动。
        launcher = self.root / 'launcher'
        launcher.touch(mode=0o700)
        alias = self.root / 'selected'
        alias.symlink_to(launcher)
        self.star = str(alias)
        self.version = self.enterContext(patch.object(subprocess, 'run'))
        self.launch = self.enterContext(patch.object(subprocess, 'Popen', side_effect=OSError('launch intercepted')))
        self.prepare = self.enterContext(patch.object(lifecycle_execution, 'prepare', return_value={}))
        self.enterContext(patch.object(session_bridge, 'local_servers', return_value=[]))
        probe = self.enterContext(patch.object(session_bridge.socket, 'socket'))
        probe.return_value.__enter__.return_value.getsockname.return_value = ('0.0.0.0', 49001)

    def test_create_and_load_use_detected_release(self):
        source = self.root / 'test case.sim'
        source.touch()
        for release, build, flag in [('2612', '21.06.007', '-assignport'),
                                     ('2602', '21.02.007', '-port'),
                                     ('2510', '20.06.007', '-port')]:
            self.version.return_value = subprocess.CompletedProcess(
                [], 0, f'STAR-CCM+ {release} Build {build} (linux)', '')
            for create in (True, False):
                with self.subTest(release=release, create=create):
                    self.launch.reset_mock()
                    with self.assertRaisesRegex(OSError, 'launch intercepted'):
                        Service().open_session(star=self.star, port=49001, project_dir=str(self.root),
                                               create=create, input=None if create else str(source))
                    self.assertEqual(self.version.call_args.args[0], [self.star, '-version'])
                    self.assertEqual(self.prepare.call_args.args[:2],
                                     (self.star, {'release': release, 'build': build}))
                    self.launch.assert_called_once()
                    self.assertEqual(self.launch.call_args.args[0], [
                        self.star, '-server', '-np', '1', '-noretry', '-loc', flag, '49001', '-portrange', '1',
                    ] + (['-new'] if create else ['-load', str(source)]))

    def test_mismatched_expectation_does_not_switch_installations(self):
        self.version.return_value = subprocess.CompletedProcess([], 0, 'STAR-CCM+ 2602 Build 21.02.007', '')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            Service().open_session(star=self.star, release='2612', create=True, project_dir=str(self.root))
        self.version.assert_called_once()
        self.prepare.assert_not_called()
        self.launch.assert_not_called()

    def test_2612_lifecycle_client_keeps_host_and_port(self):
        state = {'star': self.star, 'host': 'localhost', 'port': 49001,
                 'star_version': {'release': '2612', 'build': '21.06.007'}}
        self.launch.side_effect = None
        with (patch.object(lifecycle_execution, '_selected_installation'),
              patch.object(lifecycle_execution, 'compile_program', return_value={'status': 'compiled'}),
              patch.object(lifecycle_execution, '_receipt', return_value={'status': 'ok', 'after': {}})):
            lifecycle_execution.execute(state, self.root / 'requests' / 'info', 'session-info', 30)
        self.launch.assert_called_once()
        command = self.launch.call_args.args[0]
        index = command.index('-host')
        self.assertEqual(command[index:index + 4], ['-host', 'localhost', '-port', '49001'])
        self.assertNotIn('-assignport', command)

    def test_rank_discovery_keeps_single_port_declaration(self):
        (self.root / 'cmdline').write_bytes(b'\0'.join([b'rank', b'-port', b'49001', b'-portrange', b'1', b'']))
        evidence = server_discovery._declaration(self.root)
        self.assertEqual((evidence['status'], evidence['port']), ('single_port', 49001))


if __name__ == '__main__':
    unittest.main()
