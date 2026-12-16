"""在随安装提供的 ccmpython3 内持有一个专用批处理客户端，不接管外部网关。"""

import json
import logging
import math
import os
from pathlib import Path
import queue
import re
import signal
import subprocess
import tempfile
import threading
import time

from starbridge.core.session_store import session_version
from .session_bridge import alive, descendants, process_identity


def _drain(stream, banner):
    """只交付本次子进程的握手行；持续丢弃其余输出，避免日志泄密或管道写满。"""
    try:
        while line := stream.readline(16384):
            if line.startswith(b'py4j::start'):
                banner.put(line)
                while stream.read(65536):
                    pass
                break
    except (OSError, ValueError):
        # 启动失败时管理线程也可能已经关闭了管道。
        pass
    finally:
        banner.put(None)


def _credentials(line, directory):
    """仅接受本次私有配置下与握手端口配对的凭据，不回退到环境变量或匿名连接。"""
    match = re.fullmatch(rb'py4j::start\s+(\d{1,5})\s+([^\r\n]+)\r?\n', line)
    if match:
        port = int(match[1])
        path = Path(os.fsdecode(match[2]))
        try:
            if (1 <= port <= 65535 and path.resolve(strict=True).parent == directory / 'var/py4j'
                    and not path.is_symlink() and path.is_file()):
                data = json.loads(path.read_bytes())
                token = data.get('token') if isinstance(data, dict) else None
                if isinstance(token, str) and token and data.get('port') == port:
                    path.unlink()
                    return port, token
        except (OSError, ValueError):
            pass
    raise RuntimeError('Invalid private STAR gateway handshake')


def _connect(port, token, deadline):
    """将只发送一次的 Py4J 客户端注入官方宏；系统 Python 不需要安装 STAR 包。"""
    from py4j import protocol
    from py4j.java_gateway import GatewayClient, GatewayConnection, GatewayParameters, JavaGateway
    from starmacro.starmacro import StarMacro

    class ReplyStream:
        def __init__(self, stream):
            self._readline = stream.readline
            self.read = stream.read  # 二进制内容不按行拆分。
            self.close = stream.close

        def readline(self):
            # Py4J 0.10.9.9 直接截去最后一个字节；EOF 前的半帧 !yi123 会被误读为整数 12。
            frame = self._readline()
            if not frame.endswith(b'\n'):
                raise ConnectionError('Incomplete STAR gateway response')
            return frame

    class Connection(GatewayConnection):
        def _authenticate_connection(self):
            # start() 此时刚创建 stream，认证与之后的业务应答都经过同一帧检查。
            self.stream = ReplyStream(self.stream)
            try:
                super()._authenticate_connection()
            except BaseException:
                self.close()
                raise

    class Client(GatewayClient):
        startup_deadline = deadline

        def _create_connection(self):
            # DEBUG 会打印认证帧；只在建连、认证期间屏蔽该日志器，保留原先更严格的设置。
            logger = logging.getLogger('py4j.java_gateway')
            level = logger.level
            logger.setLevel(max(logging.WARNING, logger.getEffectiveLevel()))
            try:
                connection = Connection(self.gateway_parameters, self.gateway_property)
                connection.start()
                return connection
            finally:
                logger.setLevel(level)

        def _get_connection(self):
            # 同一套接字会被复用。启动阶段按剩余预算认证并核验身份；业务总时限由监督器控制。
            timeout = 86400
            if self.startup_deadline is not None:
                timeout = self.startup_deadline - time.monotonic()
                if timeout <= 0:
                    raise TimeoutError('STAR gateway startup timed out')
            self.gateway_parameters.read_timeout = timeout
            connection = super()._get_connection()
            if connection.socket.gettimeout() != timeout:
                connection.socket.settimeout(timeout)
            return connection

        def send_command(self, command, retry=False, binary=False):
            # Py4J 的 retry=False 仍会把 EOF 等故障转为裸 ERROR。锁死客户端，防止脚本
            # 捕获异常后继续写入或误报成功；带异常对象/描述的 Java 业务错误仍按原协议处理。
            try:
                answer = super().send_command(command, retry=False, binary=binary)
                response = answer[0] if binary and isinstance(answer, tuple) else answer
                if not response or response == protocol.ERROR or protocol.is_fatal_error(response):
                    raise ConnectionError('Missing STAR gateway response')
                return answer
            except BaseException as error:
                # 发送期间的 Python 中断也可能被 Py4J 转为其他异常；没有响应就不能继续。
                self.is_connected = False
                self.close()
                if isinstance(error, (OSError, protocol.Py4JNetworkError, protocol.Py4JAuthenticationError)):
                    raise ConnectionError('STAR gateway transport interrupted') from None
                raise

    parameters = GatewayParameters(port=port, auth_token=token, auto_convert=True)
    gateway = JavaGateway(gateway_parameters=parameters)
    client = Client(gateway_parameters=parameters)
    gateway.set_gateway_client(client)
    return StarMacro(port=port, jgw=gateway, root_object=gateway.entry_point), client


def _path(value):
    if value is None or value == '':
        return None
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError('Invalid STAR simulation session path')
    return Path(value).resolve()


def _pipe_writers(stream):
    """启动器在握手前异常退出时，只认仍持有本次专用输出管道的同组子进程。"""
    pipe = os.fstat(stream.fileno())
    for path in Path('/proc').glob('[0-9]*'):
        pid = int(path.name)
        try:
            if os.getpgid(pid) == os.getpgrp():
                identity = process_identity(pid)
                if identity and os.path.samestat(pipe, (path / 'fd/1').stat()):
                    yield identity
        except OSError:
            continue


