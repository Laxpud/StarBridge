"""由所选安装的 ccmpython3 运行。只接收本机持锁控制端对当前会话的一次性派发。"""

import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import sys
import time

from . import session_bridge as sessions
from .gateway_runtime import Gateway
from .gateway_transport import address, peer_pid, remaining, resolve_gateway_idle_seconds
from starbridge.core.macros import request_identifier


def _binding(state):
    """另存后的路径由每次 verify 核对；进程、安装和会话世代不能热更换。"""
    return tuple(state.get(key) for key in ('session_id', 'session_token', 'process', 'server_process',
                                             'star', 'star_version', 'host', 'port', 'simulation_key'))


def _prepare(directory, bound, owner, fingerprint):
    state = json.loads((directory / 'session.json').read_text())
    if (not owner or state.get('request_owner') != owner or state.get('active_action') != 'macro'
            or state.get('client_launch_state') != 'preparing' or not sessions.alive(state)
            or state.get('gateway_worker') != sessions.process_identity(os.getpid())
            or _binding(state) != bound):
        raise ValueError('Gateway session or request owner changed')
    identifier = state['active_request']
    if not identifier.startswith('macro-') or identifier != request_identifier(identifier[6:]):
        raise ValueError('Invalid active gateway request')
    run = directory / 'requests' / identifier
    request = json.loads((run / 'macro-request.json').read_text())
    stored = request.pop('fingerprint')
    digest = hashlib.sha256(json.dumps(request, ensure_ascii=False, sort_keys=True, allow_nan=False).encode())
    if (request_identifier(request['request_id']) != identifier or stored != fingerprint or stored != digest.hexdigest()
            or request['engine'] not in ('java_gateway', 'python_gateway') or (run / 'result.json').exists()):
        raise ValueError('Gateway request does not match its original manifest')
    request['fingerprint'] = stored
    return state, run, request


def _execute(channel, gateway, directory, state, run, request, before, programs):
    """接收登记后的派发帧；内核传递同一会话锁的副本，控制端消失也不会提前放行。"""
    message, fds, flags, _ = socket.recv_fds(channel, 16, 1, socket.MSG_CMSG_CLOEXEC)
    try:
        if message != b'execute' or len(fds) != 1 or flags & socket.MSG_CTRUNC:
            raise ConnectionError('Gateway dispatch interrupted')
        # 安装随附的 Python 3.12 recv_fds 并未把 flags 传给 recvmsg，须显式阻止 exec 继承锁。
        os.set_inheritable(fds[0], False)
        if not os.path.samestat(os.fstat(fds[0]), (directory / 'session.lock').stat()):
            raise ValueError('Invalid gateway session lock')
        current = json.loads((directory / 'session.json').read_text())
        if (current.get('client_launch_state') != 'gateway' or current.get('client_process') != state['gateway_worker']
                or current['active_request'] != run.name or current.get('request_owner') != state['request_owner']
                or _binding(current) != _binding(state) or not sessions.alive(current)):
            raise ValueError('Gateway dispatch identity changed')
        # 即使控制连接中断也不重复进入同一请求。先占用 ID，随后才可触发用户初始化。
        with (run / 'gateway-dispatch.json').open('x') as marker:
            json.dump({'fingerprint': request['fingerprint'], 'worker': state['gateway_worker']}, marker)
        if request['engine'] == 'python_gateway':
            from . import python_steps
            python_steps.execute(gateway, state, run, request, before=before, programs=programs)
        else:
            from . import gateway_java
            gateway_java.execute(gateway, state, run, request)
        if gateway.interrupted:
            raise ConnectionError('Gateway transport interrupted')
    finally:
        for fd in fds:
            os.close(fd)
        os.chdir(directory / 'gateway-work')


def serve(directory, ready):
    """每次只服务一个控制连接。外部窗口短闲时释放批处理占用，自有后台允许较长复用。"""
    initial = json.loads((directory / 'session.json').read_text())
    bound = _binding(initial)
    idle = resolve_gateway_idle_seconds(initial)
    gateway = None
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(address(directory, os.getpid()))
        listener.listen(1)
        os.write(ready, b'1')
        os.close(ready)
        expires = time.monotonic() + 10
        try:
            while sessions.alive(initial) and expires > time.monotonic():
                listener.settimeout(min(5, remaining(expires)))
                try:
                    channel, _ = listener.accept()
                except TimeoutError:
                    continue
                with channel:
                    try:
                        owner = sessions.process_identity(peer_pid(channel))
                    except PermissionError:
                        continue
                    channel.settimeout(5)
                    channel.sendall(b'accepted')
                    message = channel.recv(1024)
                    if message == b'stop':
                        if gateway is not None:
                            gateway.close()
                        return
                    try:
                        fingerprint, deadline = json.loads(message)
                        state, run, request = _prepare(directory, bound, owner, fingerprint)
                        programs = None
                        if request['engine'] == 'python_gateway':
                            from . import python_steps
                            try:
                                programs = python_steps.validate(request)
                            except ValueError as error:
                                # 语法错误未发生任何 STAR 调用，不中断已经通过核验的热连接。
                                channel.sendall(json.dumps({'invalid_code': str(error)[:500]}).encode())
                                continue
                        if gateway is None:
                            gateway = Gateway(state, directory, remaining(deadline))
                            before = gateway.initial_observation
                        else:
                            # 热连接核验也可能阻塞。控制端消失时，不能一直占用 GUI 批处理状态。
                            signal.setitimer(signal.ITIMER_REAL, remaining(deadline))
                            try:
                                before = gateway.verify(state)
                            finally:
                                signal.setitimer(signal.ITIMER_REAL, 0)
                        registration = gateway.registration
                        client = registration['client']
                        if not client or client['pgid'] != os.getpgrp():
                            raise RuntimeError('Gateway client process identity changed')
                    except (ValueError, RuntimeError, OSError) as error:
                        # 不把供应商异常栈、认证文件或连接帧写入控制端诊断。
                        reason = str(error) if isinstance(error, ValueError) else type(error).__name__
                        channel.sendall(json.dumps({'error': reason[:500]}).encode())
                        return
                    channel.settimeout(remaining(deadline))
                    channel.sendall(json.dumps(registration).encode())
                    # 控制端被杀时也要有独立上限；超时直接结束本进程，不能抛给用户代码吞掉。
                    signal.setitimer(signal.ITIMER_REAL, remaining(deadline))
                    try:
                        _execute(channel, gateway, directory, state, run, request, before, programs)
                    except BaseException:
                        # 自身发现错误时先关闭专属客户端再结束连接，不让控制端抢先杀死清理者。
                        signal.setitimer(signal.ITIMER_REAL, 0)
                        gateway.close()
                        raise
                    finally:
                        signal.setitimer(signal.ITIMER_REAL, 0)
                    channel.sendall(b'returned')
                    expires = time.monotonic() + idle
        finally:
            # 不在慢速清理阶段接受新连接；新请求尚未派发，可以等本代释放后再启动。
            listener.close()
            if gateway is not None:
                gateway.close()


if __name__ == '__main__':
    serve(Path(sys.argv[1]), int(sys.argv[2]))
