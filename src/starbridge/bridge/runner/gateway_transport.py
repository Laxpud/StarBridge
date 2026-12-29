"""在同一运行根的 CLI / MCP 进程之间复用会话专属的 2612 工作进程。

套接字只传控制帧，不携带代码、模拟数据或 Py4J 凭据。派发前双方从同一目录核对
原请求；只有持锁端已经登记派发且交出锁的副本，另一端才能执行用户代码。
"""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import struct
import subprocess
import threading
import time

from . import session_bridge as sessions
from . import macro_execution
from starbridge.core.session_store import session_version

DEFAULT_GUI_GATEWAY_IDLE_SECONDS = 5.0
DEFAULT_OWNED_GATEWAY_IDLE_SECONDS = 300.0
GUI_IDLE_ENV = 'STARBRIDGE_GUI_GATEWAY_IDLE_SECONDS'
OWNED_IDLE_ENV = 'STARBRIDGE_OWNED_GATEWAY_IDLE_SECONDS'


def validate_gateway_idle_seconds(value, *, source='gateway_idle_seconds'):
    """严格校验网关空闲释放秒数：必须为有限正数，拒绝 bool、NaN、inf 及非正值。"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{source} must be a positive finite number')
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f'{source} must be a positive finite number')
    return seconds


def resolve_gateway_idle_seconds(state):
    """按 会话显式配置 > 环境变量 > 所有权默认值 顺序解析网关空闲释放时长。"""
    configured = state.get('gateway_idle_seconds')
    if configured is not None:
        return validate_gateway_idle_seconds(configured, source='gateway_idle_seconds')
    external = state.get('ownership') == 'external'
    env_name = GUI_IDLE_ENV if external else OWNED_IDLE_ENV
    raw = os.environ.get(env_name)
    if raw is not None and raw != '':
        try:
            parsed = float(raw)
        except ValueError as error:
            raise ValueError(f'{env_name} must be a positive finite number') from error
        return validate_gateway_idle_seconds(parsed, source=env_name)
    return DEFAULT_GUI_GATEWAY_IDLE_SECONDS if external else DEFAULT_OWNED_GATEWAY_IDLE_SECONDS


def worker_alive(state):
    """判断会话记录的常驻网关工作进程当前是否仍以同一身份存活。"""
    return _live(state.get('gateway_worker'))


def address(directory, pid):
    """Linux 抽象域套接字随进程释放，地址长度不受工作目录名影响；另验双方 PID 和 UID。"""
    key = hashlib.sha256(os.fsencode(directory.resolve())).hexdigest()[:32]
    return f'\0starbridge-{key}-{pid}'


def peer_pid(channel):
    pid, uid, _ = struct.unpack('3i', channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid():
        raise PermissionError('Gateway peers must have the same user identity')
    return pid


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError('Gateway request deadline exceeded')
    return seconds


def _live(identity):
    return (identity is not None and identity['pid'] == identity['pgid']
            and sessions.process_identity(identity['pid']) == identity)


def _connect(directory, identity, timeout):
    channel = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        channel.settimeout(timeout)
        channel.connect(address(directory, identity['pid']))
        if peer_pid(channel) != identity['pid']:
            raise RuntimeError('Gateway worker identity changed')
        # connect 也可能只进入了空闲退役中的监听队列。确认对端确实 accept 后才发送准备帧。
        if channel.recv(16) != b'accepted':
            raise ConnectionRefusedError('Gateway worker stopped before accepting a request')
        if not _live(identity):
            raise RuntimeError('Gateway worker identity changed')
        return channel
    except BaseException:
        channel.close()
        raise


def _start(directory, state, deadline):
    """仅用所选安装的解释器。启动器会清除 PYTHONPATH，-P 防止 cwd 中的同名文件遮蔽包。"""
    resolve_gateway_idle_seconds(state)
    python = Path(state['star']).resolve().with_name('ccmpython3')
    if not os.access(python, os.X_OK):
        raise ValueError('Selected STAR installation has no executable ccmpython3')
    work = directory / 'gateway-work'
    work.mkdir(exist_ok=True, mode=0o700)
    reader, writer = socket.socketpair()
    with reader, writer:
        fd = writer.fileno()
        command = [str(python), '-pythonpath', str(Path(__file__).resolve().parents[3]),
                   '-P', '-m', 'starbridge.bridge.runner.gateway_worker', str(directory), str(fd)]
        process = subprocess.Popen(command, cwd=work, start_new_session=True, pass_fds=(fd,),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        writer.close()
        threading.Thread(target=process.wait, daemon=True).start()
        try:
            reader.settimeout(remaining(deadline))
            if reader.recv(1) != b'1':
                raise RuntimeError('Selected ccmpython3 could not start the gateway worker')
        except BaseException:
            # 监听就绪前不启动网关客户端；即使安装启动器挂住也不遗留无登记进程。
            process.kill()
            raise
        identity = sessions.process_identity(process.pid)
        if not _live(identity):
            raise RuntimeError('Gateway worker exited during startup')
        state['gateway_worker'] = identity
        sessions.write_json(directory / 'session.json', state)
        return _connect(directory, identity, remaining(deadline))


def _signal_owned(identity, worker, sig):
    """只处理握手登记且仍属于该专属进程组的进程；绝不按端口或整组结束 STAR。"""
    if (worker['pgid'] != worker['pid'] or identity['pgid'] != worker['pid']
            or identity['boot_id'] != worker['boot_id'] or int(identity['start_ticks']) < int(worker['start_ticks'])
            or sessions.process_identity(identity['pid']) != identity):
        return
    try:
        if hasattr(os, 'pidfd_open'):
            fd = os.pidfd_open(identity['pid'])
            try:
                if sessions.process_identity(identity['pid']) == identity:
                    signal.pidfd_send_signal(fd, sig)
            finally:
                os.close(fd)
        else:
            os.kill(identity['pid'], sig)
    except ProcessLookupError:
        pass


def _cleanup_private(directory, name):
    """硬中断跳过 TemporaryDirectory 的收尾；只处理已退出客户端登记的专属配置目录。"""
    if not isinstance(name, str) or not re.fullmatch(r'\.gateway-[a-z0-9_]{8}', name):
        return
    private = directory.resolve() / name
    if (not private.is_symlink() and private.is_dir() and private.resolve() == private
            and private.stat().st_uid == os.getuid() and not any(private.rglob('*.sim*'))):
        shutil.rmtree(private)


def retire(directory, state, *, interrupted=False):
    """退役驻留客户端。工作进程死亡并不取消已发出的 RPC，必须另查客户端组是否还在。"""
    identity = state.get('gateway_worker')
    if identity is None:
        return
    if _live(identity) and not interrupted:
        try:
            with _connect(directory, identity, 5) as channel:
                channel.sendall(b'stop')
                channel.recv(1)  # 等待 close 完成后对端关闭
        except OSError:
            pass
    if interrupted:
        _signal_owned(identity, identity, signal.SIGKILL)
    # 网络异常、空闲退出与正常断开优先让 worker 自行释放。硬中断时 JVM 可能继续
    # 执行已经收到的方法；等待后仍有残留，只对本代登记进程收尾，不能据此推断回滚。
    for sig, grace in ((None, 3), (signal.SIGTERM, 1), (signal.SIGKILL, 1)):
        if sig is not None:
            for item in reversed([identity, *state.get('gateway_processes', [])]):
                _signal_owned(item, identity, sig)
        deadline = time.monotonic() + grace
        while sessions.client_running({'client_process': identity}):
            if time.monotonic() >= deadline:
                break
            time.sleep(0.05)
        else:
            break
    else:
        raise sessions.OperationBusy('Gateway client group is still active; inspect session_status')
    _cleanup_private(directory, state.get('gateway_private'))
    for name in ('gateway_worker', 'gateway_client', 'gateway_processes', 'gateway_private'):
        state.pop(name, None)
    sessions.write_json(directory / 'session.json', state)


def _open(directory, state, deadline):
    identity = state.get('gateway_worker')
    if _live(identity):
        try:
            return _connect(directory, identity, remaining(deadline))
        except (ConnectionRefusedError, ConnectionResetError):
            # 空闲计时恰好到期，尚未发送准备帧；仅在此处允许建立新连接。
            pass
    retire(directory, state)
    return _start(directory, state, deadline)


def execute(directory, state, run, request, timeout, lock):
    """统一准备两种网关请求。已知未派发才写 rejected；发出后只采信原始终态。"""
    deadline = time.monotonic() + timeout

    def dispatch(run, request, timeout):
        try:
            with _open(directory, state, deadline) as channel:
                channel.settimeout(remaining(deadline))
                channel.sendall(json.dumps([request['fingerprint'], deadline]).encode())
                response = channel.recv(65536)
                if not response:
                    raise RuntimeError('Gateway preparation interrupted before execution')
                ready = json.loads(response)
                if 'invalid_code' in ready:
                    return macro_execution.reject_request(state, run, request, ready['invalid_code'])
                if 'error' in ready:
                    raise ValueError(ready['error'])
                state.update(gateway_client=ready['client'], gateway_processes=ready['processes'],
                             gateway_private=ready['private'])
                channel.settimeout(remaining(deadline))
                # 先持久登记可能派发，再传递 flock 所在的同一打开文件描述。即使 CLI 被杀，
                # 正在执行的 worker 也继续持锁；正常返回即释放副本，不把常驻误报为忙。
                state.update(client_launch_state='gateway', client_process=state['gateway_worker'])
                sessions.write_json(directory / 'session.json', state)
                socket.send_fds(channel, [b'execute'], [lock.fileno()])
                if channel.recv(16) != b'returned':
                    raise ConnectionError('Gateway execution interrupted; inspect the original receipt')
                data = macro_execution.final_receipt(run / 'result.json')
                if data is None:
                    raise RuntimeError('Gateway execution returned without a valid final receipt')
            # 关闭控制通道也可能失败，不能在异常路径把已经执行的请求改写成派发前拒绝。
            state.pop('client_process')
            state['client_launch_state'] = 'gateway_returned'
            return data
        except BaseException as error:
            dispatched = state.get('client_launch_state') != 'preparing'
            retire(directory, state, interrupted=dispatched)
            if not isinstance(error, Exception):
                raise
            if not dispatched:
                return macro_execution.reject_request(state, run, request, error)
            data = macro_execution.final_receipt(run / 'result.json')
            if data is None:
                raise RuntimeError('Gateway interrupted without final receipt; do not repeat the request') from error
            return dict(data, transport_interrupted=True)

    if lock is None or session_version(state)['release'] != '2612' or state['host'] != 'localhost':
        raise ValueError('Gateway execution requires a locked local STAR 2612 session')
    if request['engine'] == 'java_gateway':
        return macro_execution.execute(state, run, request, timeout, None, gateway_dispatch=dispatch)
    if request['engine'] != 'python_gateway':
        raise ValueError('Unknown gateway engine')
    macro_execution.publish_request(run, request)
    return dispatch(run, request, timeout)
