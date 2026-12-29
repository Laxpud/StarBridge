"""在已绑定的官方网关上执行一次受信 Python 请求，不连接、重发或隐式保存。

每步拥有独立的全局名字；parameters 和 shared 只在本请求内共享。这不是沙箱：代码
具有 worker 的权限，能修改模块和进程状态，effect 只是调用者对副作用的声明。
"""

import builtins
from functools import partial
import json
import math
import sys
import types

from starbridge.core import macros
from starbridge.core.execution_receipt import MAX_PARSE_BYTES
from starbridge.core.python_helpers import compile_frozen_helpers
from .macro_execution import step_metadata


class _HelperNamespace:
    """只读的请求级辅助模块容器，同时支持属性访问（helpers.cfd）与下标访问（helpers['cfd']）。"""

    def __init__(self, modules):
        self._modules = dict(modules)

    def __getattr__(self, name):
        if name in self._modules:
            return self._modules[name]
        raise AttributeError(f'Helper module not loaded: {name}')

    def __getitem__(self, name):
        return self._modules[name]

    def __contains__(self, name):
        return name in self._modules

    def __iter__(self):
        return iter(self._modules)

    def __len__(self):
        return len(self._modules)

    def keys(self):
        return self._modules.keys()


class GatewayInterrupted(RuntimeError):
    """本次传输或会话观察已不可靠；worker 应丢弃网关，不得重放本次调用。"""


def _interrupted(gateway, error):
    # 受控客户端把裸 ERROR 转为 ConnectionError 并锁死连接；也识别直接上抛的 Py4J 传输
    # 错误，但不把普通 Py4JJavaError 当作断线。离线预检不应依赖安装随附的模块。
    if gateway.interrupted or isinstance(error, (ConnectionError, TimeoutError, GatewayInterrupted)):
        return True
    protocol = sys.modules.get('py4j.protocol')
    return protocol is not None and isinstance(error, (protocol.Py4JNetworkError, protocol.Py4JAuthenticationError))


def _prepare(request):
    """复用请求边界校验并取得参数副本，不让用户步骤更改持久请求的内容。"""
    fields = {'engine', 'request_id', 'steps', 'parameters', 'imports', 'declarations', 'intent', 'fingerprint', 'helpers'}
    if (not isinstance(request, dict) or request.get('engine') != 'python_gateway'
            or not {'request_id', 'steps', 'parameters'} <= request.keys() <= fields
            or type(request['parameters']) is not dict):
        raise ValueError('Expected a python_gateway request with a JSON parameters object')
    prepared = macros.prepare(request['request_id'], request['steps'], request['parameters'],
                              request.get('imports'), request.get('declarations', ''),
                              request.get('intent', 'execute'), engine='python_gateway',
                              helpers=request.get('helpers'))
    if 'fingerprint' in request and request['fingerprint'] != prepared['fingerprint']:
        raise ValueError('Python request fingerprint does not match its contents')
    return prepared


def _compile(request):
    helper_programs = compile_frozen_helpers(request.get('helpers'))
    step_programs = []
    for step in request['steps']:
        try:
            step_programs.append(compile(step['code'], f"<step {step['id']}>", 'exec', dont_inherit=True))
        except (SyntaxError, ValueError, OverflowError, RecursionError) as error:
            raise ValueError(f"Cannot compile Python step {step['id']}: {error}") from error
    return step_programs, helper_programs


def validate(request):
    """在派发前检查请求并返回编译结果；失败抛 ValueError，不加载 Py4J 或执行用户代码。"""
    return _compile(_prepare(request))


def _bulk_doubles(jvm, java_array):
    """一次传输 Java double[] 的文本，返回同长度的有限浮点列表，不逐项跨网关读取。

    仅传输调用者给出的数组，不推断它是模拟历史还是合成样本。先限制元素数，避免在
    JVM 中为任意长数组分配文本；JDK 会原样输出 NaN/Infinity，必须拒绝而非补 null。
    """
    if java_array is None or java_array.getClass().getName() != '[D':
        raise TypeError('bulk_doubles requires a Java double[]')
    count = len(java_array)
    if count > 1_000_000:
        raise ValueError('bulk_doubles accepts at most 1000000 values per call')
    text = jvm.java.util.Arrays.toString(java_array)
    values = json.loads(text)
    if (type(values) is not list or len(values) != count
            or any(type(value) is not float or not math.isfinite(value) for value in values)):
        raise ValueError('Expected a complete Java double[] of finite numbers')
    return values