class Gateway:
    """持有同一 worker 进程组中的独立 STAR 客户端，构造成功即已核验模拟身份。"""

    def __init__(self, state, directory, timeout):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('STAR gateway startup timeout must be positive and finite')
        deadline = time.monotonic() + timeout
        port = state['port']
        if (state.get('host') != 'localhost' or type(port) is not int or not 1 <= port <= 65535
                or not alive(state)):
            raise ValueError('Invalid or inactive local STAR server')
        star = Path(state['star']).resolve(strict=True)
        self._server = dict(state.get('server_process') or state['process'])
        self.process = self._reader = self._client = None
        self._owned = []
        self._private = tempfile.TemporaryDirectory(prefix='.gateway-', dir=directory.resolve())
        try:
            work = Path(self._private.name)
            env = dict(os.environ, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8', TMPDIR=str(work))
            env.pop('STAR_AUTH_FILE', None)
            env.pop('STAR_JAVA_PORT', None)
            self.process = subprocess.Popen(
                [str(star), '-noretry', '-nbuserdir', str(work), '-host', 'localhost', '-port', str(port),
                 '-batch', 'pygateway', '-pygatewayport', '0', '-noexit'],
                cwd=directory / 'gateway-work', env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, bufsize=0)
            banner = queue.Queue()
            self._reader = threading.Thread(target=_drain, args=(self.process.stdout, banner), daemon=True)
            self._reader.start()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('STAR gateway startup timed out')
                if self.process.poll() is not None:
                    raise RuntimeError('STAR client exited before gateway handshake')
                try:
                    line = banner.get(timeout=min(remaining, 0.1))
                except queue.Empty:
                    continue
                if not line:
                    raise RuntimeError('STAR client closed output before gateway handshake')
                break
            if self.process.poll() is not None:
                raise RuntimeError('STAR client exited during gateway handshake')
            self._owned = descendants(self.process.pid)
            self.macro, self._client = _connect(*_credentials(line, work), deadline)
            self.sim = self.macro.getActiveSimulation()
            self.jvm = self.macro.jvm()
            self.initial_observation = self.verify(state)
            self._client.startup_deadline = None
        except BaseException:
            self.close()
            raise

    @property
    def registration(self):
        """向监督端交付握手时记录的客户端进程树和私有目录名，不传递认证内容。"""
        return dict(client=process_identity(self.process.pid), processes=self._owned,
                    private=Path(self._private.name).name)

    @property
    def interrupted(self):
        """传输中断或子进程退出后不可复用，即使业务代码自行捕获了异常。"""
        return not self._client.is_connected or self.process.poll() is not None

    def verify(self, state):
        """从当前模拟回读最小身份；按本次会话状态核验，允许已登记的另存路径。"""
        if self.interrupted:
            raise ConnectionError('STAR gateway transport interrupted')
        if ((state.get('server_process') or state.get('process')) != self._server or not alive(state)
                or state.get('host') != 'localhost'):
            raise ValueError('STAR server identity changed')
        sim = self.sim
        version = {'release': sim.getCurrentVersion(), 'build': sim.getReleaseNumber()}
        if version != session_version(state):
            raise ValueError('STAR server version differs from the selected installation')
        if type(state.get('port')) is not int or sim.getServerPort() != state['port']:
            raise ValueError('STAR server port changed')
        key = sim.getObjectKeyAsString()
        if not isinstance(key, str) or not key or key != state.get('simulation_key'):
            raise ValueError('STAR simulation was replaced')
        path = sim.getSessionPath()
        if 'current_file' not in state or _path(path) != _path(state['current_file']):
            raise ValueError('Unexpected STAR simulation session path')
        modified = sim.isModified()
        if type(modified) is not bool:
            raise ValueError('Invalid STAR simulation modified flag')
        return dict(session_path=path, modified=modified, simulation_key=key, star_version=version)

    def _stop_client(self):
        """只终止本次启动器的进程树；worker 与它同组，不能对整个组发信号。"""
        process = self.process
        if process.poll() is None:
            self._owned.extend(descendants(process.pid))
        elif self._reader is not None and self._reader.is_alive():
            self._owned.extend(_pipe_writers(process.stdout))
        owned = {item['pid']: item for item in self._owned}
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for pid, identity in reversed(owned.items()):
                # 2612 的 ccmpython3 不提供 os.pidfd_open；与现有服务管理器一样临发前复核身份。
                if process_identity(pid) == identity:
                    try:
                        os.kill(pid, sig)
                    except ProcessLookupError:
                        pass
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                if process.poll() is not None and not any(process_identity(pid) == item
                                                          for pid, item in owned.items()):
                    return
                time.sleep(0.025)
        raise RuntimeError('STAR gateway client did not stop')

    def close(self):
        """先断开已有套接字，给批处理客户端正常退出的机会；不重连或发送服务端停止命令。"""
        if self._private is None:
            return
        try:
            if self._client is not None:
                self._client.is_connected = False
                self._client.close()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            if self.process is not None:
                self._stop_client()
        finally:
            if self._reader is not None and self._reader.is_alive():
                self._reader.join(timeout=0.5)
            if self.process is not None:
                self.process.stdout.close()
            self._private.cleanup()
            self._private = None