def _encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def _snapshot(result, budget):
    """只冻结明确的 JSON 值，不让编码器把元组、非字符串键或活对象转换成表面正常的数据。"""
    if type(result) is not dict:
        raise ValueError('Step result must be a JSON object')

    # 长度下界先截住重复引用大容器的展开；最终预算按真实 UTF-8 JSON 字节核对。
    remaining = budget

    def check(value, depth):
        nonlocal remaining
        if depth > 64:
            raise ValueError('Step result exceeds the maximum nesting depth of 64')
        kind = type(value)
        if kind in (str, list, dict):
            remaining -= len(value)
        elif kind is int:
            remaining -= max(1, value.bit_length() // 4)
        else:
            remaining -= 1
        if remaining < 0:
            raise ValueError('Step result exceeds the receipt budget')
        if kind is dict:
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError('JSON keys must be strings')
                check(key, depth)
                check(item, depth + 1)
        elif kind is list:
            for item in value:
                check(item, depth + 1)
        elif value is not None and kind not in (bool, str, int, float):
            raise ValueError('Unsupported JSON result value')

    check(result, 0)
    raw = _encode(result)
    if len(raw) > budget:
        raise ValueError('Step result exceeds the receipt budget')
    return json.loads(raw)


def _error(error):
    """限制异常文本并容忍异常本身不可打印；诊断不能破坏此前已落盘的步骤证据。"""
    detail = {'type': type(error).__name__[:128]}
    try:
        text = str(error)
        detail['message'] = text[:4096].encode('utf-8', 'backslashreplace').decode('utf-8')
        if len(text) > 4096:
            detail['message_truncated'] = True
    except BaseException:
        detail['message_unavailable'] = True
    return detail


def _checkpoint(directory, data):
    """仅按完整阶段原子替换；写入失败时上一份 running 仍是恢复依据。"""
    raw = _encode(data)
    if len(raw) > MAX_PARSE_BYTES:
        raise ValueError('Python receipt exceeds the parsing budget')
    temporary = directory / 'result.json.tmp'
    temporary.write_bytes(raw)
    temporary.replace(directory / 'result.json')
    return len(raw)


def _observe(gateway, before):
    """只复核同一模拟的对象身份；步骤可能已合法另存，不能再要求旧路径相等。"""
    sim = gateway.sim
    path, modified, key = sim.getSessionPath(), sim.isModified(), sim.getObjectKeyAsString()
    if (gateway.interrupted or key != before['simulation_key'] or type(modified) is not bool
            or path is not None and not isinstance(path, str)):
        raise GatewayInterrupted('Cannot confirm the session metadata after this step')
    return {'session_path': path, 'modified': modified, 'simulation_key': key}


def execute(gateway, state, directory, request, *, before=None, programs=None):
    """在本请求目录中逐步发布原始凭据，返回终态；传输中断时写完证据再抛 GatewayInterrupted。

    before 可直接采用 worker 本次派发前的 verify 结果。业务开始后绝不重试；步骤完成
    只表示同步返回且结果可序列化，不保证异步任务结束或已保存算例。
    """
    if programs is None:
        request = _prepare(request)
    if before is None:
        try:
            before = gateway.verify(state)
        except Exception as error:
            if _interrupted(gateway, error):
                raise GatewayInterrupted('Gateway interrupted during verification') from error
            raise
    steps = [step_metadata(step) for step in request['steps']]
    execution = {'engine': request['engine'], 'request_id': request['request_id'],
                 'fingerprint': request['fingerprint'], 'session_token': state['session_token'],
                 'status': 'running', 'steps': steps, 'uncertain': False,
                 'completion_basis': 'step_return_with_serializable_result'}
    data = {'status': 'running', 'before': before, 'after': before, 'execution': execution}
    # 控制端与安装随附的 Python 版本未必相同。worker 也须先编译全部辅助模块与步骤，不能边做边编译。
    try:
        if programs is None:
            step_programs, helper_programs = _compile(request)
        else:
            step_programs, helper_programs = programs
    except ValueError as error:
        execution.update(status='rejected', reason=str(error))
        data['status'] = 'rejected'
        _checkpoint(directory, data)
        return data

    bulk = partial(_bulk_doubles, gateway.jvm)
    loaded_helpers = {}
    for helper_name, helper_filename, helper_code in helper_programs:
        module = types.ModuleType(f'starbridge_helper_{helper_name}')
        module.__file__ = helper_filename
        module.__dict__['bulk_doubles'] = bulk
        module.__dict__['sim'] = gateway.sim
        module.__dict__['macro'] = gateway.macro
        module.__dict__['jvm'] = gateway.jvm
        try:
            exec(helper_code, module.__dict__)
        except BaseException as error:
            uncertain = any(step['effect'] == 'mutate' for step in request['steps'])
            execution.update(
                status='uncertain' if uncertain else 'failed',
                uncertain=uncertain,
                reason=f'Python helper module {helper_name} failed to initialize',
                helper=helper_name,
                error=_error(error),
            )
            data['status'] = 'uncertain' if uncertain else 'error'
            _checkpoint(directory, data)
            if _interrupted(gateway, error) or gateway.interrupted:
                raise GatewayInterrupted('Discard the interrupted Python gateway') from error
            return data
        loaded_helpers[helper_name] = module

    context = {'sim': gateway.sim, 'macro': gateway.macro, 'jvm': gateway.jvm,
               'parameters': request['parameters'], 'shared': {},
               'bulk_doubles': bulk, 'helpers': _HelperNamespace(loaded_helpers)}
    for index, (step, program) in enumerate(zip(steps, step_programs)):
        step['status'] = 'running'
        size = _checkpoint(directory, data)
        namespace = {**context, '__builtins__': vars(builtins).copy(), '__name__': '__main__', 'result': {}}
        failure = None
        try:
            if gateway.interrupted:
                raise GatewayInterrupted('Gateway interrupted before Python step')
            exec(program, namespace)
        except BaseException as error:
            failure = error

        # 即使业务抛错也保留异常前的观察；序列化失败时不能用空结果替代，或覆盖原异常。
        try:
            step['result'] = _snapshot(namespace.get('result'), MAX_PARSE_BYTES - size - 128 * 1024)
        except (TypeError, ValueError, OverflowError, RecursionError) as error:
            step['serialization_error'] = _error(error)
            if failure is None:
                failure = error

        # 网关记录的中断是粘性的：即使代码捕获 Py4J 异常后正常返回，也不允许开始下一步。
        interrupted = _interrupted(gateway, failure)
        if not interrupted:
            try:
                data['after'] = _observe(gateway, before)
            except BaseException as error:
                interrupted = True
                execution['metadata_error'] = _error(error)
                if failure is None:
                    failure = error
        if interrupted:
            # 恢复读取器要求路径与脏标记；保留最后一次真实观测并显式标明非本步回读。
            data['after'] = {**data['after'], 'observation': 'last_observed'}
            execution.setdefault('metadata_error', {'type': 'GatewayInterrupted',
                                                     'message': 'Final session metadata unavailable'})
            if failure is None:
                failure = GatewayInterrupted('Gateway interrupted during Python step')

        if failure is not None:
            uncertain = step['effect'] == 'mutate'
            step.update(status='uncertain' if uncertain else 'failed', error=_error(failure))
            if failure.__cause__ is not None:
                step['error']['cause'] = _error(failure.__cause__)
            execution.update(status='partial' if index else step['status'], uncertain=uncertain)
            data['status'] = 'error' if execution['status'] == 'failed' else execution['status']
            _checkpoint(directory, data)
            if interrupted or gateway.interrupted:
                raise GatewayInterrupted('Discard the interrupted Python gateway') from failure
            return data
        step['status'] = 'completed'
        _checkpoint(directory, data)

    execution['status'] = 'completed'
    data['status'] = 'ok'
    _checkpoint(directory, data)
    return data
